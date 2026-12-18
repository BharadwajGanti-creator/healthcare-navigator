"""Citation URLs and hashes must come from verified snapshot metadata."""

from __future__ import annotations

from datetime import UTC, date, datetime

from app.contracts.evidence import (
    AuthorityTier,
    CorpusFreshnessStatus,
    EvidenceChunk,
    EvidencePack,
)
from app.corpus.releases import load_snapshots
from app.graph.citations import bind_provenance_citations
from tests.corpus_helpers import approve_and_index_synthetic, ingest_synthetic_release


def test_two_official_sources_distinct_urls(tmp_path):
    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)
    snapshots = load_snapshots(tmp_path, release_id)
    by_source = {s.source_id: s for s in snapshots}
    assert by_source["test_html"].canonical_url != by_source["test_pdf"].canonical_url

    pack = EvidencePack(
        corpus_release_id=release_id,
        retrieved_at=datetime.now(UTC),
        assessment_date=date.today(),
        corpus_status=CorpusFreshnessStatus.FRESH,
        source_content_hashes={s.source_id: s.content_sha256 for s in snapshots},
        chunks=[
            EvidenceChunk(
                chunk_id="h1",
                source_id="test_html",
                corpus_release_id=release_id,
                authority_tier=AuthorityTier.PRIMARY,
                text="HTML policy excerpt.",
                heading_path=["HTML"],
            ),
            EvidenceChunk(
                chunk_id="p1",
                source_id="test_pdf",
                corpus_release_id=release_id,
                authority_tier=AuthorityTier.PRIMARY,
                text="PDF policy excerpt.",
                heading_path=["PDF"],
            ),
        ],
    )
    citations, errors = bind_provenance_citations(tmp_path, pack)
    assert not errors
    assert len(citations) == 2
    urls = {str(c.canonical_url) for c in citations}
    assert str(by_source["test_html"].canonical_url) in urls
    assert str(by_source["test_pdf"].canonical_url) in urls
    html_cit = next(c for c in citations if c.source_id == "test_html")
    assert html_cit.content_sha256 == by_source["test_html"].content_sha256


def test_hash_mismatch_fails_closed(tmp_path):
    release_id = ingest_synthetic_release(tmp_path)
    approve_and_index_synthetic(tmp_path, release_id)
    snapshots = load_snapshots(tmp_path, release_id)
    snap = snapshots[0]
    pack = EvidencePack(
        corpus_release_id=release_id,
        retrieved_at=datetime.now(UTC),
        assessment_date=date.today(),
        corpus_status=CorpusFreshnessStatus.FRESH,
        source_content_hashes={snap.source_id: "deadbeef" * 8},
        chunks=[
            EvidenceChunk(
                chunk_id="x",
                source_id=snap.source_id,
                corpus_release_id=release_id,
                authority_tier=AuthorityTier.PRIMARY,
                text="text",
            )
        ],
    )
    citations, errors = bind_provenance_citations(tmp_path, pack)
    assert not citations
    assert errors