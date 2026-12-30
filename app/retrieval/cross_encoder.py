"""Experimental cross-encoder retrieval reranking."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from app.retrieval.fts_text import fts_index_text
from app.retrieval.relevance import (
    ScoredCandidate,
    gate_candidates,
)


@dataclass(frozen=True)
class CrossRankedCandidate:
    original: ScoredCandidate
    cross_score: float

    @property
    def chunk_id(self) -> str:
        return self.original.chunk_id


def rerank_candidates(
    query: str,
    candidates: list[ScoredCandidate],
    *,
    score_pairs: Callable[
        [list[tuple[str, str]]],
        Sequence[float],
    ],
) -> list[CrossRankedCandidate]:

    if not query.strip():
        raise ValueError("Query must not be empty")

    if not candidates:
        return []

    # Remove unusable candidates without applying
    # a restrictive cosine similarity threshold.

    filtered = gate_candidates(
        candidates,
        threshold=-1.0,
        top_k=len(candidates),
    )

    if filtered.abstained:
        return []

    pairs = [
        (
            query,
            fts_index_text(
                heading_path=list(candidate.heading_path),
                body_text=candidate.text,
            ),
        )
        for candidate in filtered.accepted
    ]

    scores = list(score_pairs(pairs))

    if len(scores) != len(filtered.accepted):
        raise ValueError(
            "Cross-encoder score count mismatch"
        )

    ranked = []

    for candidate, raw_score in zip(
        filtered.accepted,
        scores,
        strict=True,
    ):
        score = float(raw_score)

        if not math.isfinite(score):
            raise ValueError(
                "Invalid cross-encoder score"
            )

        ranked.append(
            CrossRankedCandidate(
                original=candidate,
                cross_score=score,
            )
        )

    return sorted(
        ranked,
        key=lambda item: item.cross_score,
        reverse=True,
    )


def select_reranked(
    ranked: list[CrossRankedCandidate],
    *,
    threshold: float | None = None,
    top_k: int = 3,
) -> list[CrossRankedCandidate]:

    if top_k <= 0:
        raise ValueError("top_k must be positive")

    if (
        threshold is not None
        and not math.isfinite(threshold)
    ):
        raise ValueError("Threshold must be finite")

    if any(
        not math.isfinite(item.cross_score)
        for item in ranked
    ):
        raise ValueError(
            "Invalid cross-encoder score"
        )

    accepted = [
        item
        for item in ranked
        if threshold is None
        or item.cross_score >= threshold
    ]

    return accepted[:top_k]