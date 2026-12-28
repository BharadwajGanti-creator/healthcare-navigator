"""Ranking metrics for experimental retrieval comparison."""

from __future__ import annotations

from dataclasses import dataclass
from statistics import mean

from app.retrieval.eval_metrics import QueryLabel


@dataclass(frozen=True)
class RankedEvaluation:
    query: str
    negative: bool
    retrieved_ids: list[str]
    relevant_ids: list[str]
    precision_at_k: float | None
    recall_at_k: float | None
    reciprocal_rank: float | None
    false_return: bool | None


def evaluate_ranking(
    label: QueryLabel,
    ranked_ids: list[str],
    *,
    k: int = 3,
) -> RankedEvaluation:
    """Evaluate one ranked candidate list."""

    if k <= 0:
        raise ValueError("k must be positive")

    # Remove duplicate IDs while preserving ranking order.
    retrieved = list(dict.fromkeys(ranked_ids))[:k]

    relevant = set(label.relevant_chunk_ids)

    # Negative queries must not have relevant chunk labels.
    if label.negative:
        if relevant:
            raise ValueError(
                "Negative queries cannot have relevant chunks"
            )

        return RankedEvaluation(
            query=label.query,
            negative=True,
            retrieved_ids=retrieved,
            relevant_ids=[],
            precision_at_k=None,
            recall_at_k=None,
            reciprocal_rank=None,
            false_return=bool(retrieved),
        )

    # Positive queries must have ground-truth evidence.
    if not relevant:
        raise ValueError(
            "Positive queries must have relevant chunks"
        )

    hits = set(retrieved) & relevant

    precision = len(hits) / k
    recall = len(hits) / len(relevant)

    reciprocal_rank = 0.0

    for rank, chunk_id in enumerate(retrieved, start=1):
        if chunk_id in relevant:
            reciprocal_rank = 1.0 / rank
            break

    return RankedEvaluation(
        query=label.query,
        negative=False,
        retrieved_ids=retrieved,
        relevant_ids=sorted(relevant),
        precision_at_k=precision,
        recall_at_k=recall,
        reciprocal_rank=reciprocal_rank,
        false_return=None,
    )


def summarize(
    results: list[RankedEvaluation],
) -> dict[str, int | float | None]:
    """Aggregate positive and negative evaluation results."""

    positive = [
        result
        for result in results
        if not result.negative
    ]

    negative = [
        result
        for result in results
        if result.negative
    ]

    precision_values = [
        result.precision_at_k
        for result in positive
        if result.precision_at_k is not None
    ]

    recall_values = [
        result.recall_at_k
        for result in positive
        if result.recall_at_k is not None
    ]

    reciprocal_ranks = [
        result.reciprocal_rank
        for result in positive
        if result.reciprocal_rank is not None
    ]

    false_returns = [
        int(result.false_return)
        for result in negative
        if result.false_return is not None
    ]

    return {
        "query_count": len(results),
        "positive_query_count": len(positive),
        "negative_query_count": len(negative),
        "mean_precision_at_k": (
            mean(precision_values)
            if precision_values
            else None
        ),
        "mean_recall_at_k": (
            mean(recall_values)
            if recall_values
            else None
        ),
        "mrr": (
            mean(reciprocal_ranks)
            if reciprocal_ranks
            else None
        ),
        "negative_return_rate": (
            mean(false_returns)
            if false_returns
            else None
        ),
    }