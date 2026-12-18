"""HTTP response and fallback contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl

from app.contracts.common import EvidenceGateResult, OutcomeClass, WorkflowError
from app.contracts.reasoning import Citation


class DisclaimerBlock(BaseModel):
    text: str
    official_application_url: HttpUrl
    eligibility_calculator_url: HttpUrl | None = None


class EligibilityResponse(BaseModel):
    schema_version: Literal["1.0.0"] = "1.0.0"
    request_id: UUID
    scheme: Literal["gp_visit_card"] = "gp_visit_card"
    outcome_class: OutcomeClass
    evidence_gates: EvidenceGateResult
    summary: str
    explanation_md: str | None = None
    citations: list[Citation] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    errors: list[WorkflowError] = Field(default_factory=list)
    corpus_release_id: str | None = None
    applied_rule_set_id: str | None = None
    applied_rule_artifact_ids: list[str] = Field(default_factory=list)
    reason_codes: list[str] = Field(default_factory=list)
    disclaimers: DisclaimerBlock
    generated_at: datetime

    @property
    def narrative_permitted(self) -> bool:
        return self.evidence_gates.narrative_permitted


class FallbackResponse(BaseModel):
    schema_version: Literal["1.0.0"] = "1.0.0"
    request_id: UUID
    outcome_class: Literal[OutcomeClass.UNCLEAR, OutcomeClass.CANNOT_ASSESS]
    evidence_gates: EvidenceGateResult
    summary: str
    reasons: list[str]
    recommended_actions: list[str]
    official_links: list[HttpUrl]
    errors: list[WorkflowError] = Field(default_factory=list)


class ApiErrorResponse(BaseModel):
    """HTTP 422 — structurally invalid JSON / field constraints only."""

    request_id: UUID | None = None
    errors: list[WorkflowError]
