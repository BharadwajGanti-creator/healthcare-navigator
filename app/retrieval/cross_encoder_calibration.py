"""Calibrate experimental cross-encoder thresholds."""

from __future__ import annotations

import math
from dataclasses import dataclass

from app.retrieval.cross_encoder import (
    CrossRankedCandidate,
    select_reranked,
)
from app.retrieval.eval_comparison import (
    evaluate_ranking,
    summarize,
)
from app.retrieval.eval_metrics import QueryLabel
from app.retrieval.relevance_calibration import (
    CalibrationPoint,
)


@dataclass(frozen=True)
class CrossLabelledRanking:
    label: QueryLabel
    ranked: list[CrossRankedCandidate]


def sweep_cross_thresholds(
    rankings: list[CrossLabelledRanking],
    *,
    k: int = 3,
) -> list[CalibrationPoint]:

    scores = sorted({
        item.cross_score
        for ranking in rankings
        for item in ranking.ranked
    })

    if not scores:
        return []

    if not all(
        math.isfinite(score)
        for score in scores
    ):
        raise ValueError("Invalid calibration score")

    # Include the reject-all configuration.
    thresholds = scores + [
        math.nextafter(scores[-1], math.inf)
    ]

    points = []

    for threshold in thresholds:

        evaluations = []

        for ranking in rankings:

            accepted = select_reranked(
                ranking.ranked,
                threshold=threshold,
                top_k=k,
            )

            evaluation = evaluate_ranking(
                ranking.label,
                [
                    item.chunk_id
                    for item in accepted
                ],
                k=k,
            )

            evaluations.append(evaluation)

        summary = summarize(evaluations)

        precision = summary["mean_precision_at_k"]
        recall = summary["mean_recall_at_k"]
        mrr = summary["mrr"]
        negative_rate = summary["negative_return_rate"]

        if any(
            value is None
            for value in (
                precision,
                recall,
                mrr,
                negative_rate,
            )
        ):
            raise ValueError(
                "Positive and negative queries "
                "are required"
            )

        points.append(
            CalibrationPoint(
                threshold=threshold,
                precision=float(precision),
                recall=float(recall),
                mrr=float(mrr),
                negative_return_rate=float(
                    negative_rate
                ),
            )
        )

    return points