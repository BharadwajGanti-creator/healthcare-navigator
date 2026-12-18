from __future__ import annotations

import logging
from datetime import date

from fastapi import APIRouter, HTTPException, Request

from app.api.logging_redact import redact_payload
from app.api.mapper import to_eligibility_response
from app.contracts.common import ErrorCode, WorkflowError
from app.contracts.request import EligibilityRequestEnvelope
from app.contracts.response import ApiErrorResponse, EligibilityResponse
from app.graph.builder import run_workflow
from app.graph.deps import WorkflowDeps
from app.observability.logging import log_workflow_event

router = APIRouter(tags=["eligibility"])
logger = logging.getLogger("hcnav.api")


@router.post(
    "/v1/eligibility/gp-visit-card",
    response_model=EligibilityResponse,
    responses={422: {"model": ApiErrorResponse}, 503: {"model": ApiErrorResponse}},
)
def assess_gp_visit_card(body: EligibilityRequestEnvelope, request: Request) -> EligibilityResponse:
    settings = request.app.state.settings
    req = body.data
    deps = WorkflowDeps.from_settings(settings)

    if not settings.allow_test_fixtures:
        from app.corpus.activation import load_active_pointer
        from app.rules.loader import RuleLoadError, load_active_rule_set

        if load_active_pointer(settings.data_dir) is None:
            raise HTTPException(
                status_code=503,
                detail=ApiErrorResponse(
                    request_id=req.request_id,
                    errors=[
                        WorkflowError(
                            code=ErrorCode.RETRIEVAL_ERROR,
                            message="no active approved corpus",
                        )
                    ],
                ).model_dump(mode="json"),
            )
        try:
            load_active_rule_set(
                settings.data_dir,
                assessment_date=date.today(),
                allow_test_only=False,
                runtime_mode=settings.runtime_mode,
            )
        except RuleLoadError as exc:
            raise HTTPException(
                status_code=503,
                detail=ApiErrorResponse(
                    request_id=req.request_id,
                    errors=[
                        WorkflowError(code=ErrorCode.RULES_NOT_APPROVED, message=str(exc))
                    ],
                ).model_dump(mode="json"),
            ) from exc

    logger.info(
        "assess request_id=%s payload=%s",
        req.request_id,
        redact_payload(req.model_dump(mode="json")),
    )
    try:
        final = run_workflow(req, deps)
    except Exception as exc:
        logger.exception("workflow error request_id=%s", req.request_id)
        raise HTTPException(
            status_code=503,
            detail=ApiErrorResponse(
                request_id=req.request_id,
                errors=[WorkflowError(code=ErrorCode.INTERNAL_ERROR, message="workflow failed")],
            ).model_dump(mode="json"),
        ) from exc
    response = to_eligibility_response(final, settings)
    correlation_id = getattr(request.state, "correlation_id", str(req.request_id))
    log_workflow_event(
        request_id=req.request_id,
        correlation_id=correlation_id,
        event="assessment_complete",
        outcome_class=response.outcome_class.value,
        narrative_permitted=response.narrative_permitted,
        corpus_release_id=response.corpus_release_id,
        gate_failures=final.evidence_gates.failed_codes if final.evidence_gates else [],
        trace=final.workflow_trace,
    )
    return response