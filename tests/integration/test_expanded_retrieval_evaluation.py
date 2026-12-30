"""Expanded synthetic retrieval benchmark."""

from __future__ import annotations

import json
import os
from dataclasses import asdict

import pytest
from app.contracts.evidence import AuthorityTier
from app.corpus.releases import load_chunks
from app.graph.builder import run_workflow
from app.retrieval.eval_comparison import (
    evaluate_ranking,
    summarize,
)
from app.retrieval.eval_metrics import QueryLabel
from app.retrieval.service import retrieve_lexical
from tests.integration.test_graph_workflow import (
    _bootstrap,
    _means_request,
)

REFERENCE_TEXTS = {
    "childcare": (
        "Childcare costs may be considered in a means test. "
        "Example: €800 monthly with allowance."
    ),
    "income": (
        "Net weekly income is compared to a qualifying "
        "financial threshold."
    ),
}


CALIBRATION = [
    ("nursery payments", ("childcare",)),
    ("weekly take-home pay", ("income",)),
    ("childcare expenditure", ("childcare",)),
    ("gp visit card means test", ("income", "childcare")),
    ("hospital parking charges", ()),
    ("prescription reimbursement", ()),
    ("physiotherapy entitlement", ()),
    ("wheelchair grant application", ()),
]


HELD_OUT = [
    ("creche expenditure", ("childcare",)),
    ("income after deductions", ("income",)),
    ("cost of looking after children", ("childcare",)),
    ("financial assessment including childcare",
     ("income", "childcare")),
    ("optical examination allowance", ()),
    ("ambulance reimbursement", ()),
    ("hearing aid subsidy", ()),
    ("carer allowance payment amount", ()),
]


def resolve_reference_ids(chunks):
    reference_ids = {}

    for name, reference_text in REFERENCE_TEXTS.items():

        matches = [
            chunk.chunk_id
            for chunk in chunks
            if chunk.authority_tier == AuthorityTier.PRIMARY
            and chunk.text.strip() == reference_text
        ]

        if len(matches) != 1:
            raise ValueError(
                f"Expected exactly one chunk for {name}; "
                f"found {len(matches)}"
            )

        reference_ids[name] = matches[0]

    return reference_ids


def build_labels(dataset, reference_ids):
    return [
        QueryLabel(
            query=query,
            relevant_chunk_ids=[
                reference_ids[name]
                for name in references
            ],
            negative=not references,
        )
        for query, references in dataset
    ]


def test_dataset_split_integrity():
    calibration_queries = {
        query.strip().casefold()
        for query, _ in CALIBRATION
    }

    held_out_queries = {
        query.strip().casefold()
        for query, _ in HELD_OUT
    }

    assert len(calibration_queries) == len(CALIBRATION)
    assert len(held_out_queries) == len(HELD_OUT)

    assert calibration_queries.isdisjoint(
        held_out_queries
    )

    for dataset in (CALIBRATION, HELD_OUT):

        positive = [
            query
            for query, references in dataset
            if references
        ]

        negative = [
            query
            for query, references in dataset
            if not references
        ]

        assert len(positive) == 4
        assert len(negative) == 4

        for _, references in dataset:
            assert set(references) <= set(REFERENCE_TEXTS)


def test_reference_resolution(tmp_path):

    deps = _bootstrap(tmp_path)

    final = run_workflow(
        _means_request(),
        deps,
    )

    assert final.corpus_release_id is not None

    chunks = load_chunks(
        tmp_path,
        final.corpus_release_id,
    )

    reference_ids = resolve_reference_ids(chunks)

    assert len(reference_ids) == 2

    assert len(set(reference_ids.values())) == 2


@pytest.mark.skipif(
    os.environ.get("HCNAV_RUN_LOCAL_MODEL_EVAL") != "1",
    reason="Local embedding evaluation requires explicit opt-in",
)
def test_expanded_retrieval_evaluation(tmp_path):

    from app.retrieval.semantic import rank_semantic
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

    split = os.environ.get(
        "HCNAV_EVAL_SPLIT",
        "calibration",
    )

    datasets = {
        "calibration": CALIBRATION,
        "held_out": HELD_OUT,
    }

    assert split in datasets

    labels = build_labels(
        datasets[split],
        reference_ids,
    )

    model = SentenceTransformer(
        "sentence-transformers/all-MiniLM-L6-v2",
        device="cpu",
        trust_remote_code=False,
        local_files_only=True,
    )

    k = 3
    candidate_k = 5

    lexical_evaluations = []
    semantic_evaluations = []
    score_records = []

    for label in labels:

        lexical_pack = retrieve_lexical(
            tmp_path,
            query=label.query,
            corpus_release_id=release_id,
            top_k=candidate_k,
        )

        assert (
            {"ok", "no_matches"}
            & set(lexical_pack.retrieval_reason_codes)
        )

        lexical_ids = [
            chunk.chunk_id
            for chunk in lexical_pack.chunks
        ]

        semantic_results = rank_semantic(
            tmp_path,
            release_id,
            label.query,
            model=model,
            top_k=candidate_k,
        )

        semantic_ids = [
            chunk.chunk_id
            for chunk, _ in semantic_results
        ]

        lexical_evaluations.append(
            evaluate_ranking(
                label,
                lexical_ids,
                k=k,
            )
        )

        semantic_evaluations.append(
            evaluate_ranking(
                label,
                semantic_ids,
                k=k,
            )
        )

        score_records.append({
            "query": label.query,
            "negative": label.negative,
            "candidates": [
                {
                    "chunk_id": chunk.chunk_id,
                    "text": chunk.text,
                    "score": score,
                    "relevant": (
                        chunk.chunk_id
                        in label.relevant_chunk_ids
                    ),
                }
                for chunk, score in semantic_results
            ],
        })

    report = {
        "split": split,
        "corpus_release_id": release_id,
        "k": k,
        "candidate_k": candidate_k,
        "summary": {
            "lexical": summarize(
                lexical_evaluations
            ),
            "semantic": summarize(
                semantic_evaluations
            ),
        },
        "per_query": {
            "lexical": [
                asdict(item)
                for item in lexical_evaluations
            ],
            "semantic": [
                asdict(item)
                for item in semantic_evaluations
            ],
        },
        "score_records": score_records,
    }

    print("\nEXPANDED RETRIEVAL EVALUATION")

    print(
        json.dumps(
            report,
            indent=2,
            sort_keys=True,
        )
    )

    assert len(lexical_evaluations) == len(labels)
    assert len(semantic_evaluations) == len(labels)
    assert len(score_records) == len(labels)