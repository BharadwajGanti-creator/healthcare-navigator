"""LangGraph boundary state (future workflow)."""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field

from app.contracts.common import EvidenceGateResult, WorkflowError
from app.contracts.evidence import EvidencePack
from app.contracts.reasoning import Citation, ReasoningOutcome
from app.contracts.request import EligibilityRequest
from app.contracts.rule_artifacts import ApprovedRuleSet


class RoutingDecision(StrEnum):
    TO_CLARIFY = "to_clarify"
    TO_REASON = "to_reason"
    TO_CITE = "to_cite"
    TO_FALLBACK = "to_fallback"
    TO_RESPOND = "to_respond"


class GraphState(BaseModel):
    request: EligibilityRequest
    assessment_date: date | None = None
    evidence: EvidencePack | None = None
    rule_set: ApprovedRuleSet | None = None
    reasoning: ReasoningOutcome | None = None
    evidence_gates: EvidenceGateResult | None = None
    reasoning_reason_codes: list[str] = Field(default_factory=list)
    applied_rule_artifact_ids: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    explanation_md: str | None = None
    fallback_message: str | None = None
    routing_decision: RoutingDecision | None = None
    errors: list[WorkflowError] = Field(default_factory=list)
    corpus_release_id: str | None = None
    workflow_trace: list[str] = Field(default_factory=list)
    timing_events: list[dict] = Field(default_factory=list)
    explanation_verified: bool | None = None
