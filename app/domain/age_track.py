"""Derive GP Visit Card rule tracks from age — no independent age boolean flags."""

from __future__ import annotations

from enum import StrEnum


class RuleTrack(StrEnum):
    AUTOMATIC_AGE_UNDER_8 = "automatic_age_under_8"
    AUTOMATIC_AGE_70_OR_OVER = "automatic_age_70_or_over"
    AUTOMATIC_CARER = "automatic_carer"
    MEANS_TEST_8_TO_69 = "means_test_8_to_69"
    OUT_OF_SCOPE = "out_of_scope"


def derive_rule_track(age_years: int, *, receives_carers_benefit_or_allowance: bool) -> RuleTrack:
    """
    Age tracks are derived from age_years only.
    Carer automatic qualification is an independent claim validated structurally on the request.
    """
    if receives_carers_benefit_or_allowance:
        return RuleTrack.AUTOMATIC_CARER
    if age_years < 8:
        return RuleTrack.AUTOMATIC_AGE_UNDER_8
    if age_years >= 70:
        return RuleTrack.AUTOMATIC_AGE_70_OR_OVER
    if 8 <= age_years <= 69:
        return RuleTrack.MEANS_TEST_8_TO_69
    return RuleTrack.OUT_OF_SCOPE


def is_automatic_track(track: RuleTrack) -> bool:
    return track in {
        RuleTrack.AUTOMATIC_AGE_UNDER_8,
        RuleTrack.AUTOMATIC_AGE_70_OR_OVER,
        RuleTrack.AUTOMATIC_CARER,
    }
