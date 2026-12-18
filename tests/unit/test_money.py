from decimal import Decimal

import pytest
from app.contracts.money import (
    compare_weekly_eur,
    net_allowable_expense_weekly,
    quantize_weekly_eur,
)


def test_quantize_half_up():
    assert quantize_weekly_eur(Decimal("10.125")) == Decimal("10.13")
    assert quantize_weekly_eur(Decimal("10.124")) == Decimal("10.12")


def test_compare_weekly_eur_after_quantization():
    assert compare_weekly_eur(Decimal("10.121"), Decimal("10.124")) == 0
    assert compare_weekly_eur(Decimal("10.13"), Decimal("10.12")) == 1


def test_net_allowable_expense():
    assert net_allowable_expense_weekly(Decimal("800"), Decimal("240")) == Decimal("560.00")


def test_net_allowable_expense_clamps_negative():
    assert net_allowable_expense_weekly(Decimal("10"), Decimal("20")) == Decimal("0.00")


@pytest.mark.parametrize("bad", ["-1", "-0.01"])
def test_request_rejects_negative_money_on_expense(bad):
    from uuid import uuid4

    from app.contracts.request import AllowableExpenseLine, EligibilityRequest, ResidencyDeclaration
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        AllowableExpenseLine(category="childcare", amount_weekly=Decimal(bad))

    EligibilityRequest(
        request_id=uuid4(),
        residency=ResidencyDeclaration(
            ordinarily_resident_in_ireland=True,
            intends_to_remain_at_least_one_year=True,
        ),
        age_years=30,
        allowable_expenses=[
            AllowableExpenseLine(
                category="childcare",
                amount_weekly=Decimal("100"),
                government_allowance_weekly=Decimal("50"),
            )
        ],
    )
