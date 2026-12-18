"""Atomic corpus release storage on local filesystem."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from app.contracts.evidence import SourceSnapshot
from app.contracts.ingestion_artifacts import (
    CorpusReleaseManifest,
    HumanReviewPacket,
    StoredEvidenceChunkRecord,
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def corpus_root(data_dir: Path) -> Path:
    return data_dir / "corpus"


def staging_dir(data_dir: Path, release_id: str) -> Path:
    return corpus_root(data_dir) / "_staging" / release_id


def release_dir(data_dir: Path, release_id: str) -> Path:
    return corpus_root(data_dir) / "releases" / release_id


def latest_pointer(data_dir: Path) -> Path:
    return corpus_root(data_dir) / "latest_release.json"


class LatestReleasePointer(BaseModel):
    corpus_release_id: str
    published_at: datetime


def load_previous_hashes(data_dir: Path) -> dict[str, str]:
    pointer_path = latest_pointer(data_dir)
    if not pointer_path.exists():
        return {}
    pointer = LatestReleasePointer.model_validate_json(pointer_path.read_text(encoding="utf-8"))
    manifest_path = release_dir(data_dir, pointer.corpus_release_id) / "manifest.json"
    if not manifest_path.exists():
        return {}
    manifest = CorpusReleaseManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    return manifest.content_hashes


def write_release_atomic(
    *,
    data_dir: Path,
    release_id: str,
    manifest: CorpusReleaseManifest,
    snapshots: list[SourceSnapshot],
    chunks: list[StoredEvidenceChunkRecord],
    review_packet: HumanReviewPacket,
    review_markdown: str,
    raw_blobs: dict[str, bytes],
) -> Path:
    stage = staging_dir(data_dir, release_id)
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True, exist_ok=True)

    blobs_dir = stage / "blobs"
    blobs_dir.mkdir()
    for source_id, blob in raw_blobs.items():
        (blobs_dir / f"{source_id}.bin").write_bytes(blob)

    (stage / "manifest.json").write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    (stage / "snapshots.json").write_text(
        json.dumps([s.model_dump(mode="json") for s in snapshots], indent=2),
        encoding="utf-8",
    )
    with (stage / "chunks.jsonl").open("w", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(chunk.model_dump_json() + "\n")
    (stage / "review_packet.json").write_text(
        review_packet.model_dump_json(indent=2), encoding="utf-8"
    )
    (stage / "review_packet.md").write_text(review_markdown, encoding="utf-8")

    final = release_dir(data_dir, release_id)
    final.parent.mkdir(parents=True, exist_ok=True)
    if final.exists():
        shutil.rmtree(final)
    os.replace(stage, final)

    pointer = LatestReleasePointer(corpus_release_id=release_id, published_at=datetime.now(UTC))
    tmp_pointer = latest_pointer(data_dir).with_suffix(".tmp")
    tmp_pointer.write_text(pointer.model_dump_json(indent=2), encoding="utf-8")
    os.replace(tmp_pointer, latest_pointer(data_dir))
    return final
