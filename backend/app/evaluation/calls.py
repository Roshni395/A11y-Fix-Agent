"""Caches every model call on disk, so an interrupted run never pays twice."""

import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from app.llm.base import LLMError, LLMProvider, LLMResponse


@dataclass
class CallRecord:
    tokens: int
    seconds: float
    cached: bool
    failed: bool = False


class CachingProvider(LLMProvider):
    """One call at a time. Answers are kept under root, keyed by model, prompt and image.
    Failed calls are not kept."""

    def __init__(self, inner: LLMProvider, root: Path, model: str):
        self.inner = inner
        self.root = root
        self.model = model
        self.log: list[CallRecord] = []

    def _path(self, schema: type[BaseModel], prompt: str, image: bytes | None) -> Path:
        digest = hashlib.sha256(image).hexdigest() if image else ""
        key = hashlib.sha256(
            json.dumps([self.model, schema.__name__, prompt, digest]).encode()
        ).hexdigest()
        return self.root / key[:2] / f"{key}.json"

    def generate(
        self, prompt: str, schema: type[BaseModel], image: bytes | None = None
    ) -> LLMResponse:
        path = self._path(schema, prompt, image)
        if path.is_file():
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.log.append(CallRecord(saved["tokens"], saved["seconds"], cached=True))
            return LLMResponse(schema.model_validate(saved["data"]), saved["tokens"])
        started = time.monotonic()
        try:
            response = self.inner.generate(prompt, schema, image)
        except LLMError as error:
            self.log.append(
                CallRecord(error.tokens, time.monotonic() - started, cached=False, failed=True)
            )
            raise
        seconds = time.monotonic() - started
        self.log.append(CallRecord(response.tokens, seconds, cached=False))
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(
                {"data": response.data.model_dump(mode="json"), "tokens": response.tokens,
                 "seconds": seconds},
            ),
            encoding="utf-8",
        )
        os.replace(temporary, path)
        return response
