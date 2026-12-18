"""Ingestion outputs and human-review artifacts (not active eligibility rules)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field, HttpUrl

from app.contracts.evidence import ApprovalRecord, AuthorityTier, SourceSnapshot


class ParseIssueSeverity(StrEnum):
    WARNING = "warning"
    ERROR = "error"


class ParseIssue(BaseModel):
    source_id: str
    severity: ParseIssueSeverity
    message: str
    detail: dict[str, Any] | None = None


class ReleaseApprovalState(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class CorpusReleaseManifest(BaseModel):
    corpus_release_id: str
    scheme: Literal["gp_visit_card"]
    created_at: datetime
    parser_version: str
    approval: ApprovalRecord
    snapshot_source_ids: list[str]
    content_hashes: dict[str, str]
    parse_issue_count: int


class ProposedRuleCandidate(BaseModel):
    """
    Human-review stub — never activated automatically.
    Does not contain adjudicated numeric thresholds for production reasoning.
    """

    candidate_id: str
    source_id: str
    corpus_release_id: str
    heading_path: list[str] = Field(default_factory=list)
    excerpt_preview: str = Field(max_length=500)
    contains_currency_tokens: bool = False
    approval: ApprovalRecord


class HumanReviewPacket(BaseModel):
    corpus_release_id: str
    generated_at: datetime
    scheme: Literal["gp_visit_card"]
    snapshots: list[SourceSnapshot]
    parse_issues: list[ParseIssue]
    proposed_rule_candidates: list[ProposedRuleCandidate]
    discrepancies: list[str] = Field(default_factory=list)
    reviewer_notes: str | None = None
    approval: ApprovalRecord


class StoredEvidenceChunkRecord(BaseModel):
    """Serialized chunk with provenance (ingestion store; not retrieval index)."""

    chunk_id: str
    source_id: str
    corpus_release_id: str
    authority_tier: AuthorityTier
    text: str
    heading_path: list[str] = Field(default_factory=list)
    byte_offset_start: int | None = None
    byte_offset_end: int | None = None
    page_number: int | None = None
    source_canonical_url: HttpUrl
