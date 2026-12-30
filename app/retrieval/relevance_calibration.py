"""Experimental calibration of semantic relevance thresholds."""

from __future__ import annotations

from dataclasses import dataclass

from app.retrieval.eval_comparison import (
    evaluate_ranking,
    summarize,
)
from app.retrieval.eval_metrics import QueryLabel
from app.retrieval.relevance import (
    ScoredCandidate,
    gate_candidates,
)


@dataclass(frozen=True)
class LabelledRanking:
    label: QueryLabel
    candidates: list[ScoredCandidate]


@dataclass(frozen=True)
class CalibrationPoint:
    threshold: float
    precision: float
    recall: float
    mrr: float
    negative_return_rate: float


def evaluate_threshold(
    rankings: list[LabelledRanking],
    *,
    threshold: float,
    k: int = 3,
) -> CalibrationPoint:

    evaluations = []

    for ranking in rankings:

        result = gate_candidates(
            ranking.candidates,
            threshold=threshold,
            top_k=k,
        )

        evaluation = evaluate_ranking(
            ranking.label,
            result.accepted_ids,
            k=k,
        )

        evaluations.append(evaluation)

    summary = summarize(evaluations)

    precision = summary["mean_precision_at_k"]
    recall = summary["mean_recall_at_k"]
    mrr = summary["mrr"]
    negative_rate = summary["negative_return_rate"]

    if any(
        metric is None
        for metric in (
            precision,
            recall,
            mrr,
            negative_rate,
        )
    ):
        raise ValueError(
            "Calibration requires positive "
            "and negative queries"
        )

    return CalibrationPoint(
        threshold=threshold,
        precision=float(precision),
        recall=float(recall),
        mrr=float(mrr),
        negative_return_rate=float(negative_rate),
    )


def sweep_thresholds(
    rankings: list[LabelledRanking],
    *,
    thresholds: list[float],
    k: int = 3,
) -> list[CalibrationPoint]:

    if not thresholds:
        raise ValueError(
            "At least one threshold is required"
        )

    return [
        evaluate_threshold(
            rankings,
            threshold=threshold,
            k=k,
        )
        for threshold in thresholds
    ]


def select_threshold(
    points: list[CalibrationPoint],
    *,
    min_recall: float = 0.75,
    max_negative_return_rate: float = 0.0,
) -> CalibrationPoint | None:

    eligible = [
        point
        for point in points
        if point.recall >= min_recall
        and point.negative_return_rate
        <= max_negative_return_rate
    ]

    if not eligible:
        return None

    return max(
        eligible,
        key=lambda point: (
            point.recall,
            point.mrr,
            point.precision,
            -point.threshold,
        ),
    )