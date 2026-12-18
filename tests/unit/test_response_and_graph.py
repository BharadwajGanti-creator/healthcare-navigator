from datetime import UTC, datetime
from uuid import uuid4

from app.contracts.common import (
    ErrorCode,
    EvidenceGateResult,
    EvidenceReasonCode,
    OutcomeClass,
    WorkflowError,
)
from app.contracts.graph import GraphState, RoutingDecision
from app.contracts.request import EligibilityRequest, ResidencyDeclaration
from app.contracts.response import ApiErrorResponse, DisclaimerBlock, EligibilityResponse


def test_api_error_response_for_structural_failures():
    err = ApiErrorResponse(
        errors=[
            WorkflowError(code=ErrorCode.VALIDATION_ERROR, message="invalid age_years"),
        ]
    )
    assert err.errors[0].code == ErrorCode.VALIDATION_ERROR


def test_eligibility_response_uses_evidence_gates_not_confidence_score():
    req_id = uuid4()
    gates = EvidenceGateResult(failed_codes=[EvidenceReasonCode.INPUT_INCOMPLETE])
    resp = EligibilityResponse(
        request_id=req_id,
        outcome_class=OutcomeClass.CANNOT_ASSESS,
        evidence_gates=gates,
        summary="More information required.",
        missing_fields=["income"],
        disclaimers=DisclaimerBlock(
            text="Indicative only.",
            official_application_url="https://www2.hse.ie/services/schemes-allowances/gp-visit-cards/gp-visit-cards/",
        ),
        generated_at=datetime.now(UTC),
    )
    assert not resp.narrative_permitted


def test_graph_state_round_trip():
    request = EligibilityRequest(
        request_id=uuid4(),
        residency=ResidencyDeclaration(
            ordinarily_resident_in_ireland=True,
            intends_to_remain_at_least_one_year=True,
        ),
        age_years=72,
    )
    state = GraphState(request=request, routing_decision=RoutingDecision.TO_REASON)
    restored = GraphState.model_validate(state.model_dump(mode="json"))
    assert restored.request.age_years == 72
