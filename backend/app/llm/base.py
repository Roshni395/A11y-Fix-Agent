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


class LLMQuotaError(LLMError):
    """Still rate limited after backing off. Further calls would fail too."""


class LLMProvider(ABC):
    @abstractmethod
    def generate(
        self, prompt: str, schema: type[BaseModel], image: bytes | None = None
    ) -> LLMResponse:
        """Return the model's JSON answer validated against schema. image is PNG."""
