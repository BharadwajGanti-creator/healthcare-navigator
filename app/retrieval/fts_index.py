"""Build and validate SQLite FTS5 indexes."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from app.contracts.corpus_approval import ReleaseIntegritySeal
from app.contracts.evidence import AuthorityTier
from app.contracts.ingestion_artifacts import StoredEvidenceChunkRecord
from app.corpus.approval import require_approved_release
from app.corpus.integrity import INTEGRITY_FILENAME, verify_release_integrity
from app.corpus.releases import load_chunks, load_manifest, load_snapshots
from app.ingestion.storage import corpus_root, release_dir
from app.retrieval.fts_text import fts_index_text

INDEX_VERSION = 2


def index_root(data_dir: Path) -> Path:
    return corpus_root(data_dir) / "indexes"


def index_path(data_dir: Path, release_id: str) -> Path:
    return index_root(data_dir) / f"{release_id}.sqlite3"


def active_index_pointer_path(data_dir: Path) -> Path:
    return index_root(data_dir) / "active_index.json"


def _index_manifest_path(db_path: Path) -> Path:
    return db_path.with_suffix(".manifest.json")


def _connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _create_schema(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS index_meta (
          key TEXT PRIMARY KEY,
          value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS chunk_meta (
          chunk_id TEXT PRIMARY KEY,
          corpus_release_id TEXT NOT NULL,
          source_id TEXT NOT NULL,
          authority_tier TEXT NOT NULL,
          source_canonical_url TEXT NOT NULL,
          content_sha256 TEXT NOT NULL,
          page_number INTEGER,
          heading_path TEXT NOT NULL,
          byte_offset_start INTEGER,
          byte_offset_end INTEGER,
          text TEXT NOT NULL
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS chunk_fts USING fts5(
          chunk_id UNINDEXED,
          text,
          tokenize='porter unicode61'
        );
        """
    )


def _index_fingerprint(chunks: list[StoredEvidenceChunkRecord]) -> str:
    material = "|".join(c.chunk_id for c in chunks)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def build_index(
    data_dir: Path,
    release_id: str,
    *,
    force: bool = False,
) -> Path:
    require_approved_release(data_dir, release_id)
    ok, errors = verify_release_integrity(data_dir, release_id)
    if not ok:
        raise ValueError(f"release integrity failed: {errors}")

    chunks = load_chunks(data_dir, release_id)
    primary = [c for c in chunks if c.authority_tier == AuthorityTier.PRIMARY]
    snapshots = {s.source_id: s for s in load_snapshots(data_dir, release_id)}
    manifest = load_manifest(data_dir, release_id)

    dest = index_path(data_dir, release_id)
    manifest_side = _index_manifest_path(dest)
    fingerprint = _index_fingerprint(primary)

    if dest.exists() and manifest_side.exists() and not force:
        existing = json.loads(manifest_side.read_text(encoding="utf-8"))
        if existing.get("fingerprint") == fingerprint:
            return dest

    index_root(data_dir).mkdir(parents=True, exist_ok=True)
    staging = dest.with_suffix(".staging.sqlite3")
    if staging.exists():
        staging.unlink()

    conn = _connect(staging)
    try:
        _create_schema(conn)
        for chunk in primary:
            snap = snapshots.get(chunk.source_id)
            sha = snap.content_sha256 if snap else ""
            conn.execute(
                """
                INSERT INTO chunk_meta VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    chunk.chunk_id,
                    chunk.corpus_release_id,
                    chunk.source_id,
                    chunk.authority_tier.value,
                    str(chunk.source_canonical_url),
                    sha,
                    chunk.page_number,
                    json.dumps(chunk.heading_path),
                    chunk.byte_offset_start,
                    chunk.byte_offset_end,
                    chunk.text,
                ),
            )
            indexed = fts_index_text(heading_path=chunk.heading_path, body_text=chunk.text)
            conn.execute(
                "INSERT INTO chunk_fts(chunk_id, text) VALUES (?, ?)",
                (chunk.chunk_id, indexed),
            )
        conn.execute(
            "INSERT INTO index_meta(key,value) VALUES ('corpus_release_id', ?)",
            (release_id,),
        )
        conn.execute(
            "INSERT INTO index_meta(key,value) VALUES ('index_version', ?)",
            (str(INDEX_VERSION),),
        )
        conn.commit()
    finally:
        conn.close()

    if dest.exists():
        dest.unlink()
    os.replace(staging, dest)

    seal_path = release_dir(data_dir, release_id) / INTEGRITY_FILENAME
    seal = ReleaseIntegritySeal.model_validate_json(seal_path.read_text(encoding="utf-8"))
    side = {
        "corpus_release_id": release_id,
        "built_at": datetime.now(UTC).isoformat(),
        "fingerprint": fingerprint,
        "chunk_count": len(primary),
        "content_hashes": manifest.content_hashes,
        "integrity_sealed_at": seal.sealed_at.isoformat(),
    }
    manifest_side.write_text(json.dumps(side, indent=2), encoding="utf-8")
    return dest


def verify_index_integrity(data_dir: Path, release_id: str) -> tuple[bool, list[str]]:
    dest = index_path(data_dir, release_id)
    side = _index_manifest_path(dest)
    if not dest.exists() or not side.exists():
        return False, ["index or manifest missing"]
    meta = json.loads(side.read_text(encoding="utf-8"))
    ok, errors = verify_release_integrity(data_dir, release_id)
    if not ok:
        return False, errors
    manifest = load_manifest(data_dir, release_id)
    if meta.get("content_hashes") != manifest.content_hashes:
        return False, ["index manifest content_hashes stale vs release"]
    return True, []


def activate_index(data_dir: Path, release_id: str) -> None:
    ok, errors = verify_index_integrity(data_dir, release_id)
    if not ok:
        raise ValueError(f"cannot activate index: {errors}")
    payload = {
        "corpus_release_id": release_id,
        "activated_at": datetime.now(UTC).isoformat(),
        "index_path": str(index_path(data_dir, release_id)),
    }
    path = active_index_pointer_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(tmp, path)
