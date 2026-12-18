"""Per-query retrieval diagnostics for evaluation tuning."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.corpus.releases import load_chunks
from app.retrieval.eval_metrics import QueryLabel, evaluate
from app.retrieval.service import retrieve_lexical, tokenize_query


@dataclass
class QueryDiagnostic:
    query: str
    fts_tokens: list[str]
    expected_chunk_ids: list[str]
    retrieved_chunk_ids: list[str]
    recall_hit: bool
    reciprocal_rank: float
    failure_causes: list[str]


def diagnose_query(
    data_dir: Path,
    release_id: str,
    label: QueryLabel,
    *,
    k: int = 5,
) -> QueryDiagnostic:
    chunks_by_id = {c.chunk_id: c for c in load_chunks(data_dir, release_id)}
    pack = retrieve_lexical(data_dir, query=label.query, corpus_release_id=release_id, top_k=k)
    retrieved = [c.chunk_id for c in pack.chunks]
    hits = [cid for cid in retrieved if cid in label.relevant_chunk_ids]
    recall_hit = bool(hits)
    rr = 0.0
    for rank, cid in enumerate(retrieved, start=1):
        if cid in label.relevant_chunk_ids:
            rr = 1.0 / rank
            break

    causes: list[str] = []
    tokens = tokenize_query(label.query)
    if not tokens:
        causes.append("empty_query_tokens")
    if not pack.chunks:
        causes.append("no_fts_matches")
    for cid in label.relevant_chunk_ids:
        chunk = chunks_by_id[cid]
        indexed_preview = " ".join(chunk.heading_path) + " " + chunk.text
        missing = [t for t in tokens if t.lower() not in indexed_preview.lower()]
        if missing and not recall_hit:
            causes.append(f"expected_chunk_{cid[:8]}_missing_tokens:{','.join(missing)}")

    return QueryDiagnostic(
        query=label.query,
        fts_tokens=tokens,
        expected_chunk_ids=label.relevant_chunk_ids,
        retrieved_chunk_ids=retrieved,
        recall_hit=recall_hit,
        reciprocal_rank=rr,
        failure_causes=causes,
    )


def evaluate_with_diagnostics(
    data_dir: Path,
    labels: list[QueryLabel],
    release_id: str,
    *,
    k: int,
    labels_path: Path,
) -> tuple:
    result = evaluate(data_dir, labels_path, release_id=release_id, k=k)
    diagnostics = [diagnose_query(data_dir, release_id, label, k=k) for label in labels]
    return result, diagnostics
