"""Groq, through its OpenAI-compatible chat completions API."""

import base64
import logging
import threading
import time
from collections.abc import Callable

import httpx
from pydantic import BaseModel, ValidationError

from app.llm.base import (
    LLMError,
    LLMOutputError,
    LLMProvider,
    LLMResponse,
    image_type,
)
from app.llm.retry import RETRYABLE, Transient, call_with_backoff

logger = logging.getLogger(__name__)

BASE_URL = "https://api.groq.com/openai/v1"
REQUEST_TIMEOUT_SECONDS = 60
# One call at a time, even when several requests are being served.
_call_lock = threading.Lock()


class GroqProvider(LLMProvider):
    def __init__(
        self,
        api_key: str,
        model: str,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        temperature: float | None = None,
    ):
        self.model = model
        self.temperature = temperature
        self._sleep = sleep
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._client = client or httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS)

    def generate(
        self, prompt: str, schema: type[BaseModel], image: bytes | None = None
    ) -> LLMResponse:
        content: list[dict] = [{"type": "text", "text": prompt}]
        if image:
            data = base64.b64encode(image).decode()
            url = f"data:{image_type(image) or 'image/png'};base64,{data}"
            content.append({"type": "image_url", "image_url": {"url": url}})
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": content}],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema.__name__,
                    "schema": schema.model_json_schema(),
                    # Strict mode rejects optional fields; Pydantic checks instead.
                    "strict": False,
                },
            },
        }
        if self.temperature is not None:
            body["temperature"] = self.temperature
        if self.model.startswith("qwen/"):
            # Thinking tokens would count against the small per-minute allowance.
            body["reasoning_effort"] = "none"

        with _call_lock:
            payload = call_with_backoff("Groq", lambda: self._post(body), self._sleep)

        tokens = self._log_usage(payload)
        try:
            text = payload["choices"][0]["message"]["content"] or ""
            return LLMResponse(schema.model_validate_json(text), tokens)
        except (ValidationError, LookupError, TypeError) as error:
            raise LLMOutputError(
                f"Invalid model output: {type(error).__name__}: {str(error)[:300]}",
                tokens,
            ) from None

    def _post(self, body: dict) -> dict:
        try:
            response = self._client.post(
                f"{BASE_URL}/chat/completions", json=body, headers=self._headers
            )
        except httpx.HTTPError as error:
            raise LLMError(f"Groq request failed: {type(error).__name__}") from None
        if response.is_success:
            return response.json()

        message = _error_message(response)
        if response.status_code not in RETRYABLE:
            # Groq answers 400 when the model's JSON does not fit the schema.
            kind = LLMOutputError if "json" in message.lower() else LLMError
            raise kind(f"Groq error {response.status_code}: {message}")
        headers = response.headers
        retry_after = headers.get("retry-after", "0")
        daily = (
            headers.get("x-ratelimit-remaining-requests") == "0"
            or "per day" in message.lower()
        )
        raise Transient(
            response.status_code,
            message,
            float(retry_after) if retry_after.replace(".", "", 1).isdigit() else 0,
            daily,
        )

    def _log_usage(self, payload: dict) -> int:
        usage = payload.get("usage") or {}
        total = usage.get("total_tokens", 0)
        logger.info(
            "LLM call model=%s input_tokens=%d output_tokens=%d total_tokens=%d",
            self.model,
            usage.get("prompt_tokens", 0),
            usage.get("completion_tokens", 0),
            total,
        )
        return total


def _error_message(response: httpx.Response) -> str:
    try:
        return response.json()["error"]["message"][:300]
    except (ValueError, LookupError, TypeError):
        return response.reason_phrase
