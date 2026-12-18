"""Monetary values: EUR, weekly cadence, Decimal-only semantics."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal

from pydantic import Field

# All scheme means-test inputs and thresholds are expressed in euro per week.
MONEY_UNIT = "EUR"
MONEY_CADENCE = "weekly"
WEEKLY_MONEY_QUANTUM = Decimal("0.01")

MoneyEURWeekly = Annotated[
    Decimal,
    Field(ge=Decimal("0"), max_digits=14, decimal_places=2),
]


def quantize_weekly_eur(value: Decimal) -> Decimal:
    """Round to 2 decimal places (half-up), standard for currency comparison."""
    return value.quantize(WEEKLY_MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def compare_weekly_eur(left: Decimal, right: Decimal) -> Literal[-1, 0, 1]:
    """Compare two weekly EUR amounts after consistent quantization."""
    lq = quantize_weekly_eur(left)
    rq = quantize_weekly_eur(right)
    if lq < rq:
        return -1
    if lq > rq:
        return 1
    return 0


def net_allowable_expense_weekly(
    amount_weekly: Decimal, government_allowance_weekly: Decimal
) -> Decimal:
    """HSE pattern: only the applicant-paid portion counts as allowable expense."""
    net = amount_weekly - government_allowance_weekly
    return quantize_weekly_eur(max(net, Decimal("0")))
