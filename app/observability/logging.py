"""Structured workflow logging — no PII/financial fields."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

logger = logging.getLogger("hcnav.workflow")

_REDACT_KEYS = frozenset(
    {
        "income",
        "net_weekly_income",
        "qualifying_threshold_weekly",
        "user_prompt",
        "system_prompt",
        "api_key",
        "authorization",
    }
)


def log_workflow_event(
    *,
    request_id: UUID | str,
    event: str,
    correlation_id: str | None = None,
    **fields: Any,
) -> None:
    payload = {
        "ts": datetime.now(UTC).isoformat(),
        "event": event,
        "request_id": str(request_id),
        "correlation_id": correlation_id or str(request_id),
    }
    for key, value in fields.items():
        if key in _REDACT_KEYS:
            payload[key] = "[REDACTED]"
        elif key == "gate_failures" and value is not None:
            payload[key] = [c.value if hasattr(c, "value") else c for c in value]
        else:
            payload[key] = value
    logger.info(json.dumps(payload, default=str))