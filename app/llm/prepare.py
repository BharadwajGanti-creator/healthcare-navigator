
"""Prepare explanation prompts and their exact evidence scope."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import partial

from app.contracts.evidence import EvidencePack
from app.contracts.reasoning import ReasoningOutcome
from app.llm.context import (
    build_context,
    count_model_tokens,
)
from app.llm.prompt import build_explanation_prompts
from app.llm.protocol import ExplanationRequest


@dataclass(frozen=True)
class PreparedExplanation:
    request: ExplanationRequest
    selected_evidence: EvidencePack


def prepare_explanation(
    *,
    reasoning: ReasoningOutcome,
    evidence: EvidencePack,
    budgeted: bool,
    max_input_tokens: int,
    max_chunks: int,
    model_name: str,
    include_financial_amounts: bool,
    max_output_tokens: int,
    timeout_s: float,
) -> PreparedExplanation:

    if budgeted:
        context = build_context(
            reasoning=reasoning,
            evidence=evidence,
            max_input_tokens=max_input_tokens,
            max_chunks=max_chunks,
            count_tokens=partial(
                count_model_tokens,
                model_name=model_name,
            ),
        )

        system_prompt = context.system_prompt
        user_prompt = context.user_prompt
        selected = context.selected_evidence

    else:
        system_prompt, user_prompt = (
            build_explanation_prompts(
                reasoning=reasoning,
                evidence=evidence,
                include_financial_amounts=(
                    include_financial_amounts
                ),
            )
        )

        # The legacy prompt truncates and sanitizes text.
        # Verify against transmitted text, not the original.
        rows = json.loads(user_prompt)[
            "inputs"
        ]["evidence_chunks"]

        original = {
            chunk.chunk_id: chunk
            for chunk in evidence.chunks
        }

        selected = evidence.model_copy(
            update={
                "chunks": [
                    original[row["chunk_id"]].model_copy(
                        update={"text": row["text"]}
                    )
                    for row in rows
                ]
            }
        )

    if not selected.chunks:
        raise ValueError("No usable explanation context")

    return PreparedExplanation(
        request=ExplanationRequest(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_tokens=max_output_tokens,
            timeout_s=timeout_s,
        ),
        selected_evidence=selected,
    )
