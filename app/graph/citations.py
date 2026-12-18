"""Citation binding from integrity-verified corpus snapshot metadata."""

from __future__ import annotations

from pathlib import Path

from app.contracts.common import ErrorCode, WorkflowError
from app.contracts.evidence import EvidencePack
from app.contracts.reasoning import Citation
from app.corpus.integrity import verify_release_integrity
from app.corpus.releases import load_snapshots


def bind_provenance_citations(
    data_dir: Path,
    evidence: EvidencePack | None,
    *,
    max_citations: int = 3,
) -> tuple[list[Citation], list[WorkflowError]]:
    if evidence is None or not evidence.chunks:
        return [], []

    release_id = evidence.corpus_release_id
    ok, integrity_errors = verify_release_integrity(data_dir, release_id)
    if not ok:
        return [], [
            WorkflowError(
                code=ErrorCode.RETRIEVAL_ERROR,
                message="citation provenance blocked: corpus integrity failed",
                detail={"errors": integrity_errors},
                node="bind_citations",
            )
        ]

    snapshots = {s.source_id: s for s in load_snapshots(data_dir, release_id)}
    pack_hashes = evidence.source_content_hashes
    citations: list[Citation] = []
    errors: list[WorkflowError] = []

    for idx, chunk in enumerate(evidence.chunks[:max_citations]):
        snap = snapshots.get(chunk.source_id)
        if snap is None:
            errors.append(
                WorkflowError(
                    code=ErrorCode.RETRIEVAL_ERROR,
                    message=f"missing snapshot for source_id {chunk.source_id}",
                    node="bind_citations",
                )
            )
            continue
        expected_hash = pack_hashes.get(chunk.source_id)
        if not expected_hash or expected_hash != snap.content_sha256:
            errors.append(
                WorkflowError(
                    code=ErrorCode.RETRIEVAL_ERROR,
                    message=f"content hash mismatch for source {chunk.source_id}",
                    node="bind_citations",
                )
            )
            continue
        label_parts = list(chunk.heading_path) or [chunk.source_id]
        if chunk.byte_offset_start is not None:
            label_parts.append(f"bytes:{chunk.byte_offset_start}-{chunk.byte_offset_end}")
        citations.append(
            Citation(
                citation_id=f"bind-{idx}",
                chunk_id=chunk.chunk_id,
                canonical_url=snap.canonical_url,
                label=" > ".join(label_parts),
                quoted_span=chunk.text[:200] if chunk.text else None,
                source_id=chunk.source_id,
                content_sha256=snap.content_sha256,
            )
        )

    if errors:
        return [], errors
    if not citations:
        return [], [
            WorkflowError(
                code=ErrorCode.RETRIEVAL_ERROR,
                message="no provenance-bound citations",
                node="bind_citations",
            )
        ]
    return citations, []