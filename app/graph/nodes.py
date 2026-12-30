"""Deterministic LangGraph nodes — LLM optional after gates."""

from __future__ import annotations

from datetime import date

from app.contracts.common import (
    ErrorCode,
    EvidenceGateResult,
    EvidenceReasonCode,
    OutcomeClass,
    WorkflowError,
)
from app.contracts.corpus_approval import RetrievalReasonCode
from app.contracts.evidence import CorpusFreshnessStatus
from app.contracts.graph import GraphState, RoutingDecision
from app.contracts.reasoning import ReasoningOutcome
from app.domain.completeness import missing_fields_for_assessment
from app.domain.gates import evaluate_evidence_gates
from app.domain.gp_visit_card.engine import assess_deterministic
from app.graph.citations import bind_provenance_citations
from app.graph.deps import WorkflowDeps
from app.llm.prepare import prepare_explanation
from app.llm.verify import verify_explanation
from app.observability.logging import log_workflow_event
from app.retrieval.service import retrieve_lexical
from app.rules.loader import RuleLoadError, load_active_rule_set

_BLOCKING_RETRIEVAL = {
    RetrievalReasonCode.NO_ACTIVE_APPROVED_RELEASE.value,
    RetrievalReasonCode.RELEASE_NOT_APPROVED.value,
    RetrievalReasonCode.RELEASE_REJECTED.value,
    RetrievalReasonCode.RELEASE_PENDING.value,
    RetrievalReasonCode.INDEX_MISSING.value,
    RetrievalReasonCode.INDEX_INTEGRITY_FAILED.value,
    RetrievalReasonCode.RELEASE_INTEGRITY_FAILED.value,
}


def prepare_input(state: GraphState, *, deps: WorkflowDeps) -> dict:
    assessment = state.assessment_date or date.today()
    missing = missing_fields_for_assessment(state.request)
    updates: dict = {"assessment_date": assessment}
    if missing:
        updates["routing_decision"] = RoutingDecision.TO_CLARIFY
        updates["reasoning"] = ReasoningOutcome(
            outcome_class=OutcomeClass.CANNOT_ASSESS,
            missing_fields=missing,
        )
    else:
        updates["routing_decision"] = RoutingDecision.TO_REASON
    return updates


def retrieve_evidence(state: GraphState, *, deps: WorkflowDeps) -> dict:
    from app.corpus.activation import load_active_pointer

    active = load_active_pointer(deps.data_dir)
    release_id = active.corpus_release_id if active else None
    pack = retrieve_lexical(
        deps.data_dir,
        query=_retrieval_query(state),
        corpus_release_id=release_id,
        assessment_date=state.assessment_date or date.today(),
        top_k=5,
    )
    errors: list[WorkflowError] = []
    if any(code in _BLOCKING_RETRIEVAL for code in pack.retrieval_reason_codes):
        errors.append(
            WorkflowError(
                code=ErrorCode.RETRIEVAL_ERROR,
                message="approved evidence unavailable",
                detail={"codes": pack.retrieval_reason_codes},
                node="retrieve_evidence",
            )
        )
    if pack.corpus_status == CorpusFreshnessStatus.STALE:
        errors.append(
            WorkflowError(
                code=ErrorCode.CORPUS_STALE, message="corpus stale", node="retrieve_evidence"
            )
        )
    if pack.corpus_status == CorpusFreshnessStatus.DEGRADED:
        errors.append(
            WorkflowError(
                code=ErrorCode.CORPUS_DEGRADED,
                message="corpus degraded",
                node="retrieve_evidence",
            )
        )
    if RetrievalReasonCode.NO_MATCHES.value in pack.retrieval_reason_codes:
        errors.append(
            WorkflowError(
                code=ErrorCode.RETRIEVAL_ERROR,
                message="no evidence matches",
                node="retrieve_evidence",
            )
        )
    return {"evidence": pack, "corpus_release_id": pack.corpus_release_id, "errors": errors}


def load_rules(state: GraphState, *, deps: WorkflowDeps) -> dict:
    errors: list[WorkflowError] = []
    try:
        rule_set = load_active_rule_set(
            deps.data_dir,
            assessment_date=state.assessment_date or date.today(),
            allow_test_only=deps.synthetic_artifacts_permitted,
            runtime_mode=deps.runtime_mode,
        )
    except RuleLoadError as exc:
        errors.append(
            WorkflowError(
                code=ErrorCode.RULES_NOT_APPROVED,
                message=str(exc),
                node="load_rules",
            )
        )
        return {"errors": errors}
    return {"rule_set": rule_set, "errors": errors}


