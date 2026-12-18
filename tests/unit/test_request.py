from decimal import Decimal
from uuid import uuid4

import pytest
from app.contracts.request import (
    AllowableExpenseLine,
    EligibilityRequest,
    IncomeComponents,
    MaritalLivingSituation,
    ResidencyDeclaration,
)
from pydantic import ValidationError


def _base(**kwargs) -> EligibilityRequest:
    payload = {
        "request_id": uuid4(),
        "residency": ResidencyDeclaration(
            ordinarily_resident_in_ireland=True,
            intends_to_remain_at_least_one_year=True,
        ),
        "age_years": 35,
    }
    payload.update(kwargs)
    return EligibilityRequest(**payload)


def test_means_test_payload_structurally_valid_without_income():
    req = _base(age_years=40, marital_living=None, income=None)
    assert req.income is None


def test_allowance_exceeds_amount_raises_422():
    with pytest.raises(ValidationError, match="government_allowance_weekly cannot exceed"):
        AllowableExpenseLine(
            category="childcare",
            amount_weekly=Decimal("50"),
            government_allowance_weekly=Decimal("60"),
        )


def test_duplicate_expense_categories_rejected():
    with pytest.raises(ValidationError, match="duplicate expense"):
        _base(
            allowable_expenses=[
                AllowableExpenseLine(category="childcare", amount_weekly=Decimal("10")),
                AllowableExpenseLine(category="childcare", amount_weekly=Decimal("20")),
            ]
        )


def test_age_out_of_structural_range():
    with pytest.raises(ValidationError):
        _base(age_years=121)


def test_coerces_string_decimal_income():
    req = _base(
        income=IncomeComponents(net_weekly_income_after_tax_prsi_usc=Decimal("400.50")),
        marital_living=MaritalLivingSituation.SINGLE_LIVING_ALONE,
    )
    assert req.income
    assert req.income.net_weekly_income_after_tax_prsi_usc == Decimal("400.50")
