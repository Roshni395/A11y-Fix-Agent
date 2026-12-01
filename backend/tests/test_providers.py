"""Rate limit handling and provider choice, against stubbed transports only."""

import json
from types import SimpleNamespace

import httpx
import pytest
from google.genai import errors
from pydantic import BaseModel

from app.config import Settings
from app.errors import LLMNotConfigured
from app.llm.base import (
    LLMError,
    LLMOutputError,
    LLMQuotaExhausted,
    LLMUnavailableError,
)
from app.llm.gemini import GeminiProvider
from app.llm.groq import GroqProvider
from app.llm.provider import get_provider
from app.llm.retry import BACKOFF_SECONDS

PNG = b"\x89PNG..."


class Answer(BaseModel):
    word: str


def completion(text):
    usage = {"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25}
    return httpx.Response(
        200, json={"choices": [{"message": {"content": text}}], "usage": usage}
    )


def limited(message="Rate limit reached", status=429, **headers):
    return httpx.Response(status, json={"error": {"message": message}}, headers=headers)


def groq(*responses, model="qwen/qwen3.8-27b"):
    queue, requests, sleeps = list(responses), [], []

    def handle(request):
        requests.append(request)
        return queue.pop(0)

    client = httpx.Client(transport=httpx.MockTransport(handle))
    provider = GroqProvider("secret-key", model, client=client, sleep=sleeps.append)
    return provider, requests, sleeps


def test_groq_sends_image_and_schema():
    provider, requests, _ = groq(completion('{"word": "cat"}'))

    response = provider.generate("Name it", Answer, image=PNG)

    body = json.loads(requests[0].content)
    assert response.data.word == "cat"
    assert response.tokens == 25
    assert str(requests[0].url) == "https://api.groq.com/openai/v1/chat/completions"
    assert requests[0].headers["authorization"] == "Bearer secret-key"
    text, image = body["messages"][0]["content"]
    assert text == {"type": "text", "text": "Name it"}
    assert image["image_url"]["url"].startswith("data:image/png;base64,")
    assert body["response_format"]["json_schema"]["name"] == "Answer"
    assert body["reasoning_effort"] == "none"


def test_groq_waits_as_long_as_asked_then_succeeds():
    provider, _, sleeps = groq(
        limited(**{"retry-after": "30"}), completion('{"word": "cat"}')
    )

    assert provider.generate("x", Answer).data.word == "cat"
    assert sleeps == [30]


@pytest.mark.parametrize(
    "response",
    [
        limited(**{"x-ratelimit-remaining-requests": "0"}),
        limited("Rate limit reached for tokens per day (TPD)"),
        limited(**{"retry-after": "3600"}),
    ],
)
def test_groq_daily_quota_stops_without_retrying(response):
    provider, requests, sleeps = groq(response)

    with pytest.raises(LLMQuotaExhausted):
        provider.generate("x", Answer)
    assert (len(requests), sleeps) == (1, [])


def test_groq_gives_up_after_backing_off():
    provider, _, sleeps = groq(*[limited(status=503)] * (len(BACKOFF_SECONDS) + 1))

    with pytest.raises(LLMUnavailableError) as error:
        provider.generate("x", Answer)
    assert not isinstance(error.value, LLMQuotaExhausted)
    assert sleeps == list(BACKOFF_SECONDS)


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (completion("not json"), LLMOutputError),
        (limited("Failed to generate JSON", status=400), LLMOutputError),
        (limited("Invalid API Key", status=401), LLMError),
    ],
)
def test_groq_errors(response, expected):
    provider, _, _ = groq(response)

    with pytest.raises(LLMError) as error:
        provider.generate("x", Answer)
    assert type(error.value) is expected
    assert "secret-key" not in str(error.value)


def gemini_429(quota_id, delay):
    details = [
        {"violations": [{"quotaId": quota_id}]},
        {"retryDelay": delay},
    ]
    return errors.APIError(429, {"error": {"code": 429, "details": details}})


def gemini(*outcomes):
    queue, sleeps = list(outcomes), []

    def generate_content(**kwargs):
        outcome = queue.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    return GeminiProvider("k", "m", client=client, sleep=sleeps.append), sleeps


def test_gemini_daily_quota_stops_without_retrying():
    provider, sleeps = gemini(
        gemini_429("GenerateRequestsPerDayPerProjectPerModel-FreeTier", "58938s")
    )

    with pytest.raises(LLMQuotaExhausted):
        provider.generate("x", Answer)
    assert sleeps == []


def test_gemini_per_minute_limit_waits_as_asked():
    ok = SimpleNamespace(text='{"word": "cat"}', usage_metadata=None)
    provider, sleeps = gemini(
        gemini_429("GenerateRequestsPerMinutePerProjectPerModel-FreeTier", "41.5s"), ok
    )

    assert provider.generate("x", Answer).data.word == "cat"
    assert sleeps == [41.5]


def settings(**values):
    return Settings(_env_file=None, **values)


def test_provider_follows_the_setting():
    chosen = get_provider(settings(llm_provider="groq", groq_api_key="k"))
    default = get_provider(settings(gemini_api_key="k"))

    assert isinstance(chosen, GroqProvider)
    assert isinstance(default, GeminiProvider)
    assert default.model == "gemini-3.5-flash-lite"


def test_missing_key_names_the_chosen_provider(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    with pytest.raises(LLMNotConfigured, match="GROQ_API_KEY"):
        get_provider(settings(llm_provider="groq", gemini_api_key="k"))
