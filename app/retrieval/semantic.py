from pathlib import Path

from app.contracts.evidence import AuthorityTier
from app.contracts.ingestion_artifacts import (
    StoredEvidenceChunkRecord,
)
from app.corpus.approval import require_approved_release
from app.corpus.releases import load_chunks
from app.retrieval.fts_text import fts_index_text


def rank_semantic(
    data_dir: Path,
    release_id: str,
    query: str,
    *,
    model,
    top_k: int = 5,
) -> list[tuple[StoredEvidenceChunkRecord, float]]:

    if not query.strip() or top_k <= 0:
        return []

    require_approved_release(data_dir, release_id)

    chunks = [
        chunk
        for chunk in load_chunks(data_dir, release_id)
        if chunk.authority_tier == AuthorityTier.PRIMARY
    ]

    if not chunks:
        return []

    texts = [
        fts_index_text(
            heading_path=chunk.heading_path,
            body_text=chunk.text,
        )
        for chunk in chunks
    ]

    embeddings = model.encode(
        [query] + texts,
        normalize_embeddings=True,
        convert_to_numpy=True,
    )

    query_vector = embeddings[0]
    document_vectors = embeddings[1:]

    scores = document_vectors @ query_vector

    ranked = sorted(
        zip(chunks, scores),
        key=lambda item: float(item[1]),
        reverse=True,
    )

    return [
        (chunk, float(score))
        for chunk, score in ranked[:top_k]
    ]