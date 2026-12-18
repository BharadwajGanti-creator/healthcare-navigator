"""Evidence chunk construction with stable identifiers."""

from __future__ import annotations

import hashlib

from pydantic import HttpUrl

from app.contracts.evidence import AuthorityTier
from app.contracts.ingestion_artifacts import StoredEvidenceChunkRecord
from app.ingestion.parse import ParsedDocument, ParsedSection


def stable_chunk_id(
    *,
    source_id: str,
    content_sha256: str,
    section_index: int,
    heading_path: list[str],
) -> str:
    material = "|".join([source_id, content_sha256, str(section_index), " > ".join(heading_path)])
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:32]


def build_chunks(
    *,
    parsed: ParsedDocument,
    source_id: str,
    corpus_release_id: str,
    content_sha256: str,
    authority_tier: AuthorityTier,
    canonical_url: HttpUrl,
    max_chunk_chars: int = 2000,
) -> list[StoredEvidenceChunkRecord]:
    chunks: list[StoredEvidenceChunkRecord] = []
    for index, section in enumerate(_expanded_sections(parsed.sections, max_chunk_chars)):
        chunk_id = stable_chunk_id(
            source_id=source_id,
            content_sha256=content_sha256,
            section_index=index,
            heading_path=section.heading_path,
        )
        chunks.append(
            StoredEvidenceChunkRecord(
                chunk_id=chunk_id,
                source_id=source_id,
                corpus_release_id=corpus_release_id,
                authority_tier=authority_tier,
                text=section.text,
                heading_path=section.heading_path,
                byte_offset_start=section.byte_offset_start,
                byte_offset_end=section.byte_offset_end,
                page_number=section.page_number,
                source_canonical_url=canonical_url,
            )
        )
    return chunks


def _expanded_sections(sections: list[ParsedSection], max_chars: int) -> list[ParsedSection]:
    if not sections:
        return []
    expanded: list[ParsedSection] = []
    for section in sections:
        text = section.text
        if len(text) <= max_chars:
            expanded.append(section)
            continue
        start = 0
        part = 0
        while start < len(text):
            piece = text[start : start + max_chars]
            expanded.append(
                ParsedSection(
                    heading_path=[*section.heading_path, f"part_{part}"],
                    text=piece,
                    byte_offset_start=(section.byte_offset_start or 0) + start,
                    byte_offset_end=(section.byte_offset_start or 0) + start + len(piece),
                    page_number=section.page_number,
                )
            )
            start += max_chars
            part += 1
    return expanded
