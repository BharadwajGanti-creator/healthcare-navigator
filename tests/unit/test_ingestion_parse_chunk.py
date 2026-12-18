from pathlib import Path

from app.contracts.evidence import AuthorityTier
from app.contracts.ingestion_artifacts import ParseIssueSeverity
from app.ingestion.chunking import build_chunks, stable_chunk_id
from app.ingestion.parse import parse_html, parse_pdf

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "ingestion"


def test_parse_html_preserves_headings():
    body = (FIXTURES / "test_html.html").read_bytes()
    parsed = parse_html("test_html", body)
    assert parsed.plain_text
    assert any("GP visit card" in s.text for s in parsed.sections)


def test_parse_corrupt_pdf_records_error():
    parsed = parse_pdf("corrupt", (FIXTURES / "corrupt.pdf").read_bytes())
    assert any(i.severity == ParseIssueSeverity.ERROR for i in parsed.issues)


def test_stable_chunk_ids_are_deterministic():
    a = stable_chunk_id(
        source_id="s",
        content_sha256="hash",
        section_index=1,
        heading_path=["h"],
    )
    b = stable_chunk_id(
        source_id="s",
        content_sha256="hash",
        section_index=1,
        heading_path=["h"],
    )
    assert a == b


def test_build_chunks_includes_offsets():
    body = (FIXTURES / "test_html.html").read_bytes()
    parsed = parse_html("test_html", body)
    chunks = build_chunks(
        parsed=parsed,
        source_id="test_html",
        corpus_release_id="rel",
        content_sha256="abc",
        authority_tier=AuthorityTier.PRIMARY,
        canonical_url="https://example.com/gp.html",
    )
    assert chunks
    assert chunks[0].chunk_id
    assert chunks[0].authority_tier == AuthorityTier.PRIMARY
