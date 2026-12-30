"""Unit tests for experimental cross-encoder ranking."""

from __future__ import annotations

import pytest
from app.retrieval.cross_encoder import (
    CrossRankedCandidate,
    rerank_candidates,
    select_reranked,
)
from app.retrieval.cross_encoder_calibration import (
    CrossLabelledRanking,
    sweep_cross_thresholds,
)
from app.retrieval.eval_metrics import QueryLabel
from app.retrieval.relevance import ScoredCandidate
from app.retrieval.relevance_calibration import (
    select_threshold,
)


def candidate(
    chunk_id,
    text,
    score=0.50,
    headings=("GP visit card",),
):
    return ScoredCandidate(
        chunk_id,
        text,
        headings,
        score,
    )


def test_cross_encoder_changes_ranking():

    candidates = [
        candidate("a", "Income evidence.", 0.80),
        candidate("b", "Childcare evidence.", 0.30),
    ]

    ranked = rerank_candidates(
        "childcare fees",
        candidates,
        score_pairs=lambda pairs: [-2.0, 7.0],
    )

    assert [
        item.chunk_id for item in ranked
    ] == ["b", "a"]

    assert ranked[0].original.score == 0.30


def test_heading_removed_before_scoring():

    candidates = [
        candidate(
            "heading",
            "Means test",
            0.98,
            ("GP visit card", "Means test"),
        ),
        candidate(
            "income",
            "Net weekly income is assessed.",
        ),
    ]

    def fake_scorer(pairs):
        assert len(pairs) == 1
        assert "Net weekly income" in pairs[0][1]
        return [6.0]

    ranked = rerank_candidates(
        "weekly income",
        candidates,
        score_pairs=fake_scorer,
    )

    assert ranked[0].chunk_id == "income"


def test_empty_candidates_do_not_call_model():

    def scorer(pairs):
        pytest.fail("Scorer should not be called")

    assert rerank_candidates(
        "childcare",
        [],
        score_pairs=scorer,
    ) == []


def test_score_count_mismatch():

    with pytest.raises(ValueError):

        rerank_candidates(
            "income",
            [candidate("a", "Income evidence.")],
            score_pairs=lambda pairs: [],
        )


@pytest.mark.parametrize(
    "score",
    [float("nan"), float("inf")],
)
def test_non_finite_scores(score):

    with pytest.raises(ValueError):

        rerank_candidates(
            "income",
            [candidate("a", "Income evidence.")],
            score_pairs=lambda pairs: [score],
        )


def test_equal_scores_preserve_order():

    ranked = rerank_candidates(
        "income",
        [
            candidate("a", "Income evidence."),
            candidate("b", "Childcare evidence."),
        ],
        score_pairs=lambda pairs: [3.0, 3.0],
    )

    assert [
        item.chunk_id for item in ranked
    ] == ["a", "b"]


def test_cross_threshold_boundary():

    ranked = [
        CrossRankedCandidate(
            candidate("a", "Income evidence."),
            2.5,
        ),
        CrossRankedCandidate(
            candidate("b", "Other evidence."),
            2.4,
        ),
    ]

    accepted = select_reranked(
        ranked,
        threshold=2.5,
    )

    assert [
        item.chunk_id for item in accepted
    ] == ["a"]


def test_cross_encoder_abstention():

    ranked = [
        CrossRankedCandidate(
            candidate("a", "Income evidence."),
            -3.0,
        )
    ]

    assert select_reranked(
        ranked,
        threshold=1.0,
    ) == []


@pytest.mark.parametrize("top_k", [0, -1])
def test_invalid_top_k(top_k):

    with pytest.raises(ValueError):

        select_reranked(
            [],
            top_k=top_k,
        )


def test_cross_calibration_selects_threshold():

    rankings = [
        CrossLabelledRanking(
            QueryLabel(
                query="income",
                relevant_chunk_ids=["a"],
            ),
            [
                CrossRankedCandidate(
                    candidate("a", "Income evidence."),
                    7.0,
                ),
                CrossRankedCandidate(
                    candidate("b", "Other evidence."),
                    -2.0,
                ),
            ],
        ),
        CrossLabelledRanking(
            QueryLabel(
                query="unsupported query",
                relevant_chunk_ids=[],
                negative=True,
            ),
            [
                CrossRankedCandidate(
                    candidate("b", "Other evidence."),
                    1.0,
                )
            ],
        ),
    ]

    points = sweep_cross_thresholds(rankings)

    result = select_threshold(points)

    assert result is not None
    assert result.threshold == 7.0
    assert result.recall == 1.0
    assert result.negative_return_rate == 0.0


def test_cross_calibration_cannot_separate_scores():

    evidence = candidate(
        "a",
        "Income evidence.",
    )

    rankings = [
        CrossLabelledRanking(
            QueryLabel(
                query="income",
                relevant_chunk_ids=["a"],
            ),
            [CrossRankedCandidate(evidence, 3.0)],
        ),
        CrossLabelledRanking(
            QueryLabel(
                query="unsupported",
                relevant_chunk_ids=[],
                negative=True,
            ),
            [CrossRankedCandidate(evidence, 3.0)],
        ),
    ]

    points = sweep_cross_thresholds(rankings)

    assert select_threshold(points) is None