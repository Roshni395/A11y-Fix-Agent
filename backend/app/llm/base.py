from abc import ABC, abstractmethod
from dataclasses import dataclass

from pydantic import BaseModel


@dataclass
class LLMResponse:
    data: BaseModel
    tokens: int


class LLMError(Exception):
    """The call failed; there is no usable answer."""

    def __init__(self, message: str, tokens: int = 0):
        super().__init__(message)
        self.tokens = tokens


class LLMOutputError(LLMError):
    """The model answered, but not in the required shape. Worth retrying."""


class LLMUnavailableError(LLMError):
    """Still rate limited or overloaded after backing off; stop calling."""


class LLMQuotaExhausted(LLMUnavailableError):
    """The daily quota is used up; waiting will not help today."""


def image_type(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


class LLMProvider(ABC):
    @abstractmethod
    def generate(
        self, prompt: str, schema: type[BaseModel], image: bytes | None = None
    ) -> LLMResponse:
        """Return the model's JSON answer validated against schema.

        image may be PNG, JPEG or WebP.
        """
