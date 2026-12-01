"""Backoff shared by the providers.

A per-minute limit or an overloaded server is worth waiting for. A used-up daily
quota is not, so it stops at once.
"""

import logging
from collections.abc import Callable
from typing import TypeVar

from app.llm.base import LLMQuotaExhausted, LLMUnavailableError

logger = logging.getLogger(__name__)

BACKOFF_SECONDS = (2, 4, 8, 16, 32)
# Being asked to wait longer than this means the limit is not a short one.
MAX_WAIT_SECONDS = 120
RETRYABLE = {429, 500, 502, 503}

Result = TypeVar("Result")


class Transient(Exception):
    def __init__(
        self, status: int, message: str, retry_after: float = 0, daily: bool = False
    ):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after
        self.daily = daily


def call_with_backoff(
    name: str, call: Callable[[], Result], sleep: Callable[[float], None]
) -> Result:
    for delay in (*BACKOFF_SECONDS, None):
        try:
            return call()
        except Transient as error:
            too_long = error.retry_after > MAX_WAIT_SECONDS
            if error.status == 429 and (error.daily or too_long):
                raise LLMQuotaExhausted(f"{name} daily quota is used up.") from None
            if delay is None:
                raise LLMUnavailableError(
                    f"{name} error {error.status} after retries: {error}"
                ) from None
            wait = min(max(delay, error.retry_after), MAX_WAIT_SECONDS)
            logger.warning("%s error %s, retrying in %gs", name, error.status, wait)
            sleep(wait)
