"""Evaluate evidence gates from domain signals (deterministic, no LLM)."""

from __future__ import annotations

from datetime import date, timedelta

from app.contracts.common import EvidenceGateResult, EvidenceReasonCode
from app.contracts.evidence import (
    ApprovalStatus,
    CorpusFreshnessStatus,
    EvidencePack,
    IngestedRuleSet,
)
from app.contracts.reasoning import Citation
from app.contracts.request import EligibilityRequest
from app.contracts.rule_artifacts import ApprovedRuleSet
from app.domain.completeness import input_contradictions, missing_fields_for_assessment

DEFAULT_MAX_CORPUS_AGE_DAYS = 14


def evaluate_evidence_gates(
    *,
    request: EligibilityRequest,
    evidence: EvidencePack | None,
    rules: ApprovedRuleSet | IngestedRuleSet | None,
    citations: list[Citation],
    assessment_date: date,
    threshold_computed: bool,
    max_corpus_age_days: int = DEFAULT_MAX_CORPUS_AGE_DAYS,
) -> EvidenceGateResult:
    passed: list[EvidenceReasonCode] = []
    failed: list[EvidenceReasonCode] = []

    missing = missing_fields_for_assessment(request)
    contradictions = input_contradictions(request)
    if missing:
        failed.append(EvidenceReasonCode.INPUT_INCOMPLETE)
    else:
        passed.append(EvidenceReasonCode.INPUT_COMPLETE)
    if contradictions:
        failed.append(EvidenceReasonCode.INPUT_CONTRADICTORY)

    if evidence is None:
        failed.extend(
            [
                EvidenceReasonCode.RETRIEVAL_FAILED,
                EvidenceReasonCode.CORPUS_STALE,
            ]
        )
    else:
        passed.append(EvidenceReasonCode.RETRIEVAL_OK)
        age = assessment_date - evidence.retrieved_at.date()
        if evidence.corpus_status == CorpusFreshnessStatus.DEGRADED:
            failed.append(EvidenceReasonCode.CORPUS_DEGRADED)
        elif evidence.corpus_status == CorpusFreshnessStatus.STALE or age > timedelta(
            days=max_corpus_age_days
        ):
            failed.append(EvidenceReasonCode.CORPUS_STALE)
        else:
            passed.append(EvidenceReasonCode.CORPUS_FRESH)

        if evidence.contradictory:
            failed.append(EvidenceReasonCode.CONTRADICTORY_EVIDENCE)
        else:
            passed.append(EvidenceReasonCode.NO_CONTRADICTORY_EVIDENCE)

        if (
            evidence.oldest_primary_effective_from
            and assessment_date < evidence.oldest_primary_effective_from
        ):
            failed.append(EvidenceReasonCode.SOURCE_NOT_EFFECTIVE_FOR_ASSESSMENT)
        else:
            passed.append(EvidenceReasonCode.SOURCE_EFFECTIVE_FOR_ASSESSMENT)

    if rules is None or rules.approval.status != ApprovalStatus.APPROVED:
        failed.append(EvidenceReasonCode.RULE_ARTIFACT_NOT_APPROVED)
    else:
        passed.append(EvidenceReasonCode.RULE_ARTIFACT_APPROVED)
        if rules.effective_from is not None and assessment_date < rules.effective_from:
            if EvidenceReasonCode.SOURCE_EFFECTIVE_FOR_ASSESSMENT in passed:
                passed.remove(EvidenceReasonCode.SOURCE_EFFECTIVE_FOR_ASSESSMENT)
            failed.append(EvidenceReasonCode.SOURCE_NOT_EFFECTIVE_FOR_ASSESSMENT)

    if threshold_computed:
        passed.append(EvidenceReasonCode.THRESHOLD_COMPUTED)
    else:
        failed.append(EvidenceReasonCode.THRESHOLD_NOT_COMPUTED)

    if citations:
        passed.append(EvidenceReasonCode.CITATIONS_BOUND)
    else:
        failed.append(EvidenceReasonCode.CITATIONS_NOT_BOUND)

    return EvidenceGateResult(passed_codes=passed, failed_codes=failed)
