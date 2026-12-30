"""Runtime settings — production fails closed on synthetic test fixtures."""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class RuntimeMode(StrEnum):
    PRODUCTION = "production"
    NON_PRODUCTION_TEST = "non_production_test"


class LlmProviderMode(StrEnum):
    STUB = "stub"
    HTTP = "http"


@dataclass(frozen=True)
class AppSettings:
    data_dir: Path
    allow_test_fixtures: bool
    request_timeout_s: float
    runtime_mode: RuntimeMode = RuntimeMode.PRODUCTION
    llm_enabled: bool = False
    llm_provider: LlmProviderMode = LlmProviderMode.STUB
    llm_max_tokens: int = 600
    llm_timeout_s: float = 20.0
    llm_max_retries: int = 1
    llm_include_financial_amounts: bool = False
    llm_api_base: str | None = None
    llm_api_key_env: str = "HCNAV_LLM_API_KEY"
    llm_model: str = "gpt-4o-mini"
    llm_allowed_hosts: frozenset[str] = frozenset({"api.openai.com"})
    llm_max_response_bytes: int = 64_000
    llm_max_retry_after_s: float = 30.0
    hse_application_url: str = "https://www2.hse.ie/services/schemes-allowances/gp-visit-cards/gp-visit-cards/"
    llm_budgeted_context: bool = False
    llm_input_token_budget: int = 400
    llm_context_max_chunks: int = 5

    def __post_init__(self) -> None:
        if not isinstance(self.data_dir, Path):
            object.__setattr__(self, "data_dir", Path(self.data_dir))
        if self.runtime_mode == RuntimeMode.PRODUCTION and self.allow_test_fixtures:
            raise ValueError(
                "allow_test_fixtures cannot be enabled in production runtime mode; "
                "set HCNAV_RUNTIME_MODE=non_production_test"
            )

    @property
    def synthetic_artifacts_permitted(self) -> bool:
        return (
            self.runtime_mode == RuntimeMode.NON_PRODUCTION_TEST and self.allow_test_fixtures
        )

    @classmethod
    def from_env(cls) -> AppSettings:
        runtime = RuntimeMode(
            os.environ.get("HCNAV_RUNTIME_MODE", RuntimeMode.PRODUCTION.value)
        )
        allow_test = os.environ.get("HCNAV_ALLOW_TEST_FIXTURES", "false").lower() in {
            "1",
            "true",
            "yes",
        }
        return cls(
            data_dir=Path(os.environ.get("HCNAV_DATA_DIR", "data")),
            allow_test_fixtures=allow_test,
            request_timeout_s=float(os.environ.get("HCNAV_REQUEST_TIMEOUT_S", "30")),
            runtime_mode=runtime,
            llm_enabled=os.environ.get("HCNAV_LLM_ENABLED", "false").lower()
            in {"1", "true", "yes"},
            llm_provider=LlmProviderMode(
                os.environ.get("HCNAV_LLM_PROVIDER", LlmProviderMode.STUB.value)
            ),
            llm_max_tokens=int(os.environ.get("HCNAV_LLM_MAX_TOKENS", "600")),
            llm_timeout_s=float(os.environ.get("HCNAV_LLM_TIMEOUT_S", "20")),
            llm_max_retries=int(os.environ.get("HCNAV_LLM_MAX_RETRIES", "1")),
            llm_include_financial_amounts=os.environ.get(
                "HCNAV_LLM_INCLUDE_FINANCIAL_AMOUNTS", "false"
            ).lower()
            in {"1", "true", "yes"},
            llm_api_base=os.environ.get("HCNAV_LLM_API_BASE"),
            llm_api_key_env=os.environ.get("HCNAV_LLM_API_KEY_ENV", "HCNAV_LLM_API_KEY"),
            llm_model=os.environ.get("HCNAV_LLM_MODEL", "gpt-4o-mini"),
            llm_allowed_hosts=frozenset(
                h.strip()
                for h in os.environ.get(
                    "HCNAV_LLM_ALLOWED_HOSTS", "api.openai.com"
                ).split(",")
                if h.strip()
            ),
            llm_max_response_bytes=int(
                os.environ.get("HCNAV_LLM_MAX_RESPONSE_BYTES", "64000")
            ),
            llm_max_retry_after_s=float(
                os.environ.get("HCNAV_LLM_MAX_RETRY_AFTER_S", "30")
            ),
            llm_budgeted_context=(
                os.environ.get(
                    "HCNAV_LLM_BUDGETED_CONTEXT", "false"
                ).lower() in {"1", "true", "yes"}
            ),

            llm_input_token_budget=int(
                os.environ.get(
                    "HCNAV_LLM_INPUT_TOKEN_BUDGET", "400"
                )
            ),

            llm_context_max_chunks=int(
                os.environ.get(
                    "HCNAV_LLM_CONTEXT_MAX_CHUNKS", "5"
                )
            ),
        )


def production_settings() -> AppSettings:
    return AppSettings(
        data_dir=Path("data"),
        allow_test_fixtures=False,
        request_timeout_s=30.0,
        runtime_mode=RuntimeMode.PRODUCTION,
    )


def isolated_test_settings(data_dir: Path) -> AppSettings:
    """Explicit test/demo configuration — never default for production."""
    return AppSettings(
        data_dir=data_dir,
        allow_test_fixtures=True,
        request_timeout_s=30.0,
        runtime_mode=RuntimeMode.NON_PRODUCTION_TEST,
    )