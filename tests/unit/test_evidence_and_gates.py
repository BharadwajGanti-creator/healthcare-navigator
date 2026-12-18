from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from app.contracts.common import EvidenceReasonCode
from app.contracts.evidence import (
    ApprovalRecord,
    ApprovalStatus,
    AuthorityTier,
    CorpusFreshnessStatus,
    EvidenceChunk,
    EvidencePack,
    IngestedRuleSet,
    SourceSnapshot,
)
from app.contracts.reasoning import Citation
from app.contracts.request import (
    EligibilityRequest,
    IncomeComponents,
    MaritalLivingSituation,
    ResidencyDeclaration,
)
from app.domain.gates import evaluate_evidence_gates
from pydantic import ValidationError


def means_request() -> EligibilityRequest:
    return EligibilityRequest(
        request_id=uuid4(),
        residency=ResidencyDeclaration(
            ordinarily_resident_in_ireland=True,
            intends_to_remain_at_least_one_year=True,
        ),
        age_years=30,
        marital_living=MaritalLivingSituation.SINGLE_LIVING_ALONE,
        income=IncomeComponents(net_weekly_income_after_tax_prsi_usc=Decimal("300")),
    )


def approved_rules() -> IngestedRuleSet:
    return IngestedRuleSet(
        scheme="gp_visit_card",
        corpus_release_id="rel-001",
        effective_from=date(2024, 1, 1),
        approval=ApprovalRecord(
            status=ApprovalStatus.APPROVED,
            approved_at=datetime(2024, 1, 2, tzinfo=UTC),
            approver_id="operator",
        ),
        rate_tables=[],
        expense_categories=["childcare"],
    )


def evidence_pack() -> EvidencePack:
    return EvidencePack(
        corpus_release_id="rel-001",
        retrieved_at=datetime.now(UTC),
        assessment_date=date.today(),
        chunks=[
            EvidenceChunk(
                chunk_id="c1",
                source_id="hse_gpv_8_69",
                corpus_release_id="rel-001",
                authority_tier=AuthorityTier.PRIMARY,
                text="Means test overview.",
            )
        ],
        corpus_status=CorpusFreshnessStatus.FRESH,
        oldest_primary_effective_from=date(2024, 1, 1),
        has_unknown_effective_dates=False,
    )


def test_approval_record_requires_timestamp():
    with pytest.raises(ValidationError):
        ApprovalRecord(status=ApprovalStatus.APPROVED)


def test_ingested_rules_must_be_approved():
    with pytest.raises(ValidationError):
        IngestedRuleSet(
            scheme="gp_visit_card",
            corpus_release_id="rel",
            effective_from=date(2024, 1, 1),
            approval=ApprovalRecord(status=ApprovalStatus.PENDING),
            rate_tables=[],
            expense_categories=[],
        )


def test_gates_fail_when_input_incomplete():
    incomplete = EligibilityRequest(
        request_id=uuid4(),
        residency=ResidencyDeclaration(
            ordinarily_resident_in_ireland=True,
            intends_to_remain_at_least_one_year=True,
        ),
        age_years=30,
    )
    gates = evaluate_evidence_gates(
        request=incomplete,
        evidence=evidence_pack(),
        rules=approved_rules(),
        citations=[],
        assessment_date=date.today(),
        threshold_computed=False,
    )
    assert EvidenceReasonCode.INPUT_INCOMPLETE in gates.failed_codes
    assert not gates.narrative_permitted


def test_gates_pass_narrative_subset_with_fixtures():
    citation = Citation(
        citation_id="cit-1",
        chunk_id="c1",
        canonical_url="https://www2.hse.ie/services/schemes-allowances/gp-visit-cards/gp-visit-cards/",
        label="Overview",
    )
    gates = evaluate_evidence_gates(
        request=means_request(),
        evidence=evidence_pack(),
        rules=approved_rules(),
        citations=[citation],
        assessment_date=date.today(),
        threshold_computed=True,
    )
    assert EvidenceReasonCode.INPUT_COMPLETE in gates.passed_codes
    assert gates.narrative_permitted


def test_primary_snapshot_pending_allowed_at_ingestion_boundary():
    snap = SourceSnapshot(
        source_id="hse",
        canonical_url="https://www2.hse.ie/services/schemes-allowances/gp-visit-cards/gp-visit-cards/",
        fetched_at=datetime.now(UTC),
        content_sha256="abc",
        authority_tier=AuthorityTier.PRIMARY,
        parser_version="0.1.0",
        approval=ApprovalRecord(status=ApprovalStatus.PENDING),
    )
    assert snap.approval.status == ApprovalStatus.PENDING
