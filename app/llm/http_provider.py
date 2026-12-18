"""Optional OpenAI-compatible HTTP provider — opt-in, hardened transport."""

from __future__ import annotations

import json
import os
from typing import Any

import httpx

from app.contracts.llm_explanation import LLMExplanationOutput
from app.llm.http_security import HttpSecurityError, validate_llm_api_base
from app.llm.protocol import ExplanationLLMClient, ExplanationRequest

DEFAULT_MAX_RESPONSE_BYTES = 64_000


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
    ) -> None:
        self._api_base = validate_llm_api_base(api_base, allowed_hosts=allowed_hosts)
        self._api_key = api_key
        self._model = model
        self._max_retries = max(0, min(max_retries, 2))
        self._max_response_bytes = max_response_bytes
        self._timeout_s = timeout_s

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
                resp.raise_for_status()
                raw = resp.content
                if len(raw) > self._max_response_bytes:
                    raise ValueError("LLM response exceeds size limit")
                content = json.loads(raw)["choices"][0]["message"]["content"]
                data = json.loads(content)
                return LLMExplanationOutput.model_validate(data)
            except HttpSecurityError:
                raise
            except Exception as exc:
                last_err = exc
                if attempt >= self._max_retries:
                    break
        raise RuntimeError("LLM HTTP explain failed") from last_err