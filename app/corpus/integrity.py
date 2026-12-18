"""Release integrity sealing and verification."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from app.contracts.corpus_approval import ReleaseIntegritySeal
from app.ingestion.storage import release_dir, sha256_bytes

INTEGRITY_FILENAME = "integrity_seal.json"
AUDIT_FILENAME = "approval_audit.json"


def _hash_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def seal_release(
    data_dir: Path, release_id: str, content_hashes: dict[str, str]
) -> ReleaseIntegritySeal:
    root = release_dir(data_dir, release_id)
    tracked = [
        "manifest.json",
        "snapshots.json",
        "chunks.jsonl",
        "review_packet.json",
        AUDIT_FILENAME,
    ]
    file_hashes: dict[str, str] = {}
    for name in tracked:
        file_hashes[name] = _hash_file(root / name)
    blobs = root / "blobs"
    if blobs.exists():
        for blob in sorted(blobs.glob("*.bin")):
            file_hashes[f"blobs/{blob.name}"] = _hash_file(blob)

    seal = ReleaseIntegritySeal(
        corpus_release_id=release_id,
        sealed_at=datetime.now(UTC),
        file_hashes=file_hashes,
        content_hashes=dict(content_hashes),
    )
    (root / INTEGRITY_FILENAME).write_text(seal.model_dump_json(indent=2), encoding="utf-8")
    return seal


def verify_release_integrity(data_dir: Path, release_id: str) -> tuple[bool, list[str]]:
    root = release_dir(data_dir, release_id)
    seal_path = root / INTEGRITY_FILENAME
    if not seal_path.exists():
        return False, ["integrity seal missing"]
    seal = ReleaseIntegritySeal.model_validate_json(seal_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    for rel, expected in seal.file_hashes.items():
        path = root / rel
        if not path.exists():
            errors.append(f"missing file: {rel}")
            continue
        actual = _hash_file(path)
        if actual != expected:
            errors.append(f"hash mismatch: {rel}")
    for source_id, expected in seal.content_hashes.items():
        blob = root / "blobs" / f"{source_id}.bin"
        if blob.exists():
            actual = _hash_file(blob)
            if actual != expected:
                errors.append(f"content hash mismatch: {source_id}")
    return len(errors) == 0, errors
