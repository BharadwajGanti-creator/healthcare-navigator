from unittest.mock import MagicMock

import httpx
import pytest
from app.ingestion.fetch import FetchError, fetch_url


def test_rejects_non_allowlisted_host():
    with pytest.raises(FetchError, match="allowlist"):
        fetch_url(
            "https://evil.example/test",
            allowlist_hosts={"www2.hse.ie"},
            expected_content_types=["text/html"],
        )


def test_rejects_http_scheme():
    with pytest.raises(FetchError, match="https"):
        fetch_url(
            "http://www2.hse.ie/test",
            allowlist_hosts={"www2.hse.ie"},
            expected_content_types=["text/html"],
        )


def test_rejects_unsafe_redirect_target():
    calls: list[str] = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url: str):
            calls.append(url)
            if url.startswith("https://www2.hse.ie"):
                return httpx.Response(
                    302,
                    headers={"location": "https://evil.example/pwned"},
                    request=httpx.Request("GET", url),
                )
            return httpx.Response(200, request=httpx.Request("GET", url), content=b"<html></html>")

    with pytest.raises(FetchError, match="allowlist"):
        fetch_url(
            "https://www2.hse.ie/start",
            allowlist_hosts={"www2.hse.ie"},
            expected_content_types=["text/html"],
            client_factory=lambda: FakeClient(),
        )


def test_truncates_large_body():
    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url: str):
            response = httpx.Response(
                200,
                headers={"content-type": "text/html"},
                request=httpx.Request("GET", url),
            )
            response._content = b"x" * 20
            response.iter_bytes = MagicMock(return_value=[b"x" * 20])  # type: ignore[method-assign]
            return response

    result = fetch_url(
        "https://www2.hse.ie/page",
        allowlist_hosts={"www2.hse.ie"},
        expected_content_types=["text/html"],
        max_bytes=10,
        client_factory=lambda: FakeClient(),
    )
    assert result.truncated
    assert len(result.body) == 10


def test_content_type_mismatch_raises():
    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url: str):
            return httpx.Response(
                200,
                headers={"content-type": "application/pdf"},
                content=b"%PDF",
                request=httpx.Request("GET", url),
            )

    with pytest.raises(FetchError, match="content-type"):
        fetch_url(
            "https://www2.hse.ie/page",
            allowlist_hosts={"www2.hse.ie"},
            expected_content_types=["text/html"],
            client_factory=lambda: FakeClient(),
        )
