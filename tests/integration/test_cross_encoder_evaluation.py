"""Experimental cross-encoder evaluation."""

from __future__ import annotations

import json
import os
from dataclasses import asdict
from statistics import median
from time import perf_counter

import pytest
from app.corpus.releases import load_chunks
from app.graph.builder import run_workflow
from app.retrieval.cross_encoder import (
    rerank_candidates,
    select_reranked,
)
from app.retrieval.cross_encoder_calibration import (
    CrossLabelledRanking,
    sweep_cross_thresholds,
)
from app.retrieval.eval_comparison import (
    evaluate_ranking,
    summarize,
)
from app.retrieval.relevance import (
    ScoredCandidate,
    gate_candidates,
)
from app.retrieval.relevance_calibration import (
    select_threshold,
)
from app.retrieval.service import retrieve_lexical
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

FRESH_EVALUATION = [
    (
        "out-of-pocket nursery costs",
        ("childcare",),
    ),
    (
        "after-tax earnings per week",
        ("income",),
    ),
    (
        "day nursery charges in financial assessment",
        ("childcare",),
    ),
    (
        "assess weekly earnings and child care expenses",
        ("income", "childcare"),
    ),
    (
        "child benefit monthly payment amount",
        (),
    ),
    (
        "GP visit card renewal deadline",
        (),
    ),
    (
        "childcare tax credit percentage",
        (),
    ),
    (
        "household electricity grant eligibility",
        (),
    ),
]


def test_fresh_dataset_integrity():

    existing = {
        query.casefold().strip()
        for query, _ in CALIBRATION + HELD_OUT
    }

    fresh = {
        query.casefold().strip()
        for query, _ in FRESH_EVALUATION
    }

    assert len(fresh) == len(FRESH_EVALUATION)
    assert fresh.isdisjoint(existing)

    assert sum(
        bool(references)
        for _, references in FRESH_EVALUATION
    ) == 4

    assert sum(
        not references
        for _, references in FRESH_EVALUATION
    ) == 4


def collect_observations(
    data_dir,
    release_id,
    labels,
    bi_encoder,
    cross_scorer,
):

    from app.retrieval.semantic import rank_semantic

    observations = []

    for label in labels:

        start = perf_counter()

        lexical_pack = retrieve_lexical(
            data_dir,
            query=label.query,
            corpus_release_id=release_id,
            top_k=5,
        )

        lexical_ms = (
            perf_counter() - start
        ) * 1000

        assert (
            {"ok", "no_matches"}
            & set(lexical_pack.retrieval_reason_codes)
        )

        start = perf_counter()

        semantic_results = rank_semantic(
            data_dir,
            release_id,
            label.query,
            model=bi_encoder,
            top_k=5,
        )

        semantic_ms = (
            perf_counter() - start
        ) * 1000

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

        start = perf_counter()

        reranked = rerank_candidates(
            label.query,
            candidates,
            score_pairs=cross_scorer,
        )

        rerank_ms = (
            perf_counter() - start
        ) * 1000

        observations.append({
            "label": label,
            "lexical_ids": [
                chunk.chunk_id
                for chunk in lexical_pack.chunks
            ],
            "candidates": candidates,
            "reranked": reranked,
            "lexical_ms": lexical_ms,
            "semantic_ms": semantic_ms,
            "rerank_ms": rerank_ms,
        })

    return observations


def evaluate_observations(
    observations,
    *,
    cross_threshold,
    k=3,
):

    results = {
        "lexical": [],
        "semantic": [],
        "heading_filter": [],
        "cosine_gate": [],
        "cross_encoder_rank": [],
    }

    if cross_threshold is not None:
        results["cross_encoder_gate"] = []

    diagnostics = []

    for item in observations:

        label = item["label"]
        candidates = item["candidates"]
        reranked = item["reranked"]

        heading_filtered = gate_candidates(
            candidates,
            threshold=-1.0,
            top_k=k,
        )

        cosine_gated = gate_candidates(
            candidates,
            threshold=0.29,
            top_k=k,
        )

        strategies = {
            "lexical": item["lexical_ids"],
            "semantic": [
                candidate.chunk_id
                for candidate in candidates
            ],
            "heading_filter": (
                heading_filtered.accepted_ids
            ),
            "cosine_gate": (
                cosine_gated.accepted_ids
            ),
            "cross_encoder_rank": [
                candidate.chunk_id
                for candidate in reranked[:k]
            ],
        }

        if cross_threshold is not None:

            accepted = select_reranked(
                reranked,
                threshold=cross_threshold,
                top_k=k,
            )

            strategies["cross_encoder_gate"] = [
                candidate.chunk_id
                for candidate in accepted
            ]

        per_strategy = {}

        for name, ids in strategies.items():

            evaluation = evaluate_ranking(
                label,
                ids,
                k=k,
            )

            results[name].append(evaluation)

            per_strategy[name] = asdict(
                evaluation
            )

        diagnostics.append({
            "query": label.query,
            "negative": label.negative,
            "cross_scores": [
                {
                    "chunk_id": candidate.chunk_id,
                    "text": candidate.original.text,
                    "cosine_score": (
                        candidate.original.score
                    ),
                    "cross_score": (
                        candidate.cross_score
                    ),
                    "relevant": (
                        candidate.chunk_id
                        in label.relevant_chunk_ids
                    ),
                }
                for candidate in reranked
            ],
            "strategies": per_strategy,
        })

    return {
        "query_count": len(observations),
        "cross_threshold": cross_threshold,
        "summary": {
            name: summarize(evaluations)
            for name, evaluations in results.items()
        },
        "median_latency_ms": {
            "lexical": median(
                item["lexical_ms"]
                for item in observations
            ),
            "semantic": median(
                item["semantic_ms"]
                for item in observations
            ),
            "incremental_reranking": median(
                item["rerank_ms"]
                for item in observations
            ),
            "semantic_plus_reranking": median(
                item["semantic_ms"]
                + item["rerank_ms"]
                for item in observations
            ),
        },
        "per_query": diagnostics,
    }


