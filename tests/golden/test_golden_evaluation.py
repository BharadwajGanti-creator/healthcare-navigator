"""End-to-end golden evaluation — synthetic policy only."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from app.contracts.common import OutcomeClass
from app.contracts.graph import GraphState
from app.contracts.request import (
    EligibilityRequest,
    IncomeComponents,
    MaritalLivingSituation,
    ResidencyDeclaration,
)
from app.domain.gp_visit_card.engine import assess_deterministic
from app.graph.deps import WorkflowDeps
from app.graph.nodes import (
    bind_citations,
    evaluate_narrative_gates,
    evaluate_prerequisite_gates,
    generate_explanation,
)
from app.retrieval.service import retrieve_lexical
from app.rules.loader import load_active_rule_set
from app.settings import AppSettings, RuntimeMode, isolated_test_settings
from tests.corpus_helpers import (
    approve_and_index_synthetic,
    approve_synthetic_rules,
    ingest_synthetic_release,
)
from tests.golden.runner import run_all


def test_golden_suite_metrics(tmp_path):
    results, metrics = run_all(tmp_path)
    failures = [r for r in results if not r.passed]
    report_lines = ["Golden failure analysis:"]
    for f in failures:
        report_lines.append(f"  - {f.scenario_id}: {f.root_cause}")
    if failures:
        pytest.fail("\n".join(report_lines) + f"\nMetrics: {metrics.to_dict()}")
    assert metrics.scenario_pass_rate == 1.0


def test_runtime_rejects_production_plus_allow_test_flag():
    with pytest.raises(ValueError, match="allow_test_fixtures"):
        AppSettings(
            data_dir="data",
            allow_test_fixtures=True,
            request_timeout_s=30.0,
            runtime_mode=RuntimeMode.PRODUCTION,
        )


def test_gate_order_explanation_after_full_gates(tmp_path):
    release = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release)
    approve_synthetic_rules(tmp_path, release)
    deps = WorkflowDeps.from_settings(isolated_test_settings(tmp_path))
    rules = load_active_rule_set(
        tmp_path,
        assessment_date=date.today(),
        allow_test_only=True,
        runtime_mode=deps.runtime_mode,
    )
    evidence = retrieve_lexical(tmp_path, query="means test", corpus_release_id=release)
    req = EligibilityRequest(
        request_id=uuid4(),
        residency=ResidencyDeclaration(
            ordinarily_resident_in_ireland=True,
            intends_to_remain_at_least_one_year=True,
        ),
        age_years=35,
        marital_living=MaritalLivingSituation.SINGLE_LIVING_ALONE,
        income=IncomeComponents(net_weekly_income_after_tax_prsi_usc=Decimal("250")),
    )
    assessment = assess_deterministic(
        req, rule_set=rules, evidence=evidence, assessment_date=date.today()
    )
    state = GraphState(
        request=req,
        evidence=evidence,
        rule_set=rules,
        reasoning=assessment.outcome,
        assessment_date=date.today(),
    )
    pre = evaluate_prerequisite_gates(state, deps=deps)
    assert pre.get("explanation_md") is None
    state = GraphState.model_validate({**state.model_dump(), **pre})
    if not state.evidence_gates or not state.evidence_gates.prerequisites_for_narrative_met:
        with pytest.raises(AssertionError):
            generate_explanation(state, deps=deps)
        return
    state = GraphState.model_validate({**state.model_dump(), **bind_citations(state, deps=deps)})
    state = GraphState.model_validate(
        {**state.model_dump(), **evaluate_narrative_gates(state, deps=deps)}
    )
    assert state.evidence_gates.narrative_permitted
    out = generate_explanation(state, deps=deps)
    assert out.get("explanation_md")
    assert "evaluate_prerequisite_gates" not in out


def test_metamorphic_income_monotonicity(tmp_path):
    release = ingest_synthetic_release(tmp_path)
    approve_synthetic_rules(tmp_path, release)
    deps = WorkflowDeps.from_settings(isolated_test_settings(tmp_path))
    rules = load_active_rule_set(
        tmp_path,
        assessment_date=date.today(),
        allow_test_only=True,
        runtime_mode=deps.runtime_mode,
    )

    def assess(income: str) -> OutcomeClass:
        req = EligibilityRequest(
            request_id=uuid4(),
            residency=ResidencyDeclaration(
                ordinarily_resident_in_ireland=True,
                intends_to_remain_at_least_one_year=True,
            ),
            age_years=35,
            marital_living=MaritalLivingSituation.SINGLE_LIVING_ALONE,
            income=IncomeComponents(net_weekly_income_after_tax_prsi_usc=Decimal(income)),
        )
        return assess_deterministic(
            req, rule_set=rules, evidence=None, assessment_date=date.today()
        ).outcome.outcome_class

    assert assess("299.99") == OutcomeClass.LIKELY_ELIGIBLE
    assert assess("300.00") == OutcomeClass.LIKELY_INELIGIBLE
    assert assess("350.00") == OutcomeClass.LIKELY_INELIGIBLE