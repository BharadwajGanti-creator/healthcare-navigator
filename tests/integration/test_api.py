"""FastAPI TestClient integration tests."""

from __future__ import annotations

from contextlib import contextmanager
from unittest.mock import patch
from uuid import uuid4

from app.main import create_app
from app.settings import AppSettings, RuntimeMode, isolated_test_settings
from fastapi.testclient import TestClient
from tests.corpus_helpers import (
    approve_and_index_synthetic,
    approve_synthetic_rules,
    ingest_synthetic_release,
)
from tests.integration.test_graph_workflow import _means_request


def _envelope(req):
    return {"data": req.model_dump(mode="json")}


@contextmanager
def client_for(settings: AppSettings):
    with TestClient(create_app(settings)) as client:
        yield client


def test_health_live():
    settings = AppSettings(data_dir="data", allow_test_fixtures=False, request_timeout_s=30.0)
    with client_for(settings) as client:
        assert client.get("/health/live").json()["status"] == "live"


def test_health_ready_without_data_returns_503():
    settings = AppSettings(
        data_dir="data_missing", allow_test_fixtures=False, request_timeout_s=30.0
    )
    with client_for(settings) as client:
        assert client.get("/health/ready").status_code == 503


def test_malformed_request_422():
    settings = AppSettings(
        data_dir="data",
        allow_test_fixtures=True,
        request_timeout_s=30.0,
        runtime_mode=RuntimeMode.NON_PRODUCTION_TEST,
    )
    with client_for(settings) as client:
        assert (
            client.post("/v1/eligibility/gp-visit-card", json={"data": {"bad": True}}).status_code
            == 422
        )


def test_incomplete_valid_request_200_clarification(tmp_path):
    settings = isolated_test_settings(tmp_path)
    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)
    approve_synthetic_rules(tmp_path, release_id)
    from app.contracts.request import EligibilityRequest, ResidencyDeclaration

    req = EligibilityRequest(
        request_id=uuid4(),
        residency=ResidencyDeclaration(
            ordinarily_resident_in_ireland=True,
            intends_to_remain_at_least_one_year=True,
        ),
        age_years=40,
    )
    with client_for(settings) as client:
        r = client.post("/v1/eligibility/gp-visit-card", json=_envelope(req))
    assert r.status_code == 200
    body = r.json()
    assert body["outcome_class"] == "cannot_assess"
    assert "marital_living" in body["missing_fields"]


def test_synthetic_fixture_flow_when_test_flag_enabled(tmp_path):
    settings = isolated_test_settings(tmp_path)
    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)
    approve_synthetic_rules(tmp_path, release_id)
    req = _means_request()
    with client_for(settings) as client:
        r = client.post("/v1/eligibility/gp-visit-card", json=_envelope(req))
    assert r.status_code == 200
    body = r.json()
    assert body["request_id"] == str(req.request_id)
    assert body["corpus_release_id"]
    assert body.get("applied_rule_set_id") or body.get("applied_rule_artifact_ids")


def test_production_mode_503_without_approved_prod_rules(tmp_path):
    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)
    approve_synthetic_rules(tmp_path, release_id)
    settings = AppSettings(
        data_dir=tmp_path,
        allow_test_fixtures=False,
        request_timeout_s=30.0,
        runtime_mode=RuntimeMode.PRODUCTION,
    )
    with client_for(settings) as client:
        r = client.post("/v1/eligibility/gp-visit-card", json=_envelope(_means_request()))
    assert r.status_code == 503


def test_workflow_exception_returns_503(tmp_path):
    settings = isolated_test_settings(tmp_path)
    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)
    approve_synthetic_rules(tmp_path, release_id)
    with client_for(settings) as client:
        with patch("app.api.routes.eligibility.run_workflow", side_effect=RuntimeError("boom")):
            r = client.post("/v1/eligibility/gp-visit-card", json=_envelope(_means_request()))
    assert r.status_code == 503