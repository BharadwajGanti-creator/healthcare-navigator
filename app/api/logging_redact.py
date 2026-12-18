"""Redact sensitive payload fields from logs."""

from __future__ import annotations

from typing import Any

_REDACT_KEYS = frozenset(
    {
        "income",
        "net_weekly_income_after_tax_prsi_usc",
        "amount_weekly",
        "government_allowance_weekly",
    }
)


def redact_payload(payload: dict[str, Any]) -> dict[str, Any]:
    def walk(obj: Any) -> Any:
        if isinstance(obj, dict):
            out = {}
            for k, v in obj.items():
                if k in _REDACT_KEYS:
                    out[k] = "[REDACTED]"
                else:
                    out[k] = walk(v)
            return out
        if isinstance(obj, list):
            return [walk(i) for i in obj]
        return obj

    return walk(payload)