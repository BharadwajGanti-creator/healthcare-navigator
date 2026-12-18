"""Compile LangGraph workflow."""

from __future__ import annotations

import operator
import time
import warnings
from typing import Annotated, Any

from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict

from app.contracts.graph import GraphState, RoutingDecision
from app.contracts.request import EligibilityRequest
from app.graph import nodes
from app.graph.deps import WorkflowDeps
from app.observability.logging import log_workflow_event

# Upstream LangGraph 0.4 pending deprecation on JsonPlusSerializer default `allowed_objects`.
# Compiling a state graph triggers import of that module; no public compile flag exists yet.
# Suppress locally so CI output stays actionable; see docs/architecture.md §1.4.
warnings.filterwarnings(
    "ignore",
    message="The default value of `allowed_objects`",
    category=UserWarning,
    module="langgraph.checkpoint.serde.jsonplus",
)


class WorkflowState(TypedDict, total=False):
    request: EligibilityRequest
    assessment_date: Any
    evidence: Any
    rule_set: Any
    reasoning: Any
    evidence_gates: Any
    reasoning_reason_codes: list[str]
    applied_rule_artifact_ids: list[str]
    citations: list
    explanation_md: str | None
    fallback_message: str | None
    routing_decision: RoutingDecision | None
    errors: Annotated[list, operator.add]
    corpus_release_id: str | None
    workflow_trace: Annotated[list, operator.add]
    timing_events: Annotated[list, operator.add]
    explanation_verified: bool | None


def _wrap(fn_name: str, deps: WorkflowDeps):
    def inner(state: WorkflowState) -> dict:
        fn = getattr(nodes, fn_name)
        gs = GraphState.model_validate(state)
        start = time.perf_counter()
        out = fn(gs, deps=deps)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        gate_failures = None
        if gates := out.get("evidence_gates"):
            gate_failures = getattr(gates, "failed_codes", None)
        elif gs.evidence_gates:
            gate_failures = gs.evidence_gates.failed_codes
        log_workflow_event(
            request_id=gs.request.request_id,
            event="workflow_node",
            node=fn_name,
            duration_ms=duration_ms,
            gate_failures=gate_failures,
            retrieval_codes=(
                gs.evidence.retrieval_reason_codes if gs.evidence else None
            ),
        )
        out["workflow_trace"] = [fn_name]
        out["timing_events"] = [{"node": fn_name, "duration_ms": duration_ms}]
        return out

    return inner


def build_workflow(deps: WorkflowDeps):
    graph = StateGraph(WorkflowState)

    graph.add_node("prepare", _wrap("prepare_input", deps))
    graph.add_node("retrieve", _wrap("retrieve_evidence", deps))
    graph.add_node("load_rules", _wrap("load_rules", deps))
    graph.add_node("reason", _wrap("deterministic_reason", deps))
    graph.add_node("gate_prerequisites", _wrap("evaluate_prerequisite_gates", deps))
    graph.add_node("bind_citations", _wrap("bind_citations", deps))
    graph.add_node("gate_narrative", _wrap("evaluate_narrative_gates", deps))
    graph.add_node("generate_explanation", _wrap("generate_explanation", deps))
    graph.add_node("clarify", _wrap("clarify_response", deps))
    graph.add_node("fallback", _wrap("fallback_response", deps))

    graph.add_edge(START, "prepare")
    graph.add_conditional_edges(
        "prepare",
        lambda s: nodes.route_after_prepare(GraphState.model_validate(s)),
        {"clarify": "clarify", "retrieve": "retrieve"},
    )
    graph.add_edge("clarify", END)
    graph.add_edge("retrieve", "load_rules")
    graph.add_conditional_edges(
        "load_rules",
        lambda s: nodes.route_after_load(GraphState.model_validate(s)),
        {"fallback": "fallback", "reason": "reason"},
    )
    graph.add_edge("reason", "gate_prerequisites")
    graph.add_conditional_edges(
        "gate_prerequisites",
        lambda s: nodes.route_after_prerequisite_gates(GraphState.model_validate(s)),
        {"fallback": "fallback", "bind_citations": "bind_citations"},
    )
    graph.add_edge("bind_citations", "gate_narrative")
    graph.add_conditional_edges(
        "gate_narrative",
        lambda s: nodes.route_after_narrative_gates(GraphState.model_validate(s)),
        {"fallback": "fallback", "generate_explanation": "generate_explanation"},
    )
    graph.add_conditional_edges(
        "generate_explanation",
        lambda s: nodes.route_after_explanation(GraphState.model_validate(s)),
        {"fallback": "fallback", "__end__": END},
    )
    graph.add_edge("fallback", END)

    return graph.compile()


def run_workflow(request: EligibilityRequest, deps: WorkflowDeps) -> GraphState:
    app = build_workflow(deps)
    initial: WorkflowState = {
        "request": request,
        "errors": [],
        "workflow_trace": [],
        "timing_events": [],
    }
    final = app.invoke(initial)
    return GraphState.model_validate(final)