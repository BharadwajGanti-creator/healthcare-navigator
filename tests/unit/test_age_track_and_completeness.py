from decimal import Decimal
from uuid import uuid4

from app.contracts.request import (
    EligibilityRequest,
    IncomeComponents,
    MaritalLivingSituation,
    ResidencyDeclaration,
)
from app.domain.age_track import RuleTrack, derive_rule_track
from app.domain.completeness import missing_fields_for_assessment


def _req(**kwargs) -> EligibilityRequest:
    base = dict(
        request_id=uuid4(),
        residency=ResidencyDeclaration(
            ordinarily_resident_in_ireland=True,
            intends_to_remain_at_least_one_year=True,
        ),
        age_years=35,
    )
    base.update(kwargs)
    return EligibilityRequest(**base)


def test_age_derived_tracks():
    assert (
        derive_rule_track(5, receives_carers_benefit_or_allowance=False)
        == RuleTrack.AUTOMATIC_AGE_UNDER_8
    )
    assert (
        derive_rule_track(70, receives_carers_benefit_or_allowance=False)
        == RuleTrack.AUTOMATIC_AGE_70_OR_OVER
    )
    assert (
        derive_rule_track(40, receives_carers_benefit_or_allowance=False)
        == RuleTrack.MEANS_TEST_8_TO_69
    )
    assert (
        derive_rule_track(40, receives_carers_benefit_or_allowance=True)
        == RuleTrack.AUTOMATIC_CARER
    )


def test_incomplete_means_test_domain_not_structural():
    req = _req(age_years=30, marital_living=None, income=None)
    missing = missing_fields_for_assessment(req)
    assert "marital_living" in missing
    assert "income" in missing
    EligibilityRequest.model_validate(req.model_dump())


def test_complete_means_test_fields():
    req = _req(
        age_years=30,
        marital_living=MaritalLivingSituation.SINGLE_PARENT,
        income=IncomeComponents(net_weekly_income_after_tax_prsi_usc=Decimal("500")),
    )
    assert missing_fields_for_assessment(req) == []


def test_automatic_track_requires_residency_only():
    req = _req(age_years=6, income=None, marital_living=None)
    assert missing_fields_for_assessment(req) == []
