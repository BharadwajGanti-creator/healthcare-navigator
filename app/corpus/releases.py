"""Load persisted corpus release artifacts."""

from __future__ import annotations

import json
from pathlib import Path

from app.contracts.evidence import SourceSnapshot
from app.contracts.ingestion_artifacts import (
    CorpusReleaseManifest,
    HumanReviewPacket,
    StoredEvidenceChunkRecord,
)
from app.ingestion.storage import release_dir


def load_manifest(data_dir: Path, release_id: str) -> CorpusReleaseManifest:
    path = release_dir(data_dir, release_id) / "manifest.json"
    return CorpusReleaseManifest.model_validate_json(path.read_text(encoding="utf-8"))


def load_snapshots(data_dir: Path, release_id: str) -> list[SourceSnapshot]:
    path = release_dir(data_dir, release_id) / "snapshots.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return [SourceSnapshot.model_validate(item) for item in data]


def load_chunks(data_dir: Path, release_id: str) -> list[StoredEvidenceChunkRecord]:
    path = release_dir(data_dir, release_id) / "chunks.jsonl"
    chunks: list[StoredEvidenceChunkRecord] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            chunks.append(StoredEvidenceChunkRecord.model_validate_json(line))
    return chunks


def load_review_packet(data_dir: Path, release_id: str) -> HumanReviewPacket:
    path = release_dir(data_dir, release_id) / "review_packet.json"
    return HumanReviewPacket.model_validate_json(path.read_text(encoding="utf-8"))


def load_blob(data_dir: Path, release_id: str, source_id: str) -> bytes:
    path = release_dir(data_dir, release_id) / "blobs" / f"{source_id}.bin"
    return path.read_bytes()
