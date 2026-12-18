"""Human-approved eligibility rule artifacts (separate from corpus approval)."""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, model_validator

from app.contracts.evidence import ApprovalRecord
from app.contracts.money import MoneyEURWeekly


class RuleArtifactSchemaVersion(StrEnum):
    V1_0_0 = "1.0.0"


class ThresholdBoundarySemantics(StrEnum):
    """
    Explicit comparison policy encoded in the artifact (TEST fixtures document semantics).
    below_threshold -> likely_eligible; at_or_above -> likely_ineligible for means test.
    """

    BELOW_THRESHOLD_LIKELY_ELIGIBLE = "below_threshold_likely_eligible"
    AT_OR_ABOVE_THRESHOLD_LIKELY_INELIGIBLE = "at_or_above_threshold_likely_ineligible"


class MaritalThresholdKey(StrEnum):
    SINGLE_LIVING_ALONE = "single_living_alone"
    SINGLE_LIVING_WITH_FAMILY = "single_living_with_family"
    MARRIED_OR_COHABITING = "married_or_cohabiting"
    SINGLE_PARENT = "single_parent"


class AutomaticTrackPolicy(BaseModel):
    age_under_8: bool = False
    age_70_or_over: bool = False
    carers_benefit_or_allowance: bool = False


class MeansTestRatesV1(BaseModel):
    basic_weekly_threshold_eur: dict[MaritalThresholdKey, MoneyEURWeekly]
    dependant_under_16_weekly_eur: MoneyEURWeekly
    dependant_16_plus_weekly_eur: MoneyEURWeekly


class ApprovedRuleArtifact(BaseModel):
    artifact_id: str
    schema_version: Literal["1.0.0"] = "1.0.0"
    scheme: Literal["gp_visit_card"]
    corpus_release_id: str
    source_id: str
    source_content_sha256: str
    evidence_chunk_id: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    test_only: bool = True
    fixture_label: str | None = None
    approval: ApprovalRecord
    boundary_semantics: ThresholdBoundarySemantics
    automatic_tracks: AutomaticTrackPolicy
    means_test_rates: MeansTestRatesV1 | None = None

    @model_validator(mode="after")
    def approved_metadata(self) -> ApprovedRuleArtifact:
        if self.approval.status.value == "approved" and self.approval.approved_at is None:
            raise ValueError("approved_at required when rule artifact is approved")
        if not self.test_only and self.fixture_label:
            raise ValueError("fixture_label only allowed for test_only artifacts")
        return self


class ActiveRuleSetPointer(BaseModel):
    artifact_id: str
    corpus_release_id: str
    activated_at: datetime
    activated_by: str
    test_only: bool


class ApprovedRuleSet(BaseModel):
    """Activated bundle of approved artifacts used by the deterministic engine."""

    scheme: Literal["gp_visit_card"]
    corpus_release_id: str
    artifacts: list[ApprovedRuleArtifact]
    approval: ApprovalRecord
    effective_from: date | None = None

    @model_validator(mode="after")
    def must_be_approved(self) -> ApprovedRuleSet:
        from app.contracts.evidence import ApprovalStatus

        if self.approval.status != ApprovalStatus.APPROVED:
            raise ValueError("ApprovedRuleSet must be human-approved")
        return self
