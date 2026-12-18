"""Effective-date gate semantics — verified vs unknown vs synthetic waiver."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

from app.contracts.common import EvidenceReasonCode
from app.contracts.evidence import (
    ApprovalRecord,
    ApprovalStatus,
    AuthorityTier,
    CorpusFreshnessStatus,
    EvidenceChunk,
    EvidencePack,
    IngestedRuleSet,
)
from app.contracts.request import (
    EligibilityRequest,
    IncomeComponents,
    MaritalLivingSituation,
    ResidencyDeclaration,
)
from app.domain.gates import evaluate_evidence_gates


def _req() -> EligibilityRequest:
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


def _rules() -> IngestedRuleSet:
    return IngestedRuleSet(
        scheme="gp_visit_card",
        corpus_release_id="rel",
        effective_from=date(2020, 1, 1),
        approval=ApprovalRecord(
            status=ApprovalStatus.APPROVED,
            approved_at=datetime(2024, 1, 2, tzinfo=UTC),
            approver_id="operator",
        ),
        rate_tables=[],
        expense_categories=[],
    )


def _pack(*, unknown: bool) -> EvidencePack:
    return EvidencePack(
        corpus_release_id="rel",
        retrieved_at=datetime.now(UTC),
        assessment_date=date.today(),
        chunks=[
            EvidenceChunk(
                chunk_id="c1",
                source_id="s",
                corpus_release_id="rel",
                authority_tier=AuthorityTier.PRIMARY,
                text="x",
            )
        ],
        corpus_status=CorpusFreshnessStatus.FRESH,
        oldest_primary_effective_from=None if unknown else date(2020, 1, 1),
        has_unknown_effective_dates=unknown,
    )


def test_production_unknown_effective_dates_block_narrative():
    gates = evaluate_evidence_gates(
        request=_req(),
        evidence=_pack(unknown=True),
        rules=_rules(),
        citations=[],
        assessment_date=date.today(),
        threshold_computed=True,
        allow_synthetic_effective_date_waiver=False,
    )
    assert EvidenceReasonCode.SOURCE_EFFECTIVE_DATES_UNVERIFIED in gates.failed_codes
    assert not gates.narrative_permitted


def test_synthetic_waiver_allows_isolated_unknown_dates():
    gates = evaluate_evidence_gates(
        request=_req(),
        evidence=_pack(unknown=True),
        rules=_rules(),
        citations=[],
        assessment_date=date.today(),
        threshold_computed=True,
        allow_synthetic_effective_date_waiver=True,
    )
    assert EvidenceReasonCode.SYNTHETIC_ISOLATED_EFFECTIVE_DATE_WAIVER in gates.passed_codes
    assert gates.narrative_permitted is False  # still needs citations