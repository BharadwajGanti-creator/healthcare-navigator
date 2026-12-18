"""Ingestion job contracts (scheduled workflow boundary)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.contracts.common import WorkflowError
from app.contracts.evidence import SourceSnapshot


class IngestionJobRequest(BaseModel):
    job_id: UUID
    force_refresh: bool = False
    source_ids: list[str] | None = None


class IngestionJobResult(BaseModel):
    job_id: UUID
    corpus_release_id: str
    snapshots: list[SourceSnapshot]
    success: bool
    errors: list[WorkflowError] = Field(default_factory=list)
    finished_at: datetime
