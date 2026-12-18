"""Corpus, provenance and retrieval contracts."""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field, HttpUrl, model_validator


class AuthorityTier(StrEnum):
    PRIMARY = "primary"
    SECONDARY = "secondary"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class ApprovalRecord(BaseModel):
    status: ApprovalStatus
    approved_at: datetime | None = None
    approver_id: str | None = None

    @model_validator(mode="after")
    def approved_requires_metadata(self) -> ApprovalRecord:
        if self.status == ApprovalStatus.APPROVED and self.approved_at is None:
            raise ValueError("approved_at required when approval status is approved")
        return self


class SourceSnapshot(BaseModel):
    source_id: str
    canonical_url: HttpUrl
    fetched_at: datetime
    content_sha256: str
    authority_tier: AuthorityTier
    effective_from: date | None = None
    parser_version: str
    approval: ApprovalRecord
    secondary_corroboration_source_ids: list[str] = Field(default_factory=list)


class EvidenceChunk(BaseModel):
    chunk_id: str
    source_id: str
    corpus_release_id: str
    authority_tier: AuthorityTier
    text: str
    heading_path: list[str] = Field(default_factory=list)
    byte_offset_start: int | None = None
    byte_offset_end: int | None = None
    page_number: int | None = None


class CorpusFreshnessStatus(StrEnum):
    FRESH = "fresh"
    STALE = "stale"
    DEGRADED = "degraded"


class EvidencePack(BaseModel):
    corpus_release_id: str
    retrieved_at: datetime
    assessment_date: date
    chunks: list[EvidenceChunk]
    corpus_status: CorpusFreshnessStatus
    contradictory: bool = False
    contradiction_detail: str | None = None
    oldest_primary_effective_from: date | None = None
    has_unknown_effective_dates: bool = False
    retrieval_reason_codes: list[str] = Field(default_factory=list)
    source_content_hashes: dict[str, str] = Field(default_factory=dict)


class IngestedRateTable(BaseModel):
    table_id: str
    source_id: str
    content_sha256: str
    effective_from: date
    approval: ApprovalRecord
    payload: dict[str, Any]


class IngestedRuleSet(BaseModel):
    scheme: Literal["gp_visit_card"]
    corpus_release_id: str
    effective_from: date
    approval: ApprovalRecord
    rate_tables: list[IngestedRateTable]
    expense_categories: list[str]

    @model_validator(mode="after")
    def approved_for_reasoning(self) -> IngestedRuleSet:
        if self.approval.status != ApprovalStatus.APPROVED:
            raise ValueError("IngestedRuleSet must be human-approved before reasoning")
        return self
