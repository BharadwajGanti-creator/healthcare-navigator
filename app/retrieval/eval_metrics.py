"""Retrieval evaluation metrics (Recall@k, MRR) on labelled queries."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from app.retrieval.service import retrieve_lexical


@dataclass
class QueryLabel:
    query: str
    relevant_chunk_ids: list[str]
    negative: bool = False


@dataclass
class EvalResult:
    recall_at_k: float
    mrr: float
    query_count: int
    k: int
    per_query: list[dict]


def load_labels(path: Path) -> list[QueryLabel]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [QueryLabel(**item) for item in data["queries"]]


def evaluate(
    data_dir: Path,
    labels_path: Path,
    *,
    release_id: str,
    k: int = 5,
) -> EvalResult:
    labels = load_labels(labels_path)
    recalls: list[float] = []
    reciprocal_ranks: list[float] = []
    per_query: list[dict] = []

    for label in labels:
        pack = retrieve_lexical(
            data_dir,
            query=label.query,
            corpus_release_id=release_id,
            top_k=k,
        )
        retrieved_ids = [c.chunk_id for c in pack.chunks]
        relevant = set(label.relevant_chunk_ids)
        hits = [cid for cid in retrieved_ids if cid in relevant]
        if label.negative:
            recall = 1.0 if not hits else 0.0
            rr = 1.0 if not hits else 0.0
        else:
            recall = 1.0 if hits else 0.0
            rr = 0.0
            for rank, cid in enumerate(retrieved_ids, start=1):
                if cid in relevant:
                    rr = 1.0 / rank
                    break
        recalls.append(recall)
        reciprocal_ranks.append(rr)
        per_query.append(
            {
                "query": label.query,
                "recall": recall,
                "rr": rr,
                "retrieved": retrieved_ids,
                "relevant": label.relevant_chunk_ids,
                "negative": label.negative,
            }
        )

    n = len(labels) or 1
    return EvalResult(
        recall_at_k=sum(recalls) / n,
        mrr=sum(reciprocal_ranks) / n,
        query_count=len(labels),
        k=k,
        per_query=per_query,
    )
