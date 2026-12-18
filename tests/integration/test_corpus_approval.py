from pathlib import Path

import pytest
from app.contracts.corpus_approval import ApprovalTransitionError
from app.contracts.evidence import ApprovalStatus
from app.corpus.activation import activate_release, load_active_pointer, rollback_active
from app.corpus.approval import approve_release, reject_release, require_approved_release
from app.corpus.integrity import verify_release_integrity
from app.corpus.releases import load_manifest
from app.ingestion.storage import release_dir
from app.retrieval.fts_index import build_index
from tests.corpus_helpers import (
    SYNTHETIC_FIXTURE_LABEL,
    SYNTHETIC_REVIEWER,
    approve_and_index_synthetic,
    ingest_synthetic_release,
)


def test_cannot_approve_without_confirm(tmp_path: Path):
    release_id = ingest_synthetic_release(tmp_path)
    with pytest.raises(ApprovalTransitionError, match="confirm-approve"):
        approve_release(tmp_path, release_id, reviewer_id=SYNTHETIC_REVIEWER, confirm_approve=False)


def test_synthetic_approval_demo(tmp_path: Path):
    release_id = ingest_synthetic_release(tmp_path)
    audit = approve_release(
        tmp_path,
        release_id,
        reviewer_id=SYNTHETIC_REVIEWER,
        confirm_approve=True,
        fixture_label=SYNTHETIC_FIXTURE_LABEL,
    )
    assert audit.fixture_label == SYNTHETIC_FIXTURE_LABEL
    assert audit.rule_candidates_scope.approved_candidate_ids == []
    assert audit.release_approval.status == ApprovalStatus.APPROVED


def test_pending_release_cannot_build_index(tmp_path: Path):
    release_id = ingest_synthetic_release(tmp_path)
    with pytest.raises(ApprovalTransitionError):
        build_index(tmp_path, release_id)


def test_rejected_release_cannot_activate(tmp_path: Path):
    release_id = ingest_synthetic_release(tmp_path)
    reject_release(
        tmp_path,
        release_id,
        reviewer_id=SYNTHETIC_REVIEWER,
        confirm_reject=True,
    )
    with pytest.raises(ApprovalTransitionError):
        activate_release(
            tmp_path,
            release_id,
            performed_by=SYNTHETIC_REVIEWER,
            confirm_activate=True,
        )


def test_modified_blob_fails_integrity(tmp_path: Path):
    release_id = ingest_synthetic_release(tmp_path)
    approve_release(
        tmp_path,
        release_id,
        reviewer_id=SYNTHETIC_REVIEWER,
        confirm_approve=True,
        fixture_label=SYNTHETIC_FIXTURE_LABEL,
    )
    blob = release_dir(tmp_path, release_id) / "blobs" / "test_html.bin"
    blob.write_bytes(b"tampered")
    ok, errors = verify_release_integrity(tmp_path, release_id)
    assert not ok
    assert errors
    with pytest.raises(ApprovalTransitionError):
        require_approved_release(tmp_path, release_id)


def test_rollback_pointer(tmp_path: Path):
    first = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, first)
    second = ingest_synthetic_release(tmp_path)
    approve_release(
        tmp_path,
        second,
        reviewer_id=SYNTHETIC_REVIEWER,
        confirm_approve=True,
        fixture_label=SYNTHETIC_FIXTURE_LABEL,
    )
    activate_release(
        tmp_path,
        second,
        performed_by=SYNTHETIC_REVIEWER,
        confirm_activate=True,
        fixture_label=SYNTHETIC_FIXTURE_LABEL,
    )
    rollback_active(
        tmp_path,
        to_release_id=first,
        performed_by=SYNTHETIC_REVIEWER,
        confirm_rollback=True,
    )
    active = load_active_pointer(tmp_path)
    assert active
    assert active.corpus_release_id == first


def test_cannot_reapprove(tmp_path: Path):
    release_id = ingest_synthetic_release(tmp_path)
    approve_release(
        tmp_path,
        release_id,
        reviewer_id=SYNTHETIC_REVIEWER,
        confirm_approve=True,
        fixture_label=SYNTHETIC_FIXTURE_LABEL,
    )
    with pytest.raises(ApprovalTransitionError):
        approve_release(
            tmp_path,
            release_id,
            reviewer_id=SYNTHETIC_REVIEWER,
            confirm_approve=True,
        )


def test_parse_error_blocks_approval(tmp_path: Path):
    from app.contracts.ingestion_artifacts import ParseIssue, ParseIssueSeverity
    from app.corpus.releases import load_review_packet

    release_id = ingest_synthetic_release(tmp_path)
    review_path = release_dir(tmp_path, release_id) / "review_packet.json"
    review = load_review_packet(tmp_path, release_id)
    review.parse_issues.append(
        ParseIssue(source_id="test_html", severity=ParseIssueSeverity.ERROR, message="simulated")
    )
    review_path.write_text(review.model_dump_json(indent=2), encoding="utf-8")
    with pytest.raises(ApprovalTransitionError, match="parse ERROR"):
        approve_release(
            tmp_path,
            release_id,
            reviewer_id=SYNTHETIC_REVIEWER,
            confirm_approve=True,
        )
    manifest = load_manifest(tmp_path, release_id)
    assert manifest.approval.status == ApprovalStatus.PENDING