def deterministic_reason(state: GraphState, *, deps: WorkflowDeps) -> dict:
    assessment = assess_deterministic(
        state.request,
        rule_set=state.rule_set,
        evidence=state.evidence,
        assessment_date=state.assessment_date or date.today(),
    )
    return {
        "reasoning": assessment.outcome,
        "reasoning_reason_codes": [c.value for c in assessment.reason_codes],
        "applied_rule_artifact_ids": assessment.applied_artifact_ids,
        "evidence_gates": assessment.evidence_gates,
    }


def _threshold_computed(state: GraphState) -> bool:
    if not state.reasoning:
        return False
    if state.reasoning.qualifying_threshold_weekly is not None:
        return True
    if state.reasoning.outcome_class == OutcomeClass.LIKELY_ELIGIBLE:
        return state.reasoning.comparison is not None
    return state.reasoning.outcome_class in {
        OutcomeClass.LIKELY_INELIGIBLE,
        OutcomeClass.LIKELY_ELIGIBLE,
    }


def _gate_kwargs(deps: WorkflowDeps) -> dict:
    return {
        "allow_synthetic_effective_date_waiver": deps.synthetic_artifacts_permitted,
    }


def evaluate_prerequisite_gates(state: GraphState, *, deps: WorkflowDeps) -> dict:
    """Mandatory integrity/approval/freshness gates before citations or explanation."""
    gates = evaluate_evidence_gates(
        request=state.request,
        evidence=state.evidence,
        rules=state.rule_set,
        citations=[],
        assessment_date=state.assessment_date or date.today(),
        threshold_computed=_threshold_computed(state),
        **_gate_kwargs(deps),
    )
    return {"evidence_gates": gates, "explanation_md": None, "citations": []}


def bind_citations(state: GraphState, *, deps: WorkflowDeps) -> dict:
    """Attach citation bindings only — no narrative prose."""
    citations, cite_errors = bind_provenance_citations(deps.data_dir, state.evidence)
    updates: dict = {"citations": citations}
    if cite_errors:
        updates["citations"] = []
        updates["errors"] = [*state.errors, *cite_errors]
    return updates


def evaluate_narrative_gates(state: GraphState, *, deps: WorkflowDeps) -> dict:
    gates = evaluate_evidence_gates(
        request=state.request,
        evidence=state.evidence,
        rules=state.rule_set,
        citations=state.citations,
        assessment_date=state.assessment_date or date.today(),
        threshold_computed=_threshold_computed(state),
        **_gate_kwargs(deps),
    )
    return {"evidence_gates": gates}



def generate_explanation(
    state: GraphState,
    *,
    deps: WorkflowDeps,
) -> dict:
    """Generate an explanation using only transmitted evidence."""

    assert state.evidence_gates
    assert state.evidence_gates.narrative_permitted
    assert state.reasoning and state.evidence

    # Preserve the existing default behavior.
    if not deps.llm_enabled:
        outcome = state.reasoning.outcome_class.value
        track = state.reasoning.rule_track

        explanation = (
            "[Deterministic explanation stub "
            "— not a live LLM.]\n\n"
            f"Indicative outcome: **{outcome}** "
            f"(track: {track}). "
            "This summarises structured reasoning "
            "only; confirm with HSE official sources."
        )

        return {
            "explanation_md": explanation,
            "explanation_verified": True,
        }

    try:
        prepared = prepare_explanation(
            reasoning=state.reasoning,
            evidence=state.evidence,
            budgeted=deps.llm_budgeted_context,
            max_input_tokens=(
                deps.llm_input_token_budget
            ),
            max_chunks=deps.llm_context_max_chunks,
            model_name=deps.llm_model,
            include_financial_amounts=(
                deps.llm_include_financial_amounts
            ),
            max_output_tokens=deps.llm_max_tokens,
            timeout_s=deps.llm_timeout_s,
        )

        selected = prepared.selected_evidence

        # Bind provenance before invoking the model.
        citations, citation_errors = (
            bind_provenance_citations(
                deps.data_dir,
                selected,
                max_citations=len(selected.chunks),
            )
        )

        selected_ids = {
            chunk.chunk_id
            for chunk in selected.chunks
        }

        bound_ids = {
            citation.chunk_id
            for citation in citations
        }

        if citation_errors or bound_ids != selected_ids:
            return _explanation_failure(
                "selected_provenance_failed"
            )

        llm_out = deps.llm_client.explain(
            prepared.request
        )

        verification = verify_explanation(
            output=llm_out,
            reasoning=state.reasoning,
            evidence=selected,
        )

    except Exception:
        return _explanation_failure(
            "explanation_preparation_or_provider_failed"
        )

    log_workflow_event(
        request_id=state.request.request_id,
        event="llm_verification",
        claims_total=verification.claims_total,
        claims_supported=verification.claims_supported,
        claims_unsupported=verification.claims_unsupported,
        unsupported_claim_rate=(
            verification.unsupported_claim_rate
        ),
        ok=verification.ok,
    )

    if not verification.ok:
        return _explanation_failure(
            "selected_evidence_verification_failed"
        )

    cited_ids = {
        chunk_id
        for claim in llm_out.claims
        for chunk_id in claim.chunk_ids
    }

    published_citations = [
        citation
        for citation in citations
        if citation.chunk_id in cited_ids
    ]

    citation_map = {
        citation.chunk_id: citation.citation_id
        for citation in published_citations
    }

    claim_lines = []

    for claim in llm_out.claims:
        references = ", ".join(
            citation_map[chunk_id]
            for chunk_id in claim.chunk_ids
        )
        claim_lines.append(
            f"- {claim.text.strip()} [{references}]"
        )

    body = "\n".join(claim_lines)

    body += (
        "\n\nIndicative navigation only "
        "— confirm with HSE official sources."
    )

    return {
        "explanation_md": body,
        "explanation_verified": True,
        "citations": published_citations,
    }


