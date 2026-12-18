"""Optional OpenAI-compatible HTTP provider — opt-in, hardened transport."""

from __future__ import annotations

import json
import os
import time
from typing import Any

import httpx

from app.contracts.llm_explanation import LLMExplanationOutput
from app.llm.http_retry import (
    is_transient_http_error,
    parse_retry_after_seconds,
    read_bounded_response_bytes,
)
from app.llm.http_security import HttpSecurityError, validate_llm_api_base
from app.llm.protocol import ExplanationLLMClient, ExplanationRequest

DEFAULT_MAX_RESPONSE_BYTES = 64_000
DEFAULT_MAX_RETRY_AFTER_S = 30.0


class HttpExplanationClient(ExplanationLLMClient):
    def __init__(
        self,
        *,
        api_base: str,
        api_key: str,
        model: str,
        max_retries: int = 1,
        allowed_hosts: frozenset[str],
        max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
        timeout_s: float = 20.0,
        max_retry_after_s: float = DEFAULT_MAX_RETRY_AFTER_S,
    ) -> None:
        self._api_base = validate_llm_api_base(api_base, allowed_hosts=allowed_hosts)
        self._api_key = api_key
        self._model = model
        self._max_retries = max(0, min(max_retries, 2))
        self._max_response_bytes = max_response_bytes
        self._timeout_s = timeout_s
        self._max_retry_after_s = max_retry_after_s

    @classmethod
    def from_env(
        cls,
        *,
        api_base: str | None,
        api_key_env: str,
        model: str,
        max_retries: int,
        allowed_hosts: frozenset[str],
        max_response_bytes: int,
        timeout_s: float,
        max_retry_after_s: float = DEFAULT_MAX_RETRY_AFTER_S,
    ):
        key = os.environ.get(api_key_env)
        if not api_base or not key:
            raise RuntimeError("LLM HTTP provider requires api base and API key env var")
        return cls(
            api_base=api_base,
            api_key=key,
            model=model,
            max_retries=max_retries,
            allowed_hosts=allowed_hosts,
            max_response_bytes=max_response_bytes,
            timeout_s=timeout_s,
            max_retry_after_s=max_retry_after_s,
        )

    def explain(self, request: ExplanationRequest) -> LLMExplanationOutput:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
            "max_tokens": request.max_tokens,
            "response_format": {"type": "json_object"},
        }
        url = f"{self._api_base}/chat/completions"
        last_err: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                with httpx.Client(
                    timeout=min(request.timeout_s, self._timeout_s),
                    follow_redirects=False,
                ) as client:
                    resp = client.post(
                        url,
                        headers={"Authorization": f"Bearer {self._api_key}"},
                        json=payload,
                    )
                    if resp.is_error:
                        resp.raise_for_status()
                    raw = read_bounded_response_bytes(resp, self._max_response_bytes)
                content = json.loads(raw)["choices"][0]["message"]["content"]
                data = json.loads(content)
                return LLMExplanationOutput.model_validate(data)
            except HttpSecurityError:
                raise
            except Exception as exc:
                last_err = exc
                if attempt >= self._max_retries or not is_transient_http_error(exc):
                    break
                delay_s = 0.0
                if isinstance(exc, httpx.HTTPStatusError):
                    parsed = parse_retry_after_seconds(
                        exc.response, max_retry_after_s=self._max_retry_after_s
                    )
                    if parsed is not None:
                        delay_s = parsed
                if delay_s > 0:
                    time.sleep(delay_s)
        raise RuntimeError("LLM HTTP explain failed") from last_err