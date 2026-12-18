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
        "payload",
        "request_body",
    }
)

_APPLICANT_SENSITIVE_KEYS = frozenset(
    {
        "age_years",
        "residency",
        "marital_living",
        "income",
        "dependants",
        "allowable_expenses",
        "receives_carers_benefit_or_allowance",
        "ordinarily_resident_in_ireland",
        "intends_to_remain_at_least_one_year",
        "net_weekly_income_after_tax_prsi_usc",
        "financially_dependent",
    }
)


def _safe_field(key: str, value: Any) -> Any:
    if key in _REDACT_KEYS or key in _APPLICANT_SENSITIVE_KEYS:
        return "[REDACTED]"
    if key == "gate_failures" and value is not None:
        return [c.value if hasattr(c, "value") else c for c in value]
    if key == "trace" and isinstance(value, list):
        return value
    return value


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
        payload[key] = _safe_field(key, value)
    logger.info(json.dumps(payload, default=str))