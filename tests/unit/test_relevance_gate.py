"""Unit tests for experimental relevance gating."""

from __future__ import annotations

import pytest
from app.retrieval.relevance import (
    ScoredCandidate,
    gate_candidates,
)


def candidate(
    chunk_id: str,
    text: str,
    score: float,
    headings: tuple[str, ...] = ("GP visit card",),
) -> ScoredCandidate:

    return ScoredCandidate(
        chunk_id=chunk_id,
        text=text,
        heading_path=headings,
        score=score,
    )


def test_relevant_candidate_accepted():

    result = gate_candidates(
        [
            candidate(
                "c1",
                "Childcare costs may be considered.",
                0.65,
            )
        ],
        threshold=0.30,
    )

    assert result.accepted_ids == ["c1"]
    assert result.abstained is False


def test_low_score_rejected():

    result = gate_candidates(
        [
            candidate(
                "c1",
                "Net weekly income.",
                0.15,
            )
        ],
        threshold=0.30,
    )

    assert result.accepted_ids == []
    assert result.abstained is True

    assert (
        result.rejected[0].reason
        == "below_similarity_threshold"
    )


def test_threshold_boundary():

    result = gate_candidates(
        [
            candidate("c1", "Income evidence.", 0.30),
            candidate("c2", "Other evidence.", 0.29),
        ],
        threshold=0.30,
    )

    assert result.accepted_ids == ["c1"]


def test_heading_removed_before_top_k():

    result = gate_candidates(
        [
            candidate(
                "heading",
                "Means test",
                0.98,
                ("GP visit card", "Means test"),
            ),
            candidate(
                "income",
                "Net weekly income is assessed.",
                0.78,
            ),
            candidate(
                "childcare",
                "Childcare costs may be considered.",
                0.61,
            ),
        ],
        threshold=0.30,
        top_k=2,
    )

    assert result.accepted_ids == [
        "income",
        "childcare",
    ]

    assert result.rejected[0].reason == "heading_only"


def test_empty_candidate_list_abstains():

    result = gate_candidates(
        [],
        threshold=0.30,
    )

    assert result.abstained is True
    assert result.accepted_ids == []


def test_empty_text_rejected():

    result = gate_candidates(
        [candidate("c1", "   ", 0.95)],
        threshold=0.30,
    )

    assert result.abstained is True
    assert result.rejected[0].reason == "heading_only"


def test_duplicate_candidate_rejected():

    result = gate_candidates(
        [
            candidate("c1", "Income evidence.", 0.80),
            candidate("c1", "Income evidence.", 0.80),
        ],
        threshold=0.30,
    )

    assert result.accepted_ids == ["c1"]

    assert (
        result.rejected[0].reason
        == "duplicate_candidate"
    )


def test_top_k_limit():

    result = gate_candidates(
        [
            candidate("c1", "First evidence.", 0.90),
            candidate("c2", "Second evidence.", 0.80),
            candidate("c3", "Third evidence.", 0.70),
        ],
        threshold=0.30,
        top_k=2,
    )

    assert result.accepted_ids == ["c1", "c2"]

    assert (
        result.rejected[0].reason
        == "top_k_limit"
    )


@pytest.mark.parametrize(
    "score",
    [float("nan"), float("inf"), 1.5, -1.5],
)
def test_invalid_candidate_score(score):

    result = gate_candidates(
        [candidate("c1", "Income evidence.", score)],
        threshold=0.30,
    )

    assert result.abstained is True

    assert (
        result.rejected[0].reason
        == "invalid_similarity_score"
    )


@pytest.mark.parametrize(
    "threshold",
    [float("nan"), float("inf"), 1.5, -1.5],
)
def test_invalid_threshold(threshold):

    with pytest.raises(ValueError):
        gate_candidates(
            [],
            threshold=threshold,
        )


def test_invalid_top_k():

    with pytest.raises(ValueError):
        gate_candidates(
            [],
            threshold=0.30,
            top_k=0,
        )