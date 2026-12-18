"""Human corpus approval audit (separate from eligibility rule approval)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from app.contracts.evidence import ApprovalRecord


class ApprovalTransitionError(Exception):
    """Invalid approval state change."""


class CorpusApprovalScope(BaseModel):
    """What the human reviewer approved for retrieval indexing."""

    corpus_release_id: str
    snapshot_source_ids: list[str]
    content_hashes: dict[str, str]
    scheme: Literal["gp_visit_card"] = "gp_visit_card"


class StructuredRuleApprovalScope(BaseModel):
    """
    Eligibility rule candidates — never approved by corpus release approval.
    """

    corpus_release_id: str
    approved_candidate_ids: list[str] = Field(default_factory=list)
    approval: ApprovalRecord


class CorpusReleaseApprovalAudit(BaseModel):
    corpus_release_id: str
    release_approval: ApprovalRecord
    snapshot_approvals: dict[str, ApprovalRecord]
    rule_candidates_scope: StructuredRuleApprovalScope
    reviewed_content_hashes: dict[str, str]
    scope: CorpusApprovalScope
    reviewer_notes: str | None = None
    fixture_label: str | None = Field(
        default=None,
        description="Non-null only for synthetic test demonstrations",
    )


class ReleaseIntegritySeal(BaseModel):
    corpus_release_id: str
    sealed_at: datetime
    file_hashes: dict[str, str]
    content_hashes: dict[str, str]


class ActiveCorpusPointer(BaseModel):
    corpus_release_id: str
    activated_at: datetime
    activated_by: str
    previous_release_id: str | None = None
    fixture_label: str | None = None


class ActivationHistoryEntry(BaseModel):
    action: Literal["activate", "rollback"]
    corpus_release_id: str
    performed_at: datetime
    performed_by: str
    previous_release_id: str | None = None


class RetrievalReasonCode(StrEnum):
    OK = "ok"
    NO_ACTIVE_APPROVED_RELEASE = "no_active_approved_release"
    RELEASE_NOT_APPROVED = "release_not_approved"
    RELEASE_REJECTED = "release_rejected"
    RELEASE_PENDING = "release_pending"
    INDEX_MISSING = "index_missing"
    INDEX_INTEGRITY_FAILED = "index_integrity_failed"
    RELEASE_INTEGRITY_FAILED = "release_integrity_failed"
    EMPTY_QUERY = "empty_query"
    NO_MATCHES = "no_matches"
    UNKNOWN_EFFECTIVE_DATES = "unknown_effective_dates"
