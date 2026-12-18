"""Construct LLM client from settings."""

from __future__ import annotations

from app.llm.http_provider import HttpExplanationClient
from app.llm.protocol import ExplanationLLMClient
from app.llm.stub import StubExplanationClient
from app.settings import AppSettings, LlmProviderMode


def build_explanation_client(settings: AppSettings) -> ExplanationLLMClient:
    if not settings.llm_enabled:
        return StubExplanationClient()
    if settings.llm_provider == LlmProviderMode.HTTP:
        return HttpExplanationClient.from_env(
            api_base=settings.llm_api_base,
            api_key_env=settings.llm_api_key_env,
            model=settings.llm_model,
            max_retries=settings.llm_max_retries,
            allowed_hosts=settings.llm_allowed_hosts,
            max_response_bytes=settings.llm_max_response_bytes,
            timeout_s=settings.llm_timeout_s,
            max_retry_after_s=settings.llm_max_retry_after_s,
        )
    return StubExplanationClient()