@pytest.mark.skipif(
    os.environ.get(
        "HCNAV_RUN_LOCAL_MODEL_EVAL"
    ) != "1",
    reason="Local model evaluation requires opt-in",
)
def test_cross_encoder_evaluation(tmp_path):

    import torch
    from sentence_transformers import (
        CrossEncoder,
        SentenceTransformer,
    )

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

    bi_encoder = SentenceTransformer(
        "sentence-transformers/all-MiniLM-L6-v2",
        device="cpu",
        trust_remote_code=False,
        local_files_only=True,
    )

    cross_encoder = CrossEncoder(
        "cross-encoder/ms-marco-MiniLM-L6-v2",
        device="cpu",
        trust_remote_code=False,
        local_files_only=True,
    )

    def cross_scorer(pairs):

        return cross_encoder.predict(
            pairs,
            activation_fn=torch.nn.Identity(),
            show_progress_bar=False,
            convert_to_numpy=True,
        ).tolist()

    # Warm up both models before collecting timings.

    bi_encoder.encode(
        ["synthetic warm-up"],
        normalize_embeddings=True,
    )

    cross_scorer([
        (
            "synthetic warm-up",
            "synthetic document",
        )
    ])

    # Phase 1: Calibration data only.

    calibration_labels = build_labels(
        CALIBRATION,
        reference_ids,
    )

    calibration = collect_observations(
        tmp_path,
        release_id,
        calibration_labels,
        bi_encoder,
        cross_scorer,
    )

    labelled_rankings = [
        CrossLabelledRanking(
            label=item["label"],
            ranked=item["reranked"],
        )
        for item in calibration
    ]

    points = sweep_cross_thresholds(
        labelled_rankings,
        k=3,
    )

    selected = select_threshold(
        points,
        min_recall=0.75,
        max_negative_return_rate=0.0,
    )

    # Freeze the threshold before evaluating
    # either of the remaining datasets.

    frozen_threshold = (
        selected.threshold
        if selected is not None
        else None
    )

    calibration_report = evaluate_observations(
        calibration,
        cross_threshold=frozen_threshold,
    )

    # Phase 2: Previously inspected held-out set.

    previous_held_out = collect_observations(
        tmp_path,
        release_id,
        build_labels(
            HELD_OUT,
            reference_ids,
        ),
        bi_encoder,
        cross_scorer,
    )

    # Phase 3: Fresh evaluation set.

    fresh = collect_observations(
        tmp_path,
        release_id,
        build_labels(
            FRESH_EVALUATION,
            reference_ids,
        ),
        bi_encoder,
        cross_scorer,
    )

    report = {
        "corpus_release_id": release_id,
        "candidate_k": 5,
        "evaluation_k": 3,
        "bi_encoder_model": (
            "sentence-transformers/all-MiniLM-L6-v2"
        ),
        "cross_encoder_model": (
            "cross-encoder/ms-marco-MiniLM-L6-v2"
        ),
        "cosine_threshold": 0.29,
        "selected_cross_threshold": (
            asdict(selected)
            if selected is not None
            else None
        ),
        "threshold_sweep": [
            asdict(point)
            for point in points
        ],
        "calibration": calibration_report,
        "previous_held_out": evaluate_observations(
            previous_held_out,
            cross_threshold=frozen_threshold,
        ),
        "fresh_evaluation": evaluate_observations(
            fresh,
            cross_threshold=frozen_threshold,
        ),
    }

    print("\nCROSS-ENCODER EVALUATION REPORT")

    print(
        json.dumps(
            report,
            indent=2,
            sort_keys=True,
        )
    )

    assert len(calibration) == 8
    assert len(previous_held_out) == 8
    assert len(fresh) == 8

    assert (
        report["fresh_evaluation"]["cross_threshold"]
        == frozen_threshold
    )

    if selected is not None:
        assert selected.recall >= 0.75
        assert selected.negative_return_rate == 0.0