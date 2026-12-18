"""Explicit human approval transitions for corpus releases."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from app.contracts.corpus_approval import (
    ApprovalTransitionError,
    CorpusApprovalScope,
    CorpusReleaseApprovalAudit,
    StructuredRuleApprovalScope,
)
from app.contracts.evidence import ApprovalRecord, ApprovalStatus
from app.contracts.ingestion_artifacts import ParseIssueSeverity
from app.corpus.integrity import AUDIT_FILENAME, seal_release, verify_release_integrity
from app.corpus.releases import load_manifest, load_review_packet, load_snapshots
from app.ingestion.storage import release_dir, sha256_bytes


def _save_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def reject_release(
    data_dir: Path,
    release_id: str,
    *,
    reviewer_id: str,
    confirm_reject: bool,
    reviewer_notes: str | None = None,
) -> CorpusReleaseApprovalAudit:
    if not confirm_reject:
        raise ApprovalTransitionError("reject requires --confirm-reject flag")
    manifest = load_manifest(data_dir, release_id)
    if manifest.approval.status == ApprovalStatus.APPROVED:
        raise ApprovalTransitionError("cannot reject an already approved release")
    now = datetime.now(UTC)
    record = ApprovalRecord(
        status=ApprovalStatus.REJECTED,
        approved_at=now,
        approver_id=reviewer_id,
    )
    manifest.approval = record
    root = release_dir(data_dir, release_id)
    _save_json(root / "manifest.json", manifest.model_dump(mode="json"))

    snapshots = load_snapshots(data_dir, release_id)
    for snap in snapshots:
        snap.approval = record
    _save_json(root / "snapshots.json", [s.model_dump(mode="json") for s in snapshots])

    audit = CorpusReleaseApprovalAudit(
        corpus_release_id=release_id,
        release_approval=record,
        snapshot_approvals={s.source_id: record for s in snapshots},
        rule_candidates_scope=StructuredRuleApprovalScope(
            corpus_release_id=release_id,
            approved_candidate_ids=[],
            approval=ApprovalRecord(status=ApprovalStatus.PENDING),
        ),
        reviewed_content_hashes=manifest.content_hashes,
        scope=CorpusApprovalScope(
            corpus_release_id=release_id,
            snapshot_source_ids=manifest.snapshot_source_ids,
            content_hashes=manifest.content_hashes,
        ),
        reviewer_notes=reviewer_notes,
    )
    (root / AUDIT_FILENAME).write_text(audit.model_dump_json(indent=2), encoding="utf-8")
    return audit


def approve_release(
    data_dir: Path,
    release_id: str,
    *,
    reviewer_id: str,
    confirm_approve: bool,
    reviewer_notes: str | None = None,
    fixture_label: str | None = None,
) -> CorpusReleaseApprovalAudit:
    if not confirm_approve:
        raise ApprovalTransitionError("approve requires --confirm-approve flag")
    if not reviewer_id.strip():
        raise ApprovalTransitionError("reviewer_id is required")

    manifest = load_manifest(data_dir, release_id)
    if manifest.approval.status == ApprovalStatus.REJECTED:
        raise ApprovalTransitionError("cannot approve a rejected release")
    if manifest.approval.status == ApprovalStatus.APPROVED:
        raise ApprovalTransitionError("release is already approved")

    review = load_review_packet(data_dir, release_id)
    if any(issue.severity == ParseIssueSeverity.ERROR for issue in review.parse_issues):
        raise ApprovalTransitionError(
            "release has parse ERROR issues; resolve or reject instead of approving"
        )

    root = release_dir(data_dir, release_id)
    snapshots = load_snapshots(data_dir, release_id)
    for source_id, expected in manifest.content_hashes.items():
        blob = root / "blobs" / f"{source_id}.bin"
        if not blob.exists():
            raise ApprovalTransitionError(f"missing blob for source {source_id}")
        if sha256_bytes(blob.read_bytes()) != expected:
            raise ApprovalTransitionError(f"blob hash mismatch for {source_id}")

    now = datetime.now(UTC)
    release_record = ApprovalRecord(
        status=ApprovalStatus.APPROVED,
        approved_at=now,
        approver_id=reviewer_id,
    )
    manifest.approval = release_record
    _save_json(root / "manifest.json", manifest.model_dump(mode="json"))

    snapshot_approvals: dict[str, ApprovalRecord] = {}
    for snap in snapshots:
        snap.approval = ApprovalRecord(
            status=ApprovalStatus.APPROVED,
            approved_at=now,
            approver_id=reviewer_id,
        )
        snapshot_approvals[snap.source_id] = snap.approval
    _save_json(root / "snapshots.json", [s.model_dump(mode="json") for s in snapshots])

    rule_scope = StructuredRuleApprovalScope(
        corpus_release_id=release_id,
        approved_candidate_ids=[],
        approval=ApprovalRecord(status=ApprovalStatus.PENDING),
    )

    audit = CorpusReleaseApprovalAudit(
        corpus_release_id=release_id,
        release_approval=release_record,
        snapshot_approvals=snapshot_approvals,
        rule_candidates_scope=rule_scope,
        reviewed_content_hashes=dict(manifest.content_hashes),
        scope=CorpusApprovalScope(
            corpus_release_id=release_id,
            snapshot_source_ids=manifest.snapshot_source_ids,
            content_hashes=manifest.content_hashes,
        ),
        reviewer_notes=reviewer_notes,
        fixture_label=fixture_label,
    )
    review.approval = release_record
    review.reviewer_notes = reviewer_notes
    (root / "review_packet.json").write_text(review.model_dump_json(indent=2), encoding="utf-8")
    (root / AUDIT_FILENAME).write_text(audit.model_dump_json(indent=2), encoding="utf-8")
    seal_release(data_dir, release_id, manifest.content_hashes)

    ok, errors = verify_release_integrity(data_dir, release_id)
    if not ok:
        raise ApprovalTransitionError(f"integrity verification failed after seal: {errors}")
    return audit


def require_approved_release(data_dir: Path, release_id: str) -> CorpusReleaseApprovalAudit:
    manifest = load_manifest(data_dir, release_id)
    if manifest.approval.status == ApprovalStatus.PENDING:
        raise ApprovalTransitionError("release is pending approval")
    if manifest.approval.status == ApprovalStatus.REJECTED:
        raise ApprovalTransitionError("release is rejected")
    ok, errors = verify_release_integrity(data_dir, release_id)
    if not ok:
        raise ApprovalTransitionError(f"release integrity failed: {errors}")
    audit_path = release_dir(data_dir, release_id) / AUDIT_FILENAME
    if not audit_path.exists():
        raise ApprovalTransitionError("approval audit missing")
    return CorpusReleaseApprovalAudit.model_validate_json(audit_path.read_text(encoding="utf-8"))
