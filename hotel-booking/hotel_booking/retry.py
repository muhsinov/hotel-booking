"""Retry a keyed booking after an uncertain network failure or temporary overload."""
from __future__ import annotations

import math
import random
import time
from collections.abc import Callable
from typing import TypeVar


Result = TypeVar("Result")


class TemporaryUnavailable(Exception):
    """The booking endpoint replied with HTTP 503."""


def retry(operation: Callable[[float], Result], budget_seconds: float, *,
          clock: Callable[[], float] = time.monotonic,
          sleep: Callable[[float], None] = time.sleep,
          jitter: Callable[[float], float] = lambda upper: random.uniform(0, upper)) -> Result:
    if not math.isfinite(budget_seconds) or budget_seconds <= 0:
        raise ValueError("The retry budget must be finite and positive.")
    deadline = clock() + budget_seconds
    delay = 0.1
    for attempt in range(5):
        remaining = deadline - clock()
        if remaining <= 0:
            raise TimeoutError("The booking retry deadline expired.")
        try:
            return operation(remaining)
        except (TimeoutError, ConnectionError, TemporaryUnavailable):
            if attempt == 4:
                raise
            wait = jitter(delay)
            if wait >= deadline - clock():
                raise
            sleep(wait)
            delay = min(delay * 2, 0.8)
    raise AssertionError("The retry loop must return or raise.")
