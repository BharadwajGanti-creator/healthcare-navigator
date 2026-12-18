"""Reasoning outputs and citation bindings."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl

from app.contracts.common import OutcomeClass
from app.contracts.money import MoneyEURWeekly
from app.domain.age_track import RuleTrack


class IncomeThresholdComparison(StrEnum):
    BELOW_THRESHOLD = "below_threshold"
    AT_OR_ABOVE_THRESHOLD = "at_or_above_threshold"
    NOT_APPLICABLE = "not_applicable"


class ReasoningOutcome(BaseModel):
    outcome_class: OutcomeClass
    rule_track: RuleTrack | Literal["none"] = "none"
    qualifying_threshold_weekly: MoneyEURWeekly | None = None
    net_weekly_income: MoneyEURWeekly | None = None
    comparison: IncomeThresholdComparison | None = None
    missing_fields: list[str] = Field(default_factory=list)
    applied_rule_set_id: str | None = None


class Citation(BaseModel):
    citation_id: str
    chunk_id: str
    canonical_url: HttpUrl
    label: str
    quoted_span: str | None = Field(default=None, max_length=500)
    source_id: str | None = None
    content_sha256: str | None = Field(default=None, max_length=128)
