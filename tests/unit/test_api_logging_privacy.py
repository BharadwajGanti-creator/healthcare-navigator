"""Regression: applicant request fields must not appear in application logs."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from decimal import Decimal
from uuid import UUID

import pytest
from app.main import create_app
from app.settings import isolated_test_settings
from fastapi.testclient import TestClient
from tests.corpus_helpers import (
    approve_and_index_synthetic,
    approve_synthetic_rules,
    ingest_synthetic_release,
)
from tests.integration.test_graph_workflow import _means_request


@pytest.fixture
def log_capture(caplog):
    caplog.set_level(logging.INFO)
    for name in ("hcnav.api", "hcnav.workflow"):
        logging.getLogger(name).setLevel(logging.INFO)
    return caplog


def test_assess_logs_never_include_applicant_fields(tmp_path, log_capture):
    settings = isolated_test_settings(tmp_path)
    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)
    approve_synthetic_rules(tmp_path, release_id)

    req = _means_request(
        request_id=UUID("15af3fe1-c792-4250-879c-991ec4ff8122"),
        age_years=41,
        receives_carers_benefit_or_allowance=True,
    )
    req.income.net_weekly_income_after_tax_prsi_usc = Decimal("250.00")

    sensitive_markers = [
        '"age_years": 41',
        "age_years=41",
        "250.00",
        "single_living_alone",
        "ordinarily_resident",
        "receives_carers",
        "net_weekly_income",
        '"marital_living"',
        '"dependants"',
    ]

    with TestClient(create_app(settings)) as client:
        r = client.post(
            "/v1/eligibility/gp-visit-card",
            json={"data": req.model_dump(mode="json")},
        )
    assert r.status_code == 200
    combined = "\n".join(r.message for r in log_capture.records)
    for marker in sensitive_markers:
        assert marker not in combined
    workflow_lines = [ln for ln in combined.splitlines() if ln.startswith("{")]
    assert workflow_lines, "expected structured workflow JSON logs"
    for ln in workflow_lines:
        payload = json.loads(ln)
        blob = json.dumps(payload).lower()
        assert "age_years" not in blob
        assert "marital_living" not in blob
        if payload.get("event") in {"assess_started", "assessment_complete"}:
    # Validate legitimate operational metadata.
            assert payload["request_id"] == str(req.request_id)
            UUID(payload["correlation_id"])
            datetime.fromisoformat(payload["ts"])

            if "corpus_release_id" in payload:
                 assert payload["corpus_release_id"] == release_id

            operational_fields = {
                "ts",
                "request_id",
                "correlation_id",
                "corpus_release_id",
            }

            applicant_check = {
                key: value
                for key, value in payload.items()
                if key not in operational_fields
            }

            assert "250" not in json.dumps(applicant_check)