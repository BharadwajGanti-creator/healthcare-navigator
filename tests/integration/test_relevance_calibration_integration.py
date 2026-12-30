"""Calibrate and evaluate experimental relevance gating."""

from __future__ import annotations

import json
import os
from dataclasses import asdict

import pytest
from app.corpus.releases import load_chunks
from app.graph.builder import run_workflow
from app.retrieval.eval_comparison import (
    evaluate_ranking,
    summarize,
)
from app.retrieval.relevance import (
    ScoredCandidate,
    gate_candidates,
)
from app.retrieval.relevance_calibration import (
    LabelledRanking,
    select_threshold,
    sweep_thresholds,
)
from tests.integration.test_expanded_retrieval_evaluation import (
    CALIBRATION,
    HELD_OUT,
    build_labels,
    resolve_reference_ids,
)
from tests.integration.test_graph_workflow import (
    _bootstrap,
    _means_request,
)


def collect_rankings(
    data_dir,
    release_id,
    labels,
    model,
    *,
    candidate_k=5,
):

    from app.retrieval.semantic import rank_semantic

    rankings = []

    for label in labels:

        semantic_results = rank_semantic(
            data_dir,
            release_id,
            label.query,
            model=model,
            top_k=candidate_k,
        )

        candidates = [
            ScoredCandidate(
                chunk_id=chunk.chunk_id,
                text=chunk.text,
                heading_path=tuple(
                    chunk.heading_path
                ),
                score=score,
            )
            for chunk, score in semantic_results
        ]

        rankings.append(
            LabelledRanking(
                label=label,
                candidates=candidates,
            )
        )

    return rankings


def compare_strategies(
    rankings,
    *,
    threshold,
    k=3,
):

    strategies = {
        "semantic_baseline": [],
        "heading_filter": [],
        "relevance_gate": [],
    }

    diagnostics = []

    for ranking in rankings:

        baseline_ids = [
            candidate.chunk_id
            for candidate in ranking.candidates
        ]

        heading_result = gate_candidates(
            ranking.candidates,
            threshold=-1.0,
            top_k=k,
        )

        gated_result = gate_candidates(
            ranking.candidates,
            threshold=threshold,
            top_k=k,
        )

        strategy_ids = {
            "semantic_baseline": baseline_ids,
            "heading_filter": heading_result.accepted_ids,
            "relevance_gate": gated_result.accepted_ids,
        }

        for strategy, ids in strategy_ids.items():

            evaluation = evaluate_ranking(
                ranking.label,
                ids,
                k=k,
            )

            strategies[strategy].append(
                evaluation
            )

        diagnostics.append({
            "query": ranking.label.query,
            "negative": ranking.label.negative,
            "relevant_ids": (
                ranking.label.relevant_chunk_ids
            ),
            "abstained": gated_result.abstained,
            "accepted": [
                asdict(candidate)
                for candidate in gated_result.accepted
            ],
            "rejected": [
                asdict(candidate)
                for candidate in gated_result.rejected
            ],
        })

    positive_abstentions = sum(
        item["abstained"]
        for item in diagnostics
        if not item["negative"]
    )

    negative_abstentions = sum(
        item["abstained"]
        for item in diagnostics
        if item["negative"]
    )

    return {
        "threshold": threshold,
        "summary": {
            name: summarize(results)
            for name, results in strategies.items()
        },
        "positive_abstentions": positive_abstentions,
        "negative_abstentions": negative_abstentions,
        "per_query": diagnostics,
    }


@pytest.mark.skipif(
    os.environ.get(
        "HCNAV_RUN_LOCAL_MODEL_EVAL"
    ) != "1",
    reason="Local embedding evaluation requires explicit opt-in",
)
def test_relevance_calibration(tmp_path):

    from sentence_transformers import SentenceTransformer

    deps = _bootstrap(tmp_path)

    final = run_workflow(
        _means_request(),
        deps,
    )

    assert final.corpus_release_id is not None

    release_id = final.corpus_release_id

    chunks = load_chunks(
        tmp_path,
        release_id,
    )

    reference_ids = resolve_reference_ids(chunks)

    model = SentenceTransformer(
        "sentence-transformers/all-MiniLM-L6-v2",
        device="cpu",
        trust_remote_code=False,
        local_files_only=True,
    )

    # Phase 1: Calibration data only.

    calibration_labels = build_labels(
        CALIBRATION,
        reference_ids,
    )

    calibration_rankings = collect_rankings(
        tmp_path,
        release_id,
        calibration_labels,
        model,
    )

    thresholds = [
        point / 100
        for point in range(20, 61)
    ]

    points = sweep_thresholds(
        calibration_rankings,
        thresholds=thresholds,
        k=3,
    )

    assert len(points) == 41

    selected = select_threshold(
        points,
        min_recall=0.75,
        max_negative_return_rate=0.0,
    )

    print("\nTHRESHOLD CALIBRATION REPORT")

    print(
        json.dumps(
            {
                "corpus_release_id": release_id,
                "threshold_sweep": [
                    asdict(point)
                    for point in points
                ],
                "selected": (
                    asdict(selected)
                    if selected is not None
                    else None
                ),
            },
            indent=2,
        )
    )

    assert selected is not None, (
        "No threshold satisfied the predefined "
        "calibration requirements"
    )

    # Phase 2: Freeze the selected threshold.

    frozen_threshold = selected.threshold

    calibration_report = compare_strategies(
        calibration_rankings,
        threshold=frozen_threshold,
    )

    # Phase 3: Access the held-out examples.

    held_out_labels = build_labels(
        HELD_OUT,
        reference_ids,
    )

    held_out_rankings = collect_rankings(
        tmp_path,
        release_id,
        held_out_labels,
        model,
    )

    held_out_report = compare_strategies(
        held_out_rankings,
        threshold=frozen_threshold,
    )

    # Phase 4: Report without recalibrating.

    report = {
        "frozen_threshold": frozen_threshold,
        "calibration": calibration_report,
        "held_out": held_out_report,
    }

    print("\nRELEVANCE GATE EVALUATION REPORT")

    print(
        json.dumps(
            report,
            indent=2,
        )
    )

    assert len(calibration_rankings) == len(CALIBRATION)
    assert len(held_out_rankings) == len(HELD_OUT)

    assert (
        calibration_report["threshold"]
        == held_out_report["threshold"]
    )

    for ranking in (
        calibration_rankings + held_out_rankings
    ):
        result = gate_candidates(
            ranking.candidates,
            threshold=frozen_threshold,
            top_k=3,
        )

        assert len(result.accepted) <= 3

        assert all(
            candidate.score >= frozen_threshold
            for candidate in result.accepted
        )