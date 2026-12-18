"""Deterministic eligibility reasoning — no LLM."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum

from app.contracts.common import OutcomeClass
from app.contracts.corpus_approval import RetrievalReasonCode
from app.contracts.evidence import EvidencePack
from app.contracts.money import (
    compare_weekly_eur,
    net_allowable_expense_weekly,
    quantize_weekly_eur,
)
from app.contracts.reasoning import IncomeThresholdComparison, ReasoningOutcome
from app.contracts.request import EligibilityRequest, MaritalLivingSituation
from app.contracts.rule_artifacts import (
    ApprovedRuleSet,
    MaritalThresholdKey,
    ThresholdBoundarySemantics,
)
from app.domain.age_track import RuleTrack, derive_rule_track, is_automatic_track
from app.domain.completeness import missing_fields_for_assessment
from app.domain.gates import evaluate_evidence_gates


class ReasoningReasonCode(StrEnum):
    RULES_LOADED = "rules_loaded"
    RULES_MISSING = "rules_missing"
    INPUT_INCOMPLETE = "input_incomplete"
    NOT_ORDINARILY_RESIDENT = "not_ordinarily_resident"
    AUTOMATIC_TRACK_APPLIED = "automatic_track_applied"
    MEANS_TEST_COMPUTED = "means_test_computed"
    MEANS_TEST_INCOMPLETE = "means_test_incomplete"
    UNKNOWN_EFFECTIVE_DATES = "unknown_effective_dates"
    RETRIEVAL_DEGRADED = "retrieval_degraded"
    OUT_OF_SCOPE = "out_of_scope"


_MARITAL_MAP = {
    MaritalLivingSituation.SINGLE_LIVING_ALONE: MaritalThresholdKey.SINGLE_LIVING_ALONE,
    MaritalLivingSituation.SINGLE_LIVING_WITH_FAMILY: MaritalThresholdKey.SINGLE_LIVING_WITH_FAMILY,
    MaritalLivingSituation.MARRIED_OR_COHABITING: MaritalThresholdKey.MARRIED_OR_COHABITING,
    MaritalLivingSituation.SINGLE_PARENT: MaritalThresholdKey.SINGLE_PARENT,
}


@dataclass
class DeterministicAssessment:
    outcome: ReasoningOutcome
    reason_codes: list[ReasoningReasonCode] = field(default_factory=list)
    applied_artifact_ids: list[str] = field(default_factory=list)
    evidence_gates: object | None = None


def _sum_allowable_expenses(request: EligibilityRequest) -> Decimal:
    total = Decimal("0")
    for line in request.allowable_expenses:
        total += net_allowable_expense_weekly(line.amount_weekly, line.government_allowance_weekly)
    return quantize_weekly_eur(total)


def _dependant_allowance(artifact, request: EligibilityRequest) -> Decimal:
    if not artifact.means_test_rates:
        return Decimal("0")
    total = Decimal("0")
    rates = artifact.means_test_rates
    for dep in request.dependants:
        if not dep.financially_dependent:
            continue
        if dep.age_years < 16:
            total += rates.dependant_under_16_weekly_eur
        else:
            total += rates.dependant_16_plus_weekly_eur
    return quantize_weekly_eur(total)


def assess_deterministic(
    request: EligibilityRequest,
    *,
    rule_set: ApprovedRuleSet | None,
    evidence: EvidencePack | None,
    assessment_date: date,
    threshold_computed_for_gates: bool = False,
) -> DeterministicAssessment:
    codes: list[ReasoningReasonCode] = []
    track = derive_rule_track(
        request.age_years,
        receives_carers_benefit_or_allowance=request.receives_carers_benefit_or_allowance,
    )
    missing = missing_fields_for_assessment(request)
    if missing:
        codes.append(ReasoningReasonCode.INPUT_INCOMPLETE)
        outcome = ReasoningOutcome(
            outcome_class=OutcomeClass.CANNOT_ASSESS,
            rule_track=track,
            missing_fields=missing,
        )
        gates = evaluate_evidence_gates(
            request=request,
            evidence=evidence,
            rules=rule_set,
            citations=[],
            assessment_date=assessment_date,
            threshold_computed=False,
        )
        return DeterministicAssessment(outcome=outcome, reason_codes=codes, evidence_gates=gates)

    if not request.residency.ordinarily_resident_in_ireland:
        codes.append(ReasoningReasonCode.NOT_ORDINARILY_RESIDENT)
        outcome = ReasoningOutcome(
            outcome_class=OutcomeClass.CANNOT_ASSESS,
            rule_track=track,
            missing_fields=["residency.ordinarily_resident_in_ireland"],
        )
        gates = evaluate_evidence_gates(
            request=request,
            evidence=evidence,
            rules=rule_set,
            citations=[],
            assessment_date=assessment_date,
            threshold_computed=False,
        )
        return DeterministicAssessment(outcome=outcome, reason_codes=codes, evidence_gates=gates)

    if rule_set is None or not rule_set.artifacts:
        codes.append(ReasoningReasonCode.RULES_MISSING)
        outcome = ReasoningOutcome(outcome_class=OutcomeClass.CANNOT_ASSESS, rule_track=track)
        gates = evaluate_evidence_gates(
            request=request,
            evidence=evidence,
            rules=None,
            citations=[],
            assessment_date=assessment_date,
            threshold_computed=False,
        )
        return DeterministicAssessment(outcome=outcome, reason_codes=codes, evidence_gates=gates)

    codes.append(ReasoningReasonCode.RULES_LOADED)
    artifact = rule_set.artifacts[0]
    applied_ids = [artifact.artifact_id]

    if (
        evidence
        and RetrievalReasonCode.UNKNOWN_EFFECTIVE_DATES.value in evidence.retrieval_reason_codes
    ):
        codes.append(ReasoningReasonCode.UNKNOWN_EFFECTIVE_DATES)

    if track == RuleTrack.OUT_OF_SCOPE:
        codes.append(ReasoningReasonCode.OUT_OF_SCOPE)
        outcome = ReasoningOutcome(outcome_class=OutcomeClass.CANNOT_ASSESS, rule_track=track)
        return DeterministicAssessment(
            outcome=outcome, reason_codes=codes, applied_artifact_ids=applied_ids
        )

    auto = artifact.automatic_tracks
    if is_automatic_track(track):
        supported = (
            (track == RuleTrack.AUTOMATIC_AGE_UNDER_8 and auto.age_under_8)
            or (track == RuleTrack.AUTOMATIC_AGE_70_OR_OVER and auto.age_70_or_over)
            or (track == RuleTrack.AUTOMATIC_CARER and auto.carers_benefit_or_allowance)
        )
        if not supported:
            outcome = ReasoningOutcome(
                outcome_class=OutcomeClass.CANNOT_ASSESS,
                rule_track=track,
                applied_rule_set_id=artifact.artifact_id,
            )
            return DeterministicAssessment(
                outcome=outcome,
                reason_codes=codes + [ReasoningReasonCode.MEANS_TEST_INCOMPLETE],
                applied_artifact_ids=applied_ids,
            )
        codes.append(ReasoningReasonCode.AUTOMATIC_TRACK_APPLIED)
        outcome = ReasoningOutcome(
            outcome_class=OutcomeClass.LIKELY_ELIGIBLE,
            rule_track=track,
            comparison=IncomeThresholdComparison.NOT_APPLICABLE,
            applied_rule_set_id=artifact.artifact_id,
        )
        gates = evaluate_evidence_gates(
            request=request,
            evidence=evidence,
            rules=rule_set,
            citations=[],
            assessment_date=assessment_date,
            threshold_computed=True,
        )
        return DeterministicAssessment(
            outcome=outcome,
            reason_codes=codes,
            applied_artifact_ids=applied_ids,
            evidence_gates=gates,
        )

    if track != RuleTrack.MEANS_TEST_8_TO_69 or artifact.means_test_rates is None:
        codes.append(ReasoningReasonCode.MEANS_TEST_INCOMPLETE)
        outcome = ReasoningOutcome(
            outcome_class=OutcomeClass.CANNOT_ASSESS,
            rule_track=track,
            applied_rule_set_id=artifact.artifact_id,
        )
        return DeterministicAssessment(
            outcome=outcome, reason_codes=codes, applied_artifact_ids=applied_ids
        )

    marital = request.marital_living
    if marital is None or request.income is None:
        codes.append(ReasoningReasonCode.MEANS_TEST_INCOMPLETE)
        outcome = ReasoningOutcome(
            outcome_class=OutcomeClass.CANNOT_ASSESS,
            rule_track=track,
            missing_fields=missing_fields_for_assessment(request),
            applied_rule_set_id=artifact.artifact_id,
        )
        return DeterministicAssessment(
            outcome=outcome, reason_codes=codes, applied_artifact_ids=applied_ids
        )

    key = _MARITAL_MAP[marital]
    base = artifact.means_test_rates.basic_weekly_threshold_eur[key]
    threshold = quantize_weekly_eur(
        base + _dependant_allowance(artifact, request) + _sum_allowable_expenses(request)
    )
    net_income = quantize_weekly_eur(request.income.net_weekly_income_after_tax_prsi_usc)
    cmp = compare_weekly_eur(net_income, threshold)

    semantics = artifact.boundary_semantics
    if cmp < 0:
        outcome_class = OutcomeClass.LIKELY_ELIGIBLE
        comparison = IncomeThresholdComparison.BELOW_THRESHOLD
    elif cmp == 0:
        outcome_class = (
            OutcomeClass.LIKELY_INELIGIBLE
            if semantics == ThresholdBoundarySemantics.AT_OR_ABOVE_THRESHOLD_LIKELY_INELIGIBLE
            else OutcomeClass.LIKELY_ELIGIBLE
        )
        comparison = IncomeThresholdComparison.AT_OR_ABOVE_THRESHOLD
    else:
        outcome_class = OutcomeClass.LIKELY_INELIGIBLE
        comparison = IncomeThresholdComparison.AT_OR_ABOVE_THRESHOLD

    codes.append(ReasoningReasonCode.MEANS_TEST_COMPUTED)
    outcome = ReasoningOutcome(
        outcome_class=outcome_class,
        rule_track=track,
        qualifying_threshold_weekly=threshold,
        net_weekly_income=net_income,
        comparison=comparison,
        applied_rule_set_id=artifact.artifact_id,
    )
    gates = evaluate_evidence_gates(
        request=request,
        evidence=evidence,
        rules=rule_set,
        citations=[],
        assessment_date=assessment_date,
        threshold_computed=True,
    )
    return DeterministicAssessment(
        outcome=outcome, reason_codes=codes, applied_artifact_ids=applied_ids, evidence_gates=gates
    )