def _explanation_failure(reason: str) -> dict:
    """Do not publish unverified generated content."""

    return {
        "fallback_message": (
            "Unable to provide a verified explanation. "
            "Please confirm with HSE official sources."
        ),
        "explanation_md": None,
        "explanation_verified": False,
        "citations": [],
        "errors": [
            WorkflowError(
                code=ErrorCode.LLM_ERROR,
                message="Explanation verification failed",
                detail={"reason": reason},
                node="generate_explanation",
            )
        ],
    }


def clarify_response(state: GraphState, *, deps: WorkflowDeps) -> dict:
    missing = (
        state.reasoning.missing_fields
        if state.reasoning and state.reasoning.missing_fields
        else missing_fields_for_assessment(state.request)
    )
    gate = EvidenceGateResult(
        failed_codes=[EvidenceReasonCode.INPUT_INCOMPLETE],
        passed_codes=[],
    )
    return {
        "explanation_md": f"More information is required: {', '.join(missing)}",
        "evidence_gates": gate,
        "routing_decision": RoutingDecision.TO_RESPOND,
    }


def fallback_response(state: GraphState, *, deps: WorkflowDeps) -> dict:
    gate = state.evidence_gates
    if gate is None:
        gate = evaluate_evidence_gates(
            request=state.request,
            evidence=state.evidence,
            rules=state.rule_set,
            citations=[],
            assessment_date=state.assessment_date or date.today(),
            threshold_computed=False,
            **_gate_kwargs(deps),
        )
    reasoning = state.reasoning or ReasoningOutcome(outcome_class=OutcomeClass.UNCLEAR)
    return {
        "fallback_message": state.fallback_message
        or "Unable to provide an indicative eligibility assessment safely.",
        "explanation_md": None,
        "evidence_gates": gate,
        "reasoning": reasoning,
        "routing_decision": RoutingDecision.TO_RESPOND,
    }


def infrastructure_ok(state: GraphState) -> bool:
    if any(
        e.code
        in {
            ErrorCode.RETRIEVAL_ERROR,
            ErrorCode.RULES_NOT_APPROVED,
            ErrorCode.CORPUS_STALE,
            ErrorCode.CORPUS_DEGRADED,
        }
        for e in state.errors
    ):
        return False
    if state.rule_set is None:
        return False
    if state.evidence is None:
        return False
    if any(code in _BLOCKING_RETRIEVAL for code in state.evidence.retrieval_reason_codes):
        return False
    return True


def route_after_prepare(state: GraphState) -> str:
    if state.routing_decision == RoutingDecision.TO_CLARIFY:
        return "clarify"
    return "retrieve"


def route_after_load(state: GraphState) -> str:
    if not infrastructure_ok(state):
        return "fallback"
    return "reason"


def route_after_prerequisite_gates(state: GraphState) -> str:
    gates = state.evidence_gates
    if gates is None or not gates.prerequisites_for_narrative_met:
        return "fallback"
    return "bind_citations"


def route_after_narrative_gates(state: GraphState) -> str:
    if state.evidence_gates and state.evidence_gates.narrative_permitted:
        return "generate_explanation"
    return "fallback"


def route_after_explanation(state: GraphState) -> str:
    if state.fallback_message:
        return "fallback"
    return "__end__"


def _retrieval_query(state: GraphState) -> str:
    parts = ["gp", "visit", "card", "means", "test"]
    if state.request.receives_carers_benefit_or_allowance:
        parts.extend(["carer", "allowance"])
    return " ".join(parts)