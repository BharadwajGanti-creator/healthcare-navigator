"""Injectable workflow dependencies (per request / app lifespan)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.llm.factory import build_explanation_client
from app.llm.protocol import ExplanationLLMClient
from app.settings import AppSettings, RuntimeMode


@dataclass(frozen=True)
class WorkflowDeps:
    data_dir: Path
    runtime_mode: RuntimeMode
    allow_test_fixtures: bool
    llm_client: ExplanationLLMClient
    llm_enabled: bool
    llm_include_financial_amounts: bool
    llm_max_tokens: int
    llm_timeout_s: float
    llm_budgeted_context: bool = False
    llm_input_token_budget: int = 400
    llm_context_max_chunks: int = 5
    llm_model: str = "gpt-4o-mini"

    @property
    def synthetic_artifacts_permitted(self) -> bool:
        return (
            self.runtime_mode == RuntimeMode.NON_PRODUCTION_TEST and self.allow_test_fixtures
        )

    @classmethod
    def from_settings(cls, settings: AppSettings) -> WorkflowDeps:
        return cls(
            data_dir=settings.data_dir,
            runtime_mode=settings.runtime_mode,
            allow_test_fixtures=settings.allow_test_fixtures,
            llm_client=build_explanation_client(settings),
            llm_enabled=settings.llm_enabled,
            llm_include_financial_amounts=settings.llm_include_financial_amounts,
            llm_max_tokens=settings.llm_max_tokens,
            llm_timeout_s=settings.llm_timeout_s,
            llm_budgeted_context=settings.llm_budgeted_context,
            llm_input_token_budget=settings.llm_input_token_budget,
            llm_context_max_chunks=settings.llm_context_max_chunks,
            llm_model=settings.llm_model,
        )