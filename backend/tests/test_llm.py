from types import SimpleNamespace

import pytest
from google.genai import errors
from pydantic import BaseModel

from app.llm.base import LLMError, LLMOutputError, LLMUnavailableError
from app.llm.fake import FakeProvider
from app.llm.gemini import GeminiProvider
from app.llm.retry import BACKOFF_SECONDS


class Answer(BaseModel):
    word: str


def reply(text, prompt_tokens=7, total=12):
    usage = SimpleNamespace(prompt_token_count=prompt_tokens, total_token_count=total)
    return SimpleNamespace(text=text, usage_metadata=usage)


def api_error(code):
    return errors.APIError(code, {"error": {"code": code, "message": "nope"}})


def gemini(*outcomes):
    queue, requests, sleeps = list(outcomes), [], []

    def generate_content(**kwargs):
        requests.append(kwargs)
        outcome = queue.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    provider = GeminiProvider("unused", "test-model", client=client, sleep=sleeps.append)
    return provider, requests, sleeps


def test_returns_validated_json_and_logs_tokens(caplog):
    provider, requests, _ = gemini(reply('{"word": "cat"}'))

    with caplog.at_level("INFO"):
        response = provider.generate("Name it", Answer, image=b"\x89PNG")

    assert response.data == Answer(word="cat")
    assert response.tokens == 12
    assert "input_tokens=7 output_tokens=5 total_tokens=12" in caplog.text
    assert requests[0]["model"] == "test-model"
    assert len(requests[0]["contents"]) == 2


def test_backs_off_on_429_then_succeeds():
    provider, requests, sleeps = gemini(
        api_error(429), api_error(429), reply('{"word": "cat"}')
    )

    assert provider.generate("x", Answer).data.word == "cat"
    assert sleeps == list(BACKOFF_SECONDS[:2])
    assert len(requests) == 3


def test_gives_up_when_still_rate_limited():
    provider, _, sleeps = gemini(*[api_error(429)] * (len(BACKOFF_SECONDS) + 1))

    with pytest.raises(LLMUnavailableError):
        provider.generate("x", Answer)
    assert sleeps == list(BACKOFF_SECONDS)


def test_does_not_retry_a_bad_request():
    provider, requests, _ = gemini(api_error(400))

    with pytest.raises(LLMError):
        provider.generate("x", Answer)
    assert len(requests) == 1


@pytest.mark.parametrize("text", ["not json", '{"other": 1}', None])
def test_invalid_output_still_counts_tokens(text):
    provider, _, _ = gemini(reply(text))

    with pytest.raises(LLMOutputError) as error:
        provider.generate("x", Answer)
    assert error.value.tokens == 12


def test_fake_provider_follows_its_script():
    provider = FakeProvider([{"word": "a"}, LLMError("boom")])

    assert provider.generate("one", Answer).data.word == "a"
    with pytest.raises(LLMError):
        provider.generate("two", Answer)
    assert [call.prompt for call in provider.calls] == ["one", "two"]
