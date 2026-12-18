"""Rule artifact approval transitions (separate from corpus approval)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from app.contracts.corpus_approval import ApprovalTransitionError
from app.contracts.evidence import ApprovalRecord, ApprovalStatus
from app.contracts.rule_artifacts import ApprovedRuleArtifact, ApprovedRuleSet
from app.rules.storage import (
    approved_path,
    load_artifact,
    pending_path,
    seal_artifact,
    verify_approved_artifact,
    write_active_rule_set,
)


def _rejected_path(data_dir: Path, artifact_id: str) -> Path:
    from app.rules.storage import rules_root

    return rules_root(data_dir) / "rejected" / f"{artifact_id}.json"


def submit_pending(data_dir: Path, artifact: ApprovedRuleArtifact) -> None:
    if artifact.approval.status != ApprovalStatus.PENDING:
        raise ApprovalTransitionError("new artifacts must start pending")
    path = pending_path(data_dir, artifact.artifact_id)
    if path.exists():
        raise ApprovalTransitionError("artifact id already pending")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(artifact.model_dump_json(indent=2), encoding="utf-8")


def approve_artifact(
    data_dir: Path,
    artifact_id: str,
    *,
    reviewer_id: str,
    confirm_approve: bool,
    allow_test_only: bool,
    fixture_label: str | None = None,
) -> ApprovedRuleArtifact:
    if not confirm_approve:
        raise ApprovalTransitionError("rule approve requires --confirm-approve")
    path = pending_path(data_dir, artifact_id)
    if not path.exists():
        raise ApprovalTransitionError("pending artifact not found")
    artifact = load_artifact(path)
    if not artifact.test_only and not allow_test_only:
        raise ApprovalTransitionError(
            "non-test artifacts cannot be approved without explicit production review flag"
        )
    if artifact.test_only and not fixture_label:
        raise ApprovalTransitionError("test_only artifacts require --fixture-label")
    if artifact.means_test_rates is None and not any(
        (
            artifact.automatic_tracks.age_under_8,
            artifact.automatic_tracks.age_70_or_over,
            artifact.automatic_tracks.carers_benefit_or_allowance,
        )
    ):
        raise ApprovalTransitionError("artifact incomplete: no means rates or automatic tracks")

    now = datetime.now(UTC)
    artifact.approval = ApprovalRecord(
        status=ApprovalStatus.APPROVED,
        approved_at=now,
        approver_id=reviewer_id,
    )
    artifact.fixture_label = fixture_label
    dest = approved_path(data_dir, artifact_id)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(artifact.model_dump_json(indent=2), encoding="utf-8")
    seal_artifact(dest)
    path.unlink()
    if not verify_approved_artifact(dest):
        raise ApprovalTransitionError("integrity seal verification failed")
    return artifact


def reject_artifact(
    data_dir: Path,
    artifact_id: str,
    *,
    reviewer_id: str,
    confirm_reject: bool,
) -> None:
    if not confirm_reject:
        raise ApprovalTransitionError("rule reject requires --confirm-reject")
    path = pending_path(data_dir, artifact_id)
    artifact = load_artifact(path)
    artifact.approval = ApprovalRecord(
        status=ApprovalStatus.REJECTED,
        approved_at=datetime.now(UTC),
        approver_id=reviewer_id,
    )
    dest = _rejected_path(data_dir, artifact_id)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(artifact.model_dump_json(indent=2), encoding="utf-8")
    path.unlink()


def activate_rule_set(
    data_dir: Path,
    corpus_release_id: str,
    *,
    reviewer_id: str,
    confirm_activate: bool,
    allow_test_only: bool,
) -> ApprovedRuleSet:
    if not confirm_activate:
        raise ApprovalTransitionError("activate requires --confirm-activate")
    approved_dir = approved_path(data_dir, "_placeholder").parent
    artifacts: list[ApprovedRuleArtifact] = []
    for path in sorted(approved_dir.glob("*.json")):
        if path.name.endswith(".seal.json"):
            continue
        if not verify_approved_artifact(path):
            raise ApprovalTransitionError(f"integrity failed for {path.name}")
        artifact = load_artifact(path)
        if artifact.corpus_release_id != corpus_release_id:
            continue
        if artifact.approval.status != ApprovalStatus.APPROVED:
            continue
        if artifact.test_only and not allow_test_only:
            continue
        artifacts.append(artifact)
    if not artifacts:
        raise ApprovalTransitionError("no approved artifacts for release")

    effective_dates = [a.effective_from for a in artifacts if a.effective_from is not None]
    bundle = ApprovedRuleSet(
        scheme="gp_visit_card",
        corpus_release_id=corpus_release_id,
        artifacts=artifacts,
        approval=ApprovalRecord(
            status=ApprovalStatus.APPROVED,
            approved_at=datetime.now(UTC),
            approver_id=reviewer_id,
        ),
        effective_from=min(effective_dates) if effective_dates else None,
    )
    write_active_rule_set(data_dir, bundle)
    return bundle
