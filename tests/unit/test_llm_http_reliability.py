"""Offline HTTP client reliability — bounded reads and transient retries."""

from __future__ import annotations

import httpx
import pytest
from app.llm.http_provider import HttpExplanationClient
from app.llm.http_retry import is_transient_http_error, parse_retry_after_seconds
from app.llm.protocol import ExplanationRequest


def test_is_transient_only_selected_errors():
    assert is_transient_http_error(httpx.ReadTimeout("t"))
    resp = httpx.Response(429, request=httpx.Request("POST", "https://api.openai.com/v1/x"))
    assert is_transient_http_error(httpx.HTTPStatusError("r", request=resp.request, response=resp))
    resp400 = httpx.Response(400, request=resp.request)
    assert not is_transient_http_error(
        httpx.HTTPStatusError("bad", request=resp400.request, response=resp400)
    )


def test_retry_after_capped():
    resp = httpx.Response(
        429,
        headers={"Retry-After": "120"},
        request=httpx.Request("POST", "https://api.openai.com/v1/x"),
    )
    assert parse_retry_after_seconds(resp, max_retry_after_s=30.0) == 30.0


def test_oversized_streaming_response_rejected(monkeypatch):
    client = HttpExplanationClient(
        api_base="https://api.openai.com/v1",
        api_key="k",
        model="m",
        max_retries=0,
        allowed_hosts=frozenset({"api.openai.com"}),
        max_response_bytes=32,
        timeout_s=5.0,
    )

    class FakeResp:
        status_code = 200
        def raise_for_status(self):
            return None

        def iter_bytes(self):
            yield b"x" * 40

    def fake_post(*args, **kwargs):
        return FakeResp()

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    with pytest.raises(RuntimeError, match="LLM HTTP explain failed"):
        client.explain(
            ExplanationRequest(system_prompt="s", user_prompt="u", max_tokens=10, timeout_s=1.0)
        )