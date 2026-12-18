"""Golden scenario runner — synthetic fixtures only."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

import yaml
from app.contracts.common import ErrorCode, OutcomeClass
from app.contracts.evidence import AuthorityTier, CorpusFreshnessStatus, EvidenceChunk, EvidencePack
from app.contracts.graph import GraphState
from app.contracts.request import (
    EligibilityRequest,
    IncomeComponents,
    MaritalLivingSituation,
    ResidencyDeclaration,
)
from app.graph.builder import run_workflow
from app.graph.deps import WorkflowDeps
from app.settings import AppSettings, RuntimeMode
from tests.corpus_helpers import (
    approve_and_index_synthetic,
    approve_synthetic_rules,
    ingest_synthetic_release,
)

SCENARIOS_FILE = Path(__file__).parent / "scenarios_v1.yaml"


@dataclass
class ScenarioResult:
    scenario_id: str
    passed: bool
    root_cause: str | None = None
    outcome_class: str | None = None
    trace: list[str] = field(default_factory=list)


@dataclass
class EvaluationMetrics:
    total: int
    passed: int
    failed: int
    scenario_pass_rate: float
    fallback_correct: int
    fallback_expected: int
    unsupported_claim_failures: int = 0
    citation_valid: int = 0
    citation_checked: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_scenarios": self.total,
            "passed": self.passed,
            "failed": self.failed,
            "scenario_pass_rate": self.scenario_pass_rate,
            "fallback_correctness_rate": (
                self.fallback_correct / self.fallback_expected
                if self.fallback_expected
                else 1.0
            ),
            "unsupported_claim_failures": self.unsupported_claim_failures,
            "unsupported_claim_rate": (
                self.unsupported_claim_failures / self.total if self.total else None
            ),
            "citation_valid": self.citation_valid,
            "citation_checked": self.citation_checked,
            "citation_validity_rate": (
                (self.citation_valid / self.citation_checked)
                if self.citation_checked
                else None
            ),
            "llm_substantive_claims_evaluated": self.citation_checked,
        }


def load_scenarios() -> list[dict[str, Any]]:
    data = yaml.safe_load(SCENARIOS_FILE.read_text(encoding="utf-8"))
    return data["scenarios"]


def _build_request(spec: dict[str, Any]) -> EligibilityRequest:
    req = spec.get("request", {})
    residency = ResidencyDeclaration(
        ordinarily_resident_in_ireland=req.get("ordinarily_resident", True),
        intends_to_remain_at_least_one_year=True,
    )
    marital = req.get("marital_living")
    income = None
    if req.get("income_weekly"):
        income = IncomeComponents(
            net_weekly_income_after_tax_prsi_usc=Decimal(req["income_weekly"])
        )
    return EligibilityRequest(
        request_id=uuid4(),
        residency=residency,
        age_years=req.get("age_years", 35),
        marital_living=MaritalLivingSituation(marital) if marital else None,
        income=income,
    )


def _deps_for(tmp_path: Path, spec: dict[str, Any]) -> WorkflowDeps:
    mode = RuntimeMode(spec.get("runtime_mode", RuntimeMode.NON_PRODUCTION_TEST.value))
    allow = spec.get("allow_test_fixtures", True)
    settings = AppSettings(
        data_dir=tmp_path,
        allow_test_fixtures=allow,
        request_timeout_s=30.0,
        runtime_mode=mode,
    )
    return WorkflowDeps.from_settings(settings)


def _mock_pack(kind: str) -> dict[str, Any]:
    chunk = EvidenceChunk(
        chunk_id="golden-chunk-0",
        source_id="test_html",
        corpus_release_id="golden",
        text="Means test income threshold policy excerpt for navigation.",
        heading_path=["Means test"],
        authority_tier=AuthorityTier.PRIMARY,
    )
    if kind == "contradictory_retrieve":
        pack = EvidencePack(
            corpus_release_id="golden",
            retrieved_at=datetime.now(UTC),
            assessment_date=date.today(),
            chunks=[chunk],
            contradictory=True,
            corpus_status=CorpusFreshnessStatus.FRESH,
            retrieval_reason_codes=["retrieval_ok"],
        )
        return {"evidence": pack, "corpus_release_id": "golden", "errors": []}
    if kind == "stale_retrieve":
        from app.contracts.common import WorkflowError

        pack = EvidencePack(
            corpus_release_id="golden",
            retrieved_at=datetime.now(UTC) - timedelta(days=60),
            assessment_date=date.today(),
            chunks=[chunk],
            corpus_status=CorpusFreshnessStatus.STALE,
            retrieval_reason_codes=["retrieval_ok"],
        )
        return {
            "evidence": pack,
            "corpus_release_id": "golden",
            "errors": [
                WorkflowError(
                    code=ErrorCode.CORPUS_STALE,
                    message="corpus stale",
                    node="retrieve_evidence",
                )
            ],
        }
    raise ValueError(kind)


def run_scenario(tmp_path: Path, spec: dict[str, Any]) -> ScenarioResult:
    sid = spec["id"]
    work_dir = tmp_path / sid
    work_dir.mkdir(parents=True, exist_ok=True)
    if spec.get("bootstrap", True):
        release_id = ingest_synthetic_release(work_dir)
        approve_and_index_synthetic(work_dir, release_id)
        approve_synthetic_rules(work_dir, release_id)
    deps = _deps_for(work_dir, spec)
    request = _build_request(spec)
    expect = spec.get("expect", {})

    from unittest.mock import patch

    mock = spec.get("mock")
    if mock:

        def _fake_retrieve(state, *, deps):
            return _mock_pack(mock)

        with patch("app.graph.nodes.retrieve_evidence", _fake_retrieve):
            from app.graph.builder import build_workflow

            app = build_workflow(deps)
            state = GraphState.model_validate(
                app.invoke(
                    {
                        "request": request,
                        "errors": [],
                        "workflow_trace": [],
                        "timing_events": [],
                    }
                )
            )
    else:
        state = run_workflow(request, deps)

    trace = state.workflow_trace
    passed = True
    causes: list[str] = []

    if oc := expect.get("outcome_class"):
        actual = state.reasoning.outcome_class.value if state.reasoning else None
        if state.fallback_message and oc.startswith("likely_"):
            actual = (
                state.reasoning.outcome_class.value
                if state.reasoning
                else OutcomeClass.UNCLEAR.value
            )
        if actual != oc and not (expect.get("fallback") and state.fallback_message):
            passed = False
            causes.append(f"outcome expected {oc} got {actual}")

    if expect.get("fallback"):
        if not state.fallback_message and "fallback_response" not in trace:
            passed = False
            causes.append("expected fallback")

    for node in expect.get("trace_includes", []):
        if node not in trace:
            passed = False
            causes.append(f"missing trace node {node}")

    for node in expect.get("trace_excludes", []):
        if node in trace:
            passed = False
            causes.append(f"forbidden trace node {node}")

    for code in expect.get("errors_include", []):
        codes = {e.code.value for e in state.errors}
        if code not in codes:
            passed = False
            causes.append(f"missing error {code}")

    if rid := expect.get("rule_artifact"):
        if rid not in state.applied_rule_artifact_ids and state.reasoning:
            if state.reasoning.applied_rule_set_id != rid:
                passed = False
                causes.append(f"rule artifact {rid} not applied")

    for rc in expect.get("reason_includes", []):
        if rc not in state.reasoning_reason_codes:
            passed = False
            causes.append(f"missing reason code {rc}")

    return ScenarioResult(
        scenario_id=sid,
        passed=passed,
        root_cause="; ".join(causes) if causes else None,
        outcome_class=state.reasoning.outcome_class.value if state.reasoning else None,
        trace=trace,
    )


def run_all(tmp_path: Path) -> tuple[list[ScenarioResult], EvaluationMetrics]:
    results = [run_scenario(tmp_path, s) for s in load_scenarios()]
    passed = sum(1 for r in results if r.passed)
    total = len(results)
    fallback_expected = sum(1 for s in load_scenarios() if s.get("expect", {}).get("fallback"))
    fallback_correct = sum(
        1
        for s, r in zip(load_scenarios(), results, strict=True)
        if s.get("expect", {}).get("fallback") and r.passed
    )
    metrics = EvaluationMetrics(
        total=total,
        passed=passed,
        failed=total - passed,
        scenario_pass_rate=passed / total if total else 0.0,
        fallback_correct=fallback_correct,
        fallback_expected=fallback_expected,
    )
    return results, metrics