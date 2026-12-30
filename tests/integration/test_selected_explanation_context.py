
"""Selected evidence and budgeted explanation integration."""

import json
from dataclasses import replace

from app.contracts.llm_explanation import (
    ExplanationClaim,
    LLMExplanationOutput,
)
from app.graph.builder import run_workflow
from app.llm.prepare import prepare_explanation
from app.llm.verify import verify_explanation
from tests.integration.test_graph_workflow import (
    _bootstrap,
    _means_request,
)


class RecordingClient:

    def __init__(self):
        self.requests = []

    def explain(self, request):
        self.requests.append(request)
        raise RuntimeError("Synthetic provider failure")


def test_budgeted_context_disabled_with_llm_off(tmp_path):

    deps = _bootstrap(tmp_path)
    client = RecordingClient()

    final = run_workflow(
        _means_request(),
        replace(
            deps,
            llm_client=client,
            llm_enabled=False,
            llm_budgeted_context=True,
        ),
    )

    assert not client.requests
    assert final.explanation_verified is True
    assert "Deterministic explanation stub" in (
        final.explanation_md or ""
    )


def test_insufficient_token_budget_abstains(tmp_path):

    deps = _bootstrap(tmp_path)
    client = RecordingClient()

    final = run_workflow(
        _means_request(),
        replace(
            deps,
            llm_client=client,
            llm_enabled=True,
            llm_budgeted_context=True,
            llm_input_token_budget=1,
        ),
    )

    assert not client.requests
    assert final.fallback_message
    assert final.explanation_verified is False
    assert not final.citations
    assert final.reasoning is not None


def test_tokenizer_failure_abstains(tmp_path):

    deps = _bootstrap(tmp_path)
    client = RecordingClient()

    final = run_workflow(
        _means_request(),
        replace(
            deps,
            llm_client=client,
            llm_enabled=True,
            llm_budgeted_context=True,
            llm_model="unknown-tokenizer-model",
        ),
    )

    assert not client.requests
    assert final.fallback_message
    assert final.explanation_verified is False


def test_provider_failure_routes_to_fallback(tmp_path):

    deps = _bootstrap(tmp_path)
    client = RecordingClient()

    final = run_workflow(
        _means_request(),
        replace(
            deps,
            llm_client=client,
            llm_enabled=True,
            llm_budgeted_context=True,
        ),
    )

    assert len(client.requests) == 1
    assert final.fallback_message
    assert final.explanation_verified is False
    assert not final.citations


def test_excluded_chunk_is_rejected(tmp_path):

    deps = _bootstrap(tmp_path)
    final = run_workflow(_means_request(), deps)

    assert final.reasoning
    assert final.evidence

    prepared = prepare_explanation(
        reasoning=final.reasoning,
        evidence=final.evidence,
        budgeted=True,
        max_input_tokens=400,
        max_chunks=1,
        model_name="gpt-4o-mini",
        include_financial_amounts=False,
        max_output_tokens=600,
        timeout_s=20.0,
    )

    selected_ids = {
        chunk.chunk_id
        for chunk in prepared.selected_evidence.chunks
    }

    excluded = next(
        chunk
        for chunk in final.evidence.chunks
        if chunk.chunk_id not in selected_ids
    )

    output = LLMExplanationOutput(
        outcome_class=(
            final.reasoning.outcome_class.value
        ),
        rule_track=str(final.reasoning.rule_track),
        summary="Synthetic explanation.",
        claims=[
            ExplanationClaim(
                claim_id="claim-1",
                text="Synthetic evidence claim.",
                chunk_ids=[excluded.chunk_id],
            )
        ],
    )

    result = verify_explanation(
        output=output,
        reasoning=final.reasoning,
        evidence=prepared.selected_evidence,
    )

    assert not result.ok

    assert any(
        issue.code == "fabricated_citation"
        for issue in result.issues
    )


def test_prompt_matches_verification_scope(tmp_path):

    deps = _bootstrap(tmp_path)
    final = run_workflow(_means_request(), deps)

    assert final.evidence
    assert final.reasoning

    for budgeted in (False, True):
        prepared = prepare_explanation(
            reasoning=final.reasoning,
            evidence=final.evidence,
            budgeted=budgeted,
            max_input_tokens=400,
            max_chunks=5,
            model_name="gpt-4o-mini",
            include_financial_amounts=False,
            max_output_tokens=600,
            timeout_s=20.0,
        )

        payload = json.loads(
            prepared.request.user_prompt
        )

        rows = payload["inputs"]["evidence_chunks"]

        assert [
            (row["chunk_id"], row["text"])
            for row in rows
        ] == [
            (chunk.chunk_id, chunk.text)
            for chunk in prepared.selected_evidence.chunks
        ]


def test_successful_selected_citation(tmp_path):

    class GroundedClient:

        def explain(self, request):
            inputs = json.loads(
                request.user_prompt
            )["inputs"]

            for chunk in inputs["evidence_chunks"]:
                for phrase in (
                    "net weekly income",
                    "childcare costs may",
                ):
                    if phrase in chunk["text"].lower():
                        return LLMExplanationOutput(
                            outcome_class=inputs[
                                "deterministic_outcome_class"
                            ],
                            rule_track=inputs[
                                "deterministic_rule_track"
                            ],
                            summary="Synthetic explanation.",
                            claims=[
                                ExplanationClaim(
                                    claim_id="claim-1",
                                    text=phrase,
                                    chunk_ids=[
                                        chunk["chunk_id"]
                                    ],
                                )
                            ],
                        )

            raise AssertionError(
                "Expected synthetic evidence phrase absent"
            )

    deps = _bootstrap(tmp_path)

    final = run_workflow(
        _means_request(),
        replace(
            deps,
            llm_client=GroundedClient(),
            llm_enabled=True,
            llm_budgeted_context=True,
        ),
    )

    assert final.explanation_verified is True
    assert not final.fallback_message
    assert len(final.citations) == 1
    assert final.explanation_md
    assert final.citations[0].citation_id in (
        final.explanation_md
    )
