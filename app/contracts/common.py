"""Shared enums and error types."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class ErrorCode(StrEnum):
    VALIDATION_ERROR = "validation_error"
    RETRIEVAL_ERROR = "retrieval_error"
    CORPUS_STALE = "corpus_stale"
    CORPUS_DEGRADED = "corpus_degraded"
    RULES_NOT_APPROVED = "rules_not_approved"
    SOURCE_NOT_EFFECTIVE = "source_not_effective"
    CONTRADICTORY_EVIDENCE = "contradictory_evidence"
    REASONING_ERROR = "reasoning_error"
    LLM_ERROR = "llm_error"
    TIMEOUT = "timeout"
    INTERNAL_ERROR = "internal_error"
    INPUT_INCOMPLETE = "input_incomplete"


class OutcomeClass(StrEnum):
    LIKELY_ELIGIBLE = "likely_eligible"
    LIKELY_INELIGIBLE = "likely_ineligible"
    UNCLEAR = "unclear"
    CANNOT_ASSESS = "cannot_assess"


class EvidenceReasonCode(StrEnum):
    """Machine-readable evidence gate reasons (no numeric confidence scores)."""

    INPUT_COMPLETE = "input_complete"
    INPUT_INCOMPLETE = "input_incomplete"
    INPUT_CONTRADICTORY = "input_contradictory"
    CORPUS_FRESH = "corpus_fresh"
    CORPUS_STALE = "corpus_stale"
    CORPUS_DEGRADED = "corpus_degraded"
    RULE_ARTIFACT_APPROVED = "rule_artifact_approved"
    RULE_ARTIFACT_NOT_APPROVED = "rule_artifact_not_approved"
    SOURCE_EFFECTIVE_FOR_ASSESSMENT = "source_effective_for_assessment"
    SOURCE_NOT_EFFECTIVE_FOR_ASSESSMENT = "source_not_effective_for_assessment"
    SOURCE_EFFECTIVE_DATES_VERIFIED = "source_effective_dates_verified"
    SOURCE_EFFECTIVE_DATES_UNVERIFIED = "source_effective_dates_unverified"
    RULE_EFFECTIVE_DATES_VERIFIED = "rule_effective_dates_verified"
    RULE_EFFECTIVE_DATES_UNVERIFIED = "rule_effective_dates_unverified"
    SYNTHETIC_ISOLATED_EFFECTIVE_DATE_WAIVER = "synthetic_isolated_effective_date_waiver"
    RETRIEVAL_OK = "retrieval_ok"
    RETRIEVAL_FAILED = "retrieval_failed"
    NO_CONTRADICTORY_EVIDENCE = "no_contradictory_evidence"
    CONTRADICTORY_EVIDENCE = "contradictory_evidence"
    THRESHOLD_COMPUTED = "threshold_computed"
    THRESHOLD_NOT_COMPUTED = "threshold_not_computed"
    CITATIONS_BOUND = "citations_bound"
    CITATIONS_NOT_BOUND = "citations_not_bound"


# Gates that must pass before LLM citation / indicative likely_* narrative is permitted.
NARRATIVE_REQUIRED_GATES: frozenset[EvidenceReasonCode] = frozenset(
    {
        EvidenceReasonCode.INPUT_COMPLETE,
        EvidenceReasonCode.CORPUS_FRESH,
        EvidenceReasonCode.RULE_ARTIFACT_APPROVED,
        EvidenceReasonCode.RETRIEVAL_OK,
        EvidenceReasonCode.NO_CONTRADICTORY_EVIDENCE,
        EvidenceReasonCode.THRESHOLD_COMPUTED,
        EvidenceReasonCode.CITATIONS_BOUND,
    }
)

# Must pass before citation binding or any substantive explanation text is generated.
NARRATIVE_PREREQUISITE_GATES: frozenset[EvidenceReasonCode] = (
    NARRATIVE_REQUIRED_GATES - {EvidenceReasonCode.CITATIONS_BOUND}
)


class WorkflowError(BaseModel):
    code: ErrorCode
    message: str
    detail: dict[str, Any] | None = None
    node: str | None = None


class EvidenceGateResult(BaseModel):
    """Explicit pass/fail gates for routing; replaces uncalibrated confidence scores."""

    passed_codes: list[EvidenceReasonCode] = Field(default_factory=list)
    failed_codes: list[EvidenceReasonCode] = Field(default_factory=list)

    @property
    def narrative_permitted(self) -> bool:
        passed = set(self.passed_codes)
        failed = set(self.failed_codes)
        if not NARRATIVE_REQUIRED_GATES.issubset(passed):
            return False
        if EvidenceReasonCode.RULE_EFFECTIVE_DATES_VERIFIED not in passed:
            return False
        if EvidenceReasonCode.SOURCE_EFFECTIVE_DATES_VERIFIED in passed:
            return EvidenceReasonCode.SOURCE_NOT_EFFECTIVE_FOR_ASSESSMENT not in failed
        if EvidenceReasonCode.SYNTHETIC_ISOLATED_EFFECTIVE_DATE_WAIVER in passed:
            return EvidenceReasonCode.SOURCE_EFFECTIVE_DATES_UNVERIFIED in failed
        return False

    @property
    def prerequisites_for_narrative_met(self) -> bool:
        passed = set(self.passed_codes)
        failed = set(self.failed_codes)
        if not NARRATIVE_PREREQUISITE_GATES.issubset(passed):
            return False
        if EvidenceReasonCode.SOURCE_EFFECTIVE_DATES_VERIFIED in passed:
            return EvidenceReasonCode.SOURCE_NOT_EFFECTIVE_FOR_ASSESSMENT not in failed
        if EvidenceReasonCode.SYNTHETIC_ISOLATED_EFFECTIVE_DATE_WAIVER in passed:
            return EvidenceReasonCode.SOURCE_EFFECTIVE_DATES_UNVERIFIED in failed
        return False
