"""Regression: explanations cannot precede mandatory gates."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from app.contracts.graph import GraphState
from app.contracts.request import (
    EligibilityRequest,
    IncomeComponents,
    MaritalLivingSituation,
    ResidencyDeclaration,
)
from app.graph.deps import WorkflowDeps
from app.graph.nodes import evaluate_prerequisite_gates, generate_explanation
from app.settings import isolated_test_settings


def test_prerequisite_gate_clears_explanation_before_citations(tmp_path):
    deps = WorkflowDeps.from_settings(isolated_test_settings(tmp_path))
    req = EligibilityRequest(
        request_id=uuid4(),
        residency=ResidencyDeclaration(
            ordinarily_resident_in_ireland=True,
            intends_to_remain_at_least_one_year=True,
        ),
        age_years=40,
    )
    state = GraphState(request=req, assessment_date=date.today())
    out = evaluate_prerequisite_gates(state, deps=deps)
    assert out.get("explanation_md") is None
    assert out.get("citations") == []


def test_generate_explanation_rejects_without_narrative_permission(tmp_path):
    deps = WorkflowDeps.from_settings(isolated_test_settings(tmp_path))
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
    state = GraphState(request=req, assessment_date=date.today())
    with pytest.raises(AssertionError):
        generate_explanation(state, deps=deps)