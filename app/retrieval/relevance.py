"""Experimental relevance filtering for semantic retrieval."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class ScoredCandidate:
    chunk_id: str
    text: str
    heading_path: tuple[str, ...]
    score: float


@dataclass(frozen=True)
class RejectedCandidate:
    chunk_id: str
    score: float
    reason: str


@dataclass(frozen=True)
class RelevanceResult:
    accepted: tuple[ScoredCandidate, ...]
    rejected: tuple[RejectedCandidate, ...]
    threshold: float

    @property
    def abstained(self) -> bool:
        return not self.accepted

    @property
    def accepted_ids(self) -> list[str]:
        return [
            candidate.chunk_id
            for candidate in self.accepted
        ]


def normalize_text(text: str) -> str:
    return " ".join(
        text.casefold().split()
    )


def is_heading_only(
    candidate: ScoredCandidate,
) -> bool:

    body = normalize_text(candidate.text)

    headings = {
        normalize_text(heading)
        for heading in candidate.heading_path
    }

    return not body or body in headings


def gate_candidates(
    candidates: list[ScoredCandidate],
    *,
    threshold: float,
    top_k: int = 3,
) -> RelevanceResult:

    if not math.isfinite(threshold):
        raise ValueError("Threshold must be finite")

    if not -1.0 <= threshold <= 1.0:
        raise ValueError(
            "Threshold must be between -1 and 1"
        )

    if top_k <= 0:
        raise ValueError("top_k must be positive")

    accepted: list[ScoredCandidate] = []
    rejected: list[RejectedCandidate] = []

    seen_ids: set[str] = set()

    for candidate in candidates:

        reason = None

        if (
            not math.isfinite(candidate.score)
            or not -1.0 <= candidate.score <= 1.0
        ):
            reason = "invalid_similarity_score"

        elif candidate.chunk_id in seen_ids:
            reason = "duplicate_candidate"

        elif is_heading_only(candidate):
            reason = "heading_only"

        elif candidate.score < threshold:
            reason = "below_similarity_threshold"

        elif len(accepted) >= top_k:
            reason = "top_k_limit"

        if reason is not None:

            rejected.append(
                RejectedCandidate(
                    chunk_id=candidate.chunk_id,
                    score=candidate.score,
                    reason=reason,
                )
            )

            continue

        accepted.append(candidate)
        seen_ids.add(candidate.chunk_id)

    return RelevanceResult(
        accepted=tuple(accepted),
        rejected=tuple(rejected),
        threshold=threshold,
    )