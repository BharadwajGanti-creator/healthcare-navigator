"""Filesystem storage for rule artifacts."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from app.contracts.rule_artifacts import ApprovedRuleArtifact, ApprovedRuleSet
from app.ingestion.storage import corpus_root

RULES_ROOT = "rules"
PENDING_DIR = "pending"
APPROVED_DIR = "approved"
REJECTED_DIR = "rejected"
INTEGRITY_FILE = "integrity_seal.json"
ACTIVE_RULES_FILE = "active_rule_set.json"


def rules_root(data_dir: Path) -> Path:
    return corpus_root(data_dir) / RULES_ROOT


def pending_path(data_dir: Path, artifact_id: str) -> Path:
    return rules_root(data_dir) / PENDING_DIR / f"{artifact_id}.json"


def approved_path(data_dir: Path, artifact_id: str) -> Path:
    return rules_root(data_dir) / APPROVED_DIR / f"{artifact_id}.json"


def seal_artifact(path: Path) -> str:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    seal = {"sealed_at": datetime.now(UTC).isoformat(), "sha256": digest}
    path.with_suffix(".seal.json").write_text(json.dumps(seal, indent=2), encoding="utf-8")
    return digest


def verify_approved_artifact(path: Path) -> bool:
    seal_path = path.with_suffix(".seal.json")
    if not seal_path.exists():
        return False
    seal = json.loads(seal_path.read_text(encoding="utf-8"))
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    return actual == seal.get("sha256")


def load_artifact(path: Path) -> ApprovedRuleArtifact:
    return ApprovedRuleArtifact.model_validate_json(path.read_text(encoding="utf-8"))


def save_json_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def write_active_rule_set(data_dir: Path, bundle: ApprovedRuleSet) -> None:
    path = rules_root(data_dir) / ACTIVE_RULES_FILE
    save_json_atomic(path, bundle.model_dump_json(indent=2))
