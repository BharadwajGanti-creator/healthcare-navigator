"""Domain completeness (valid-but-incomplete) — not HTTP 422 structural validation."""

from __future__ import annotations

from app.contracts.request import EligibilityRequest
from app.domain.age_track import RuleTrack, derive_rule_track, is_automatic_track


def missing_fields_for_assessment(request: EligibilityRequest) -> list[str]:
    """
    Return JSON-pointer-like field paths still required for assessment.
    Empty list means structurally valid input is complete for the derived rule track.
    """
    track = derive_rule_track(
        request.age_years,
        receives_carers_benefit_or_allowance=request.receives_carers_benefit_or_allowance,
    )
    missing: list[str] = []

    if not request.residency.ordinarily_resident_in_ireland:
        missing.append("residency.ordinarily_resident_in_ireland")
    if not request.residency.intends_to_remain_at_least_one_year:
        missing.append("residency.intends_to_remain_at_least_one_year")

    if is_automatic_track(track):
        return missing

    if track == RuleTrack.MEANS_TEST_8_TO_69:
        if request.marital_living is None:
            missing.append("marital_living")
        if request.income is None:
            missing.append("income")
        return missing

    if track == RuleTrack.OUT_OF_SCOPE:
        missing.append("age_years")

    return missing


def input_contradictions(request: EligibilityRequest) -> list[str]:
    """
    Detect claimant-declared contradictions (not policy outcomes).
    Returns human-readable contradiction codes/paths.
    """
    contradictions: list[str] = []
    track = derive_rule_track(
        request.age_years,
        receives_carers_benefit_or_allowance=request.receives_carers_benefit_or_allowance,
    )
    if request.receives_carers_benefit_or_allowance and track == RuleTrack.AUTOMATIC_AGE_UNDER_8:
        # Not mutually exclusive — carer takes precedence; no contradiction.
        pass
    for line in request.allowable_expenses:
        if line.government_allowance_weekly > line.amount_weekly:
            contradictions.append(f"allowable_expenses.{line.category}.allowance_exceeds_amount")
    return contradictions
