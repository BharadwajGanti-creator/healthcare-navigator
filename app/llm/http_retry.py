"""Bounded HTTP retries for transient LLM provider failures."""

from __future__ import annotations

import email.utils
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import httpx

_TRANSIENT_STATUS = frozenset({429, 502, 503, 504})


def is_transient_http_error(exc: BaseException) -> bool:
    import httpx

    if isinstance(exc, httpx.TimeoutException):
        return True
    if isinstance(exc, httpx.TransportError) and not isinstance(exc, httpx.HTTPStatusError):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in _TRANSIENT_STATUS
    return False


def parse_retry_after_seconds(
    response: httpx.Response,
    *,
    max_retry_after_s: float,
) -> float | None:
    raw = response.headers.get("Retry-After")
    if not raw:
        return None
    raw = raw.strip()
    if raw.isdigit():
        delay = float(raw)
    else:
        try:
            until = email.utils.parsedate_to_datetime(raw)
            delay = max(0.0, until.timestamp() - time.time())
        except (TypeError, ValueError, OverflowError):
            return None
    return min(delay, max_retry_after_s)


def read_bounded_response_bytes(response: httpx.Response, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    for part in response.iter_bytes():
        total += len(part)
        if total > max_bytes:
            raise ValueError("LLM response exceeds size limit")
        chunks.append(part)
    return b"".join(chunks)