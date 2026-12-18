"""Map graph state to API contracts."""

from __future__ import annotations

from datetime import UTC, datetime

from app.contracts.common import OutcomeClass
from app.contracts.graph import GraphState
from app.contracts.response import DisclaimerBlock, EligibilityResponse
from app.settings import AppSettings


def to_eligibility_response(state: GraphState, settings: AppSettings) -> EligibilityResponse:
    reasoning = state.reasoning
    outcome = reasoning.outcome_class if reasoning else OutcomeClass.UNCLEAR
    gates = state.evidence_gates
    if gates is None:
        from app.contracts.common import EvidenceGateResult

        gates = EvidenceGateResult(failed_codes=[], passed_codes=[])

    blocked_outcomes = {OutcomeClass.LIKELY_ELIGIBLE, OutcomeClass.LIKELY_INELIGIBLE}
    if state.fallback_message and outcome in blocked_outcomes:
        outcome = OutcomeClass.UNCLEAR

    summary = state.fallback_message or _summary_for(outcome, reasoning)
    reason_codes = list(state.reasoning_reason_codes)
    if state.evidence:
        reason_codes.extend(state.evidence.retrieval_reason_codes)

    return EligibilityResponse(
        request_id=state.request.request_id,
        outcome_class=outcome,
        evidence_gates=gates,
        summary=summary,
        explanation_md=state.explanation_md,
        citations=state.citations,
        missing_fields=reasoning.missing_fields if reasoning else [],
        errors=state.errors,
        corpus_release_id=state.corpus_release_id,
        applied_rule_set_id=reasoning.applied_rule_set_id if reasoning else None,
        applied_rule_artifact_ids=state.applied_rule_artifact_ids,
        reason_codes=sorted(set(reason_codes)),
        disclaimers=DisclaimerBlock(
            text=(
                "Indicative navigation only — not an HSE decision. "
                "Do not treat numeric examples in tests as official HSE policy."
            ),
            official_application_url=settings.hse_application_url,
        ),
        generated_at=datetime.now(UTC),
    )


def _summary_for(outcome: OutcomeClass, reasoning) -> str:
    if reasoning and reasoning.missing_fields:
        return "Additional information is required to continue assessment."
    return f"Indicative outcome: {outcome.value.replace('_', ' ')}."