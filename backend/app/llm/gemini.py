import logging
import threading
import time
from collections.abc import Callable

from google import genai
from google.genai import errors, types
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

REQUEST_TIMEOUT_MS = 60_000
# One call at a time, even when several requests are being served.
_call_lock = threading.Lock()


class GeminiProvider(LLMProvider):
    def __init__(
        self,
        api_key: str,
        model: str,
        client: genai.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        temperature: float | None = None,
    ):
        self.model = model
        self.temperature = temperature
        self._sleep = sleep
        self._client = client or genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS),
        )

    def generate(
        self, prompt: str, schema: type[BaseModel], image: bytes | None = None
    ) -> LLMResponse:
        contents: list = [prompt]
        if image:
            mime_type = image_type(image) or "image/png"
            contents.append(types.Part.from_bytes(data=image, mime_type=mime_type))
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_json_schema=schema.model_json_schema(),
            temperature=self.temperature,
        )
        with _call_lock:
            response = self._call(contents, config)

        tokens = self._log_usage(response)
        try:
            data = schema.model_validate_json(response.text or "")
        except ValidationError as error:
            first = error.errors()[0]
            field = ".".join(str(part) for part in first["loc"]) or "answer"
            raise LLMOutputError(
                f"Invalid model output: {field}: {first['msg']}", tokens
            ) from None
        return LLMResponse(data, tokens)

    def _call(self, contents: list, config: types.GenerateContentConfig):
        def attempt():
            try:
                return self._client.models.generate_content(
                    model=self.model, contents=contents, config=config
                )
            except errors.APIError as error:
                if error.code not in RETRYABLE:
                    raise LLMError(f"Gemini error {error.code}: {error.message}") from None
                raise Transient(error.code, error.message, *_limits(error)) from None
            except Exception as error:
                raise LLMError(f"Gemini request failed: {type(error).__name__}") from None

        return call_with_backoff("Gemini", attempt, self._sleep)

    def _log_usage(self, response) -> int:
        usage = response.usage_metadata
        prompt = (usage and usage.prompt_token_count) or 0
        total = (usage and usage.total_token_count) or 0
        logger.info(
            "LLM call model=%s input_tokens=%d output_tokens=%d total_tokens=%d",
            self.model,
            prompt,
            total - prompt,
            total,
        )
        return total


def _limits(error: errors.APIError) -> tuple[float, bool]:
    """How long the server asks to wait, and whether a daily quota was hit."""
    body = error.details if isinstance(error.details, dict) else {}
    retry_after, daily = 0.0, False
    for item in body.get("error", body).get("details", []):
        if delay := item.get("retryDelay"):
            retry_after = float(delay.rstrip("s"))
        daily = daily or any(
            "PerDay" in violation.get("quotaId", "")
            for violation in item.get("violations", [])
        )
    return retry_after, daily
