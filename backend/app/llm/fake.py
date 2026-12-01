from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel, ValidationError

from app.llm.base import LLMOutputError, LLMProvider, LLMResponse


@dataclass
class FakeCall:
    prompt: str
    schema: type[BaseModel]
    image: bytes | None


class FakeProvider(LLMProvider):
    """Answers from a script: a list used in order, or a function of the call."""

    def __init__(self, answers: list | Callable[[FakeCall], object], tokens: int = 10):
        self._answers = answers if callable(answers) else list(answers)
        self.tokens = tokens
        self.calls: list[FakeCall] = []

    def generate(
        self, prompt: str, schema: type[BaseModel], image: bytes | None = None
    ) -> LLMResponse:
        call = FakeCall(prompt, schema, image)
        self.calls.append(call)
        answer = self._answers(call) if callable(self._answers) else self._answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        try:
            return LLMResponse(schema.model_validate(answer), self.tokens)
        except ValidationError as error:
            raise LLMOutputError(f"Invalid model output: {error}", self.tokens) from None
