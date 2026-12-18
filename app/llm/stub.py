"""Offline deterministic LLM stub for CI and default runtime."""

from __future__ import annotations

from app.contracts.llm_explanation import ExplanationClaim, LLMExplanationOutput
from app.llm.protocol import ExplanationLLMClient, ExplanationRequest


class StubExplanationClient(ExplanationLLMClient):
    def explain(self, request: ExplanationRequest) -> LLMExplanationOutput:
        _ = request
        return LLMExplanationOutput(
            outcome_class="unclear",
            rule_track="none",
            summary="[Stub LLM] Explanation disabled — deterministic stub only.",
            claims=[],
        )


class ScriptedExplanationClient(ExplanationLLMClient):
    """Test double returning a preconfigured payload or raising."""

    def __init__(
        self,
        *,
        response: LLMExplanationOutput | None = None,
        error: Exception | None = None,
    ):
        self._response = response
        self._error = error

    def explain(self, request: ExplanationRequest) -> LLMExplanationOutput:
        _ = request
        if self._error:
            raise self._error
        if self._response:
            return self._response
        return LLMExplanationOutput(
            outcome_class="likely_eligible",
            rule_track="means_test_8_to_69",
            summary="Scripted explanation.",
            claims=[
                ExplanationClaim(
                    claim_id="c1",
                    text="Means test policy text reference.",
                    chunk_ids=["synthetic-chunk-0"],
                )
            ],
        )