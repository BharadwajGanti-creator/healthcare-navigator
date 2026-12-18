"""Active corpus pointer and rollback."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from app.contracts.corpus_approval import (
    ActivationHistoryEntry,
    ActiveCorpusPointer,
    ApprovalTransitionError,
)
from app.contracts.evidence import ApprovalStatus
from app.corpus.approval import require_approved_release
from app.ingestion.storage import corpus_root


def active_pointer_path(data_dir: Path) -> Path:
    return corpus_root(data_dir) / "active_corpus.json"


def history_path(data_dir: Path) -> Path:
    return corpus_root(data_dir) / "activation_history.jsonl"


def load_active_pointer(data_dir: Path) -> ActiveCorpusPointer | None:
    path = active_pointer_path(data_dir)
    if not path.exists():
        return None
    return ActiveCorpusPointer.model_validate_json(path.read_text(encoding="utf-8"))


def _append_history(data_dir: Path, entry: ActivationHistoryEntry) -> None:
    path = history_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(entry.model_dump_json() + "\n")


def activate_release(
    data_dir: Path,
    release_id: str,
    *,
    performed_by: str,
    confirm_activate: bool,
    fixture_label: str | None = None,
) -> ActiveCorpusPointer:
    if not confirm_activate:
        raise ApprovalTransitionError("activate requires --confirm-activate flag")
    require_approved_release(data_dir, release_id)
    previous = load_active_pointer(data_dir)
    pointer = ActiveCorpusPointer(
        corpus_release_id=release_id,
        activated_at=datetime.now(UTC),
        activated_by=performed_by,
        previous_release_id=previous.corpus_release_id if previous else None,
        fixture_label=fixture_label,
    )
    tmp = active_pointer_path(data_dir).with_suffix(".tmp")
    tmp.write_text(pointer.model_dump_json(indent=2), encoding="utf-8")
    tmp.replace(active_pointer_path(data_dir))
    _append_history(
        data_dir,
        ActivationHistoryEntry(
            action="activate",
            corpus_release_id=release_id,
            performed_at=pointer.activated_at,
            performed_by=performed_by,
            previous_release_id=pointer.previous_release_id,
        ),
    )
    return pointer


def rollback_active(
    data_dir: Path,
    *,
    to_release_id: str | None,
    performed_by: str,
    confirm_rollback: bool,
) -> ActiveCorpusPointer:
    if not confirm_rollback:
        raise ApprovalTransitionError("rollback requires --confirm-rollback flag")
    current = load_active_pointer(data_dir)
    if current is None:
        raise ApprovalTransitionError("no active corpus to roll back")

    target = to_release_id or current.previous_release_id
    if not target:
        raise ApprovalTransitionError("no previous release id available for rollback")

    audit = require_approved_release(data_dir, target)
    if audit.release_approval.status != ApprovalStatus.APPROVED:
        raise ApprovalTransitionError("rollback target is not approved")

    pointer = ActiveCorpusPointer(
        corpus_release_id=target,
        activated_at=datetime.now(UTC),
        activated_by=performed_by,
        previous_release_id=current.corpus_release_id,
        fixture_label=current.fixture_label,
    )
    tmp = active_pointer_path(data_dir).with_suffix(".tmp")
    tmp.write_text(pointer.model_dump_json(indent=2), encoding="utf-8")
    tmp.replace(active_pointer_path(data_dir))
    _append_history(
        data_dir,
        ActivationHistoryEntry(
            action="rollback",
            corpus_release_id=target,
            performed_at=pointer.activated_at,
            performed_by=performed_by,
            previous_release_id=current.corpus_release_id,
        ),
    )
    return pointer
