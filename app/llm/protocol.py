"""Provider-independent LLM interface."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from app.contracts.llm_explanation import LLMExplanationOutput


@dataclass(frozen=True)
class ExplanationRequest:
    system_prompt: str
    user_prompt: str
    max_tokens: int
    timeout_s: float


@runtime_checkable
class ExplanationLLMClient(Protocol):
    """Generate schema-constrained explanation JSON — never recalculates eligibility."""

    def explain(self, request: ExplanationRequest) -> LLMExplanationOutput: ...