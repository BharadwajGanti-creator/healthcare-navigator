"""LangGraph workflow integration and routing tests."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

import pytest
from app.contracts.common import ErrorCode, OutcomeClass, WorkflowError
from app.contracts.evidence import (
    AuthorityTier,
    CorpusFreshnessStatus,
    EvidenceChunk,
    EvidencePack,
)
from app.contracts.graph import GraphState
from app.contracts.request import (
    EligibilityRequest,
    IncomeComponents,
    MaritalLivingSituation,
    ResidencyDeclaration,
)
from app.graph.builder import build_workflow, run_workflow
from app.graph.deps import WorkflowDeps
from app.llm.stub import StubExplanationClient
from app.rules.loader import RuleLoadError, load_active_rule_set
from app.settings import RuntimeMode, isolated_test_settings
from tests.corpus_helpers import (
    approve_and_index_synthetic,
    approve_synthetic_rules,
    ingest_synthetic_release,
)


def _means_request(**kwargs) -> EligibilityRequest:
    base = dict(
        request_id=uuid4(),
        residency=ResidencyDeclaration(
            ordinarily_resident_in_ireland=True,
            intends_to_remain_at_least_one_year=True,
        ),
        age_years=35,
        marital_living=MaritalLivingSituation.SINGLE_LIVING_ALONE,
        income=IncomeComponents(net_weekly_income_after_tax_prsi_usc=Decimal("250.00")),
    )
    base.update(kwargs)
    return EligibilityRequest(**base)


def _bootstrap(tmp_path) -> WorkflowDeps:
    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)
    approve_synthetic_rules(tmp_path, release_id)
    return WorkflowDeps.from_settings(isolated_test_settings(tmp_path))


def test_graph_clarification_path(tmp_path):
    deps = _bootstrap(tmp_path)
    req = EligibilityRequest(
        request_id=uuid4(),
        residency=ResidencyDeclaration(
            ordinarily_resident_in_ireland=True,
            intends_to_remain_at_least_one_year=True,
        ),
        age_years=40,
    )
    final = run_workflow(req, deps)
    assert final.reasoning is not None
    assert final.reasoning.outcome_class == OutcomeClass.CANNOT_ASSESS
    assert "marital_living" in final.reasoning.missing_fields
    assert final.evidence is None


def test_graph_synthetic_means_with_test_config(tmp_path):
    deps = _bootstrap(tmp_path)
    final = run_workflow(_means_request(), deps)
    assert final.request.request_id
    assert final.corpus_release_id
    assert final.reasoning is not None
    assert final.rule_set is not None
    if final.fallback_message:
        assert final.reasoning.outcome_class.value.startswith("likely_") or (
            final.reasoning.outcome_class == OutcomeClass.UNCLEAR
        )
    else:
        assert final.explanation_md
        assert "Deterministic explanation stub" in final.explanation_md
        assert "generate_explanation" in final.workflow_trace


def test_production_loader_rejects_test_only_rules(tmp_path):
    release_id = ingest_synthetic_release(tmp_path)
    approve_synthetic_rules(tmp_path, release_id)
    with pytest.raises(RuleLoadError, match="test_only"):
        load_active_rule_set(
            tmp_path,
            assessment_date=date.today(),
            allow_test_only=True,
            runtime_mode=RuntimeMode.PRODUCTION,
        )


def test_graph_production_deps_reject_test_rules(tmp_path):
    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)
    approve_synthetic_rules(tmp_path, release_id)
    deps = WorkflowDeps(
        data_dir=tmp_path,
        runtime_mode=RuntimeMode.PRODUCTION,
        allow_test_fixtures=False,
        llm_client=StubExplanationClient(),
        llm_enabled=False,
        llm_include_financial_amounts=False,
        llm_max_tokens=600,
        llm_timeout_s=20.0,
    )
    final = run_workflow(_means_request(), deps)
    assert any(e.code == ErrorCode.RULES_NOT_APPROVED for e in final.errors)
    assert final.fallback_message


def test_graph_missing_release_fallback(tmp_path):
    deps = WorkflowDeps.from_settings(isolated_test_settings(tmp_path))
    final = run_workflow(_means_request(), deps)
    assert any(e.code == ErrorCode.RETRIEVAL_ERROR for e in final.errors)
    assert final.fallback_message


def test_graph_stale_corpus_routes_fallback(tmp_path):
    deps = _bootstrap(tmp_path)

    def fake_retrieve(state, *, deps):
        pack = EvidencePack(
            corpus_release_id="x",
            retrieved_at=datetime.now(UTC) - timedelta(days=90),
            assessment_date=date.today(),
            chunks=[
                EvidenceChunk(
                    chunk_id="c1",
                    source_id="s1",
                    corpus_release_id="x",
                    text="means test",
                    heading_path=["Means"],
                    authority_tier=AuthorityTier.PRIMARY,
                )
            ],
            corpus_status=CorpusFreshnessStatus.STALE,
            retrieval_reason_codes=["retrieval_ok"],
        )
        return {
            "evidence": pack,
            "corpus_release_id": "x",
            "errors": [
                WorkflowError(
                    code=ErrorCode.CORPUS_STALE,
                    message="corpus stale",
                    node="retrieve_evidence",
                )
            ],
        }

    with patch("app.graph.nodes.retrieve_evidence", fake_retrieve):
        app2 = build_workflow(deps)
        final = GraphState.model_validate(
            app2.invoke(
                {
                    "request": _means_request(),
                    "errors": [],
                    "workflow_trace": [],
                    "timing_events": [],
                }
            )
        )
    assert final.fallback_message


def test_graph_contradictory_evidence(tmp_path):
    deps = _bootstrap(tmp_path)

    def fake_retrieve(state, *, deps):
        pack = EvidencePack(
            corpus_release_id="x",
            retrieved_at=datetime.now(UTC),
            assessment_date=date.today(),
            chunks=[
                EvidenceChunk(
                    chunk_id="c1",
                    source_id="s1",
                    corpus_release_id="x",
                    text="means",
                    heading_path=["T"],
                    authority_tier=AuthorityTier.PRIMARY,
                )
            ],
            contradictory=True,
            corpus_status=CorpusFreshnessStatus.FRESH,
            retrieval_reason_codes=["retrieval_ok"],
        )
        return {"evidence": pack, "corpus_release_id": "x", "errors": []}

    app2 = build_workflow(deps)
    with patch("app.graph.nodes.retrieve_evidence", fake_retrieve):
        final = GraphState.model_validate(
            app2.invoke(
                {
                    "request": _means_request(),
                    "errors": [],
                    "workflow_trace": [],
                    "timing_events": [],
                }
            )
        )
    assert final.fallback_message
    assert "generate_explanation" not in final.workflow_trace


def test_graph_no_cycle_back_to_start(tmp_path):
    deps = _bootstrap(tmp_path)
    graph = build_workflow(deps).get_graph()
    for edge in graph.edges:
        dst = edge[1] if isinstance(edge, tuple) and len(edge) > 1 else edge
        assert dst != "__start__"


def test_graph_propagates_ids(tmp_path):
    deps = _bootstrap(tmp_path)
    req = _means_request()
    final = run_workflow(req, deps)
    assert final.request.request_id == req.request_id
    assert final.corpus_release_id
    assert final.reasoning and final.reasoning.applied_rule_set_id


def test_isolated_settings_helper(tmp_path):
    s = isolated_test_settings(tmp_path)
    assert s.allow_test_fixtures is True