"""Experimental retrieval quality comparison."""

from __future__ import annotations

import json
import os
from dataclasses import asdict

import pytest
from app.contracts.evidence import AuthorityTier, EvidenceChunk
from app.corpus.releases import load_chunks
from app.graph.builder import run_workflow
from app.llm.context import build_context
from app.retrieval.eval_comparison import (
    evaluate_ranking,
    summarize,
)
from app.retrieval.eval_metrics import QueryLabel
from app.retrieval.hybrid import reciprocal_rank_fusion
from app.retrieval.service import retrieve_lexical
from tests.integration.test_graph_workflow import (
    _bootstrap,
    _means_request,
)


def test_partial_recall():
    label = QueryLabel(
        query="example query",
        relevant_chunk_ids=["a", "b", "c"],
    )

    result = evaluate_ranking(
        label,
        ["x", "b", "y"],
        k=3,
    )

    assert result.precision_at_k == pytest.approx(1 / 3)
    assert result.recall_at_k == pytest.approx(1 / 3)
    assert result.reciprocal_rank == pytest.approx(1 / 2)


def test_negative_query():
    label = QueryLabel(
        query="unsupported query",
        relevant_chunk_ids=[],
        negative=True,
    )

    empty_result = evaluate_ranking(
        label,
        [],
        k=3,
    )

    irrelevant_result = evaluate_ranking(
        label,
        ["a", "b"],
        k=3,
    )

    assert empty_result.false_return is False
    assert irrelevant_result.false_return is True

    assert empty_result.precision_at_k is None
    assert empty_result.recall_at_k is None
    assert empty_result.reciprocal_rank is None


def test_ranking_position():
    label = QueryLabel(
        query="example",
        relevant_chunk_ids=["a"],
    )

    first = evaluate_ranking(
        label,
        ["a", "b", "c"],
    )

    third = evaluate_ranking(
        label,
        ["b", "c", "a"],
    )

    assert first.recall_at_k == third.recall_at_k
    assert first.precision_at_k == third.precision_at_k

    assert first.reciprocal_rank == 1.0
    assert third.reciprocal_rank == pytest.approx(1 / 3)


@pytest.mark.parametrize("invalid_k", [0, -1])
def test_invalid_k(invalid_k):
    label = QueryLabel(
        query="example",
        relevant_chunk_ids=["a"],
    )

    with pytest.raises(ValueError):
        evaluate_ranking(
            label,
            ["a"],
            k=invalid_k,
        )


@pytest.mark.skipif(
    os.environ.get("HCNAV_RUN_LOCAL_MODEL_EVAL") != "1",
    reason="Local embedding evaluation requires explicit opt-in",
)
def test_retrieval_comparison(tmp_path):
    from app.retrieval.semantic import rank_semantic
    from sentence_transformers import SentenceTransformer

    # 1. Bootstrap the existing synthetic workflow.
    deps = _bootstrap(tmp_path)

    final = run_workflow(
        _means_request(),
        deps,
    )

    assert final.corpus_release_id is not None
    assert final.reasoning is not None
    assert final.evidence is not None

    release_id = final.corpus_release_id

    # 2. Load the complete synthetic corpus.
    stored_chunks = load_chunks(
        tmp_path,
        release_id,
    )

    # Convert persisted records into EvidenceChunk contracts.
    chunks_by_id = {
        chunk.chunk_id: EvidenceChunk(
            chunk_id=chunk.chunk_id,
            source_id=chunk.source_id,
            corpus_release_id=chunk.corpus_release_id,
            authority_tier=chunk.authority_tier,
            text=chunk.text,
            heading_path=chunk.heading_path,
            byte_offset_start=chunk.byte_offset_start,
            byte_offset_end=chunk.byte_offset_end,
            page_number=chunk.page_number,
        )
        for chunk in stored_chunks
        if chunk.authority_tier == AuthorityTier.PRIMARY
    }

    # 3. Establish ground truth independently of search.
    childcare_text = (
        "Childcare costs may be considered in a means test. "
        "Example: €800 monthly with allowance."
    )

    income_text = (
        "Net weekly income is compared to a qualifying "
        "financial threshold."
    )

    childcare_matches = [
        chunk.chunk_id
        for chunk in chunks_by_id.values()
        if chunk.text.strip() == childcare_text
    ]

    income_matches = [
        chunk.chunk_id
        for chunk in chunks_by_id.values()
        if chunk.text.strip() == income_text
    ]

    assert len(childcare_matches) == 1
    assert len(income_matches) == 1

    childcare_id = childcare_matches[0]
    income_id = income_matches[0]

    labels = [
        QueryLabel(
            query="childcare costs",
            relevant_chunk_ids=[childcare_id],
        ),
        QueryLabel(
            query="childcare expenses",
            relevant_chunk_ids=[childcare_id],
        ),
        QueryLabel(
            query="daycare fees",
            relevant_chunk_ids=[childcare_id],
        ),
        QueryLabel(
            query="net weekly income",
            relevant_chunk_ids=[income_id],
        ),
        QueryLabel(
            query="means test",
            relevant_chunk_ids=[
                childcare_id,
                income_id,
            ],
        ),
        QueryLabel(
            query="carer allowance",
            relevant_chunk_ids=[],
            negative=True,
        ),
        QueryLabel(
            query="dental treatment",
            relevant_chunk_ids=[],
            negative=True,
        ),
    ]

    # 4. Load the previously downloaded local model.
    model = SentenceTransformer(
        "sentence-transformers/all-MiniLM-L6-v2",
        device="cpu",
        trust_remote_code=False,
        local_files_only=True,
    )

    k = 3
    candidate_k = 5

    results = {
        "lexical": [],
        "semantic": [],
        "hybrid": [],
        "hybrid_context": [],
    }

    context_diagnostics = []

    for label in labels:

        # 5. Lexical retrieval.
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

        # 6. Semantic retrieval.
        semantic_results = rank_semantic(
            tmp_path,
            release_id,
            label.query,
            model=model,
            top_k=candidate_k,
        )

        semantic_ids = [
            chunk.chunk_id
            for chunk, _score in semantic_results
        ]

        # 7. Hybrid retrieval using RRF.
        fused = reciprocal_rank_fusion(
            [lexical_ids, semantic_ids],
            top_k=k,
        )

        hybrid_ids = [
            chunk_id
            for chunk_id, _score in fused
        ]

        # 8. Construct experimental candidate evidence.
        candidate_pack = final.evidence.model_copy(
            update={
                "chunks": [
                    chunks_by_id[chunk_id]
                    for chunk_id in hybrid_ids
                ]
            }
        )

        # 9. Execute the context engineering component.
        context = build_context(
            reasoning=final.reasoning,
            evidence=candidate_pack,
            max_input_tokens=400,
            max_chunks=k,
        )

        context_ids = list(context.selected_chunk_ids)

        assert context.input_tokens <= 400

        context_diagnostics.append(
            {
                "query": label.query,
                "hybrid_candidate_count": len(hybrid_ids),
                "selected_count": len(context_ids),
                "input_tokens": context.input_tokens,
            }
        )

        # 10. Evaluate each retrieval strategy.
        rankings = {
            "lexical": lexical_ids,
            "semantic": semantic_ids,
            "hybrid": hybrid_ids,
            "hybrid_context": context_ids,
        }

        for strategy, ranked_ids in rankings.items():
            evaluation = evaluate_ranking(
                label,
                ranked_ids,
                k=k,
            )

            results[strategy].append(evaluation)

    # 11. Aggregate and display evaluation results.
    report = {
        "k": k,
        "candidate_k": candidate_k,
        "summary": {
            strategy: summarize(evaluations)
            for strategy, evaluations in results.items()
        },
        "per_query": {
            strategy: [
                asdict(evaluation)
                for evaluation in evaluations
            ]
            for strategy, evaluations in results.items()
        },
        "context_diagnostics": context_diagnostics,
    }

    print("\nRETRIEVAL COMPARISON REPORT")

    print(
        json.dumps(
            report,
            indent=2,
            sort_keys=True,
        )
    )

    # 12. Verify experiment completeness.
    assert all(
        len(evaluations) == len(labels)
        for evaluations in results.values()
    )

    # Preserve previously observed lexical behaviour.
    lexical_by_query = {
        evaluation.query: evaluation
        for evaluation in results["lexical"]
    }

    assert (
        lexical_by_query["childcare costs"].recall_at_k
        == 1.0
    )

    assert (
        lexical_by_query["daycare fees"].recall_at_k
        == 0.0
    )

    assert (
        lexical_by_query["carer allowance"].false_return
        is False
    )