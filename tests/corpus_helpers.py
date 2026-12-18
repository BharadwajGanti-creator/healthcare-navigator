"""Synthetic fixture approval helpers — NOT HSE policy approval."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

from app.contracts.ingestion import IngestionJobRequest
from app.corpus.activation import activate_release
from app.corpus.approval import approve_release
from app.corpus.releases import load_manifest
from app.ingestion.pipeline import IngestionOptions, run_ingestion
from app.retrieval.fts_index import activate_index, build_index
from app.rules.approval import activate_rule_set, approve_artifact, submit_pending

SYNTHETIC_FIXTURE_LABEL = "SYNTHETIC-TEST-FIXTURE-NOT-HSE-POLICY"
SYNTHETIC_REVIEWER = "synthetic-test-reviewer@example.test"

INGEST_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "ingestion"
REGISTRY_TEST = INGEST_FIXTURES / "registry_test.yaml"


def ingest_synthetic_release(data_dir: Path) -> str:
    job = IngestionJobRequest(job_id=uuid4())
    result = run_ingestion(
        job,
        IngestionOptions(
            data_dir=data_dir,
            registry_path=REGISTRY_TEST,
            fixture_dir=INGEST_FIXTURES,
            live_fetch=False,
        ),
    )
    assert result.success, result.errors
    return result.corpus_release_id


def approve_and_index_synthetic(data_dir: Path, release_id: str) -> None:
    approve_release(
        data_dir,
        release_id,
        reviewer_id=SYNTHETIC_REVIEWER,
        confirm_approve=True,
        fixture_label=SYNTHETIC_FIXTURE_LABEL,
        reviewer_notes="Automated test approval only",
    )
    activate_release(
        data_dir,
        release_id,
        performed_by=SYNTHETIC_REVIEWER,
        confirm_activate=True,
        fixture_label=SYNTHETIC_FIXTURE_LABEL,
    )
    build_index(data_dir, release_id, force=True)
    activate_index(data_dir, release_id)


RULE_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "rules" / "synthetic_gp_visit_v1.json"


def approve_synthetic_rules(data_dir: Path, release_id: str) -> None:
    manifest = load_manifest(data_dir, release_id)
    template = json.loads(RULE_FIXTURE.read_text(encoding="utf-8"))
    template["corpus_release_id"] = release_id
    template["source_content_sha256"] = manifest.content_hashes.get("test_html", "unknown")
    from app.contracts.evidence import ApprovalRecord, ApprovalStatus
    from app.contracts.rule_artifacts import ApprovedRuleArtifact

    artifact = ApprovedRuleArtifact.model_validate(template)
    artifact.approval = ApprovalRecord(status=ApprovalStatus.PENDING)
    submit_pending(data_dir, artifact)
    approve_artifact(
        data_dir,
        artifact.artifact_id,
        reviewer_id=SYNTHETIC_REVIEWER,
        confirm_approve=True,
        allow_test_only=True,
        fixture_label=SYNTHETIC_FIXTURE_LABEL,
    )
    activate_rule_set(
        data_dir,
        release_id,
        reviewer_id=SYNTHETIC_REVIEWER,
        confirm_activate=True,
        allow_test_only=True,
    )
