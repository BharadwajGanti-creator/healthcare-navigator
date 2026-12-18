"""Retrieval service returning EvidencePack."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path

from app.contracts.corpus_approval import RetrievalReasonCode
from app.contracts.evidence import (
    AuthorityTier,
    CorpusFreshnessStatus,
    EvidenceChunk,
    EvidencePack,
)
from app.corpus.activation import load_active_pointer
from app.corpus.approval import require_approved_release
from app.corpus.releases import load_snapshots
from app.domain.gates import DEFAULT_MAX_CORPUS_AGE_DAYS as GATE_MAX_AGE
from app.retrieval.fts_index import index_path, verify_index_integrity
from app.retrieval.fts_text import build_fts_match_query

_FTS_TOKEN = re.compile(r"[\w€]+", re.UNICODE)


def tokenize_query(query: str) -> list[str]:
    return _FTS_TOKEN.findall(query.strip())


def _sanitize_fts_query(query: str) -> str:
    tokens = tokenize_query(query)
    return build_fts_match_query(tokens)


def _empty_pack(
    release_id: str,
    assessment_date: date,
    codes: list[RetrievalReasonCode],
    *,
    status: CorpusFreshnessStatus = CorpusFreshnessStatus.DEGRADED,
) -> EvidencePack:
    return EvidencePack(
        corpus_release_id=release_id,
        retrieved_at=datetime.now(UTC),
        assessment_date=assessment_date,
        chunks=[],
        corpus_status=status,
        retrieval_reason_codes=[c.value for c in codes],
    )


def retrieve_lexical(
    data_dir: Path,
    *,
    query: str,
    corpus_release_id: str | None = None,
    top_k: int = 5,
    assessment_date: date | None = None,
) -> EvidencePack:
    assessment = assessment_date or date.today()
    release_id = corpus_release_id
    if release_id is None:
        active = load_active_pointer(data_dir)
        if active is None:
            return _empty_pack(
                "none",
                assessment,
                [RetrievalReasonCode.NO_ACTIVE_APPROVED_RELEASE],
            )
        release_id = active.corpus_release_id

    try:
        require_approved_release(data_dir, release_id)
    except Exception:
        return _empty_pack(release_id, assessment, [RetrievalReasonCode.RELEASE_NOT_APPROVED])

    ok, _ = verify_index_integrity(data_dir, release_id)
    if not ok:
        return _empty_pack(release_id, assessment, [RetrievalReasonCode.INDEX_INTEGRITY_FAILED])

    db = index_path(data_dir, release_id)
    if not db.exists():
        return _empty_pack(release_id, assessment, [RetrievalReasonCode.INDEX_MISSING])

    sanitized = _sanitize_fts_query(query.strip())
    if not sanitized:
        return _empty_pack(release_id, assessment, [RetrievalReasonCode.EMPTY_QUERY])

    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT m.chunk_id, m.source_id, m.authority_tier, m.text, m.heading_path,
                   m.byte_offset_start, m.byte_offset_end, m.page_number, bm25(chunk_fts) AS rank
            FROM chunk_fts f
            JOIN chunk_meta m ON m.chunk_id = f.chunk_id
            WHERE chunk_fts MATCH ? AND m.corpus_release_id = ? AND m.authority_tier = ?
            ORDER BY rank
            LIMIT ?
            """,
            (sanitized, release_id, AuthorityTier.PRIMARY.value, top_k),
        ).fetchall()
    finally:
        conn.close()

    codes: list[RetrievalReasonCode] = [RetrievalReasonCode.OK]
    if not rows:
        return _empty_pack(release_id, assessment, [RetrievalReasonCode.NO_MATCHES])

    snapshots = load_snapshots(data_dir, release_id)
    unknown_effective = any(
        s.effective_from is None for s in snapshots if s.authority_tier == AuthorityTier.PRIMARY
    )
    oldest_effective = None
    for snap in snapshots:
        if snap.authority_tier != AuthorityTier.PRIMARY:
            continue
        if snap.effective_from is None:
            continue
        oldest_effective = (
            snap.effective_from
            if oldest_effective is None
            else min(oldest_effective, snap.effective_from)
        )

    if unknown_effective:
        codes.append(RetrievalReasonCode.UNKNOWN_EFFECTIVE_DATES)

    chunks: list[EvidenceChunk] = []
    source_hashes = {s.source_id: s.content_sha256 for s in snapshots}
    for row in rows:
        if row["authority_tier"] != AuthorityTier.PRIMARY.value:
            continue
        chunks.append(
            EvidenceChunk(
                chunk_id=row["chunk_id"],
                source_id=row["source_id"],
                corpus_release_id=release_id,
                authority_tier=AuthorityTier.PRIMARY,
                text=row["text"],
                heading_path=json.loads(row["heading_path"]),
                byte_offset_start=row["byte_offset_start"],
                byte_offset_end=row["byte_offset_end"],
                page_number=row["page_number"],
            )
        )

    newest_fetch = max(s.fetched_at for s in snapshots)
    age_days = (assessment - newest_fetch.date()).days
    if age_days > GATE_MAX_AGE:
        corpus_status = CorpusFreshnessStatus.STALE
    else:
        corpus_status = CorpusFreshnessStatus.FRESH

    return EvidencePack(
        corpus_release_id=release_id,
        retrieved_at=datetime.now(UTC),
        assessment_date=assessment,
        chunks=chunks,
        corpus_status=corpus_status,
        oldest_primary_effective_from=oldest_effective,
        has_unknown_effective_dates=unknown_effective,
        retrieval_reason_codes=[c.value for c in codes],
        source_content_hashes=source_hashes,
    )
