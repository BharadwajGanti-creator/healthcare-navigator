"""Unit tests for experimental threshold calibration."""

from __future__ import annotations

import pytest
from app.retrieval.eval_metrics import QueryLabel
from app.retrieval.relevance import ScoredCandidate
from app.retrieval.relevance_calibration import (
    CalibrationPoint,
    LabelledRanking,
    evaluate_threshold,
    select_threshold,
    sweep_thresholds,
)


def synthetic_rankings() -> list[LabelledRanking]:

    return [
        LabelledRanking(
            label=QueryLabel(
                query="childcare costs",
                relevant_chunk_ids=["a"],
            ),
            candidates=[
                ScoredCandidate(
                    "a",
                    "Childcare costs may be considered.",
                    ("Allowable expenses",),
                    0.65,
                ),
                ScoredCandidate(
                    "b",
                    "Net weekly income.",
                    ("Means test",),
                    0.20,
                ),
            ],
        ),
        LabelledRanking(
            label=QueryLabel(
                query="unsupported query",
                relevant_chunk_ids=[],
                negative=True,
            ),
            candidates=[
                ScoredCandidate(
                    "b",
                    "Net weekly income.",
                    ("Means test",),
                    0.25,
                )
            ],
        ),
    ]


def test_calibration_metrics():

    point = evaluate_threshold(
        synthetic_rankings(),
        threshold=0.30,
        k=3,
    )

    assert point.precision == pytest.approx(1 / 3)
    assert point.recall == 1.0
    assert point.mrr == 1.0
    assert point.negative_return_rate == 0.0


def test_sweep_selects_valid_threshold():

    points = sweep_thresholds(
        synthetic_rankings(),
        thresholds=[0.20, 0.30, 0.70],
    )

    selected = select_threshold(points)

    assert selected is not None
    assert selected.threshold == 0.30


def test_no_acceptable_threshold():

    points = [
        CalibrationPoint(
            threshold=0.20,
            precision=0.60,
            recall=1.0,
            mrr=1.0,
            negative_return_rate=0.50,
        ),
        CalibrationPoint(
            threshold=0.70,
            precision=0.20,
            recall=0.25,
            mrr=0.25,
            negative_return_rate=0.0,
        ),
    ]

    assert select_threshold(points) is None


def test_equivalent_metrics_prefer_lower_threshold():

    points = [
        CalibrationPoint(
            0.40, 0.33, 1.0, 1.0, 0.0
        ),
        CalibrationPoint(
            0.30, 0.33, 1.0, 1.0, 0.0
        ),
    ]

    selected = select_threshold(points)

    assert selected is not None
    assert selected.threshold == 0.30


def test_empty_threshold_sweep():

    with pytest.raises(ValueError):
        sweep_thresholds(
            synthetic_rankings(),
            thresholds=[],
        )


def test_missing_negative_queries():

    with pytest.raises(ValueError):
        evaluate_threshold(
            synthetic_rankings()[:1],
            threshold=0.30,
        )