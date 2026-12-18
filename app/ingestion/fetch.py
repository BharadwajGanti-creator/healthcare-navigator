"""Bounded HTTPS fetching with SSRF and redirect protections."""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

from app.ingestion import DEFAULT_MAX_BYTES, DEFAULT_MAX_REDIRECTS, DEFAULT_TIMEOUT_S


class FetchError(Exception):
    pass


@dataclass(frozen=True)
class FetchResult:
    url: str
    status_code: int
    content_type: str
    body: bytes
    truncated: bool


def _is_private_or_reserved_ip(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise FetchError(f"DNS resolution failed for host {host}") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            return True
    return False


def _validate_https_url(url: str, allowlist_hosts: set[str]) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise FetchError(f"only https URLs are permitted: {url}")
    if not parsed.hostname:
        raise FetchError(f"missing hostname: {url}")
    host = parsed.hostname.lower()
    if host not in allowlist_hosts:
        raise FetchError(f"host not in allowlist: {host}")
    if _is_private_or_reserved_ip(host):
        raise FetchError(f"refusing private/reserved destination: {host}")


def _content_type_matches(actual: str, expected_prefixes: list[str]) -> bool:
    base = actual.split(";")[0].strip().lower()
    return any(base == exp.lower() or base.startswith(exp.lower()) for exp in expected_prefixes)


def fetch_url(
    url: str,
    *,
    allowlist_hosts: set[str],
    expected_content_types: list[str],
    max_bytes: int = DEFAULT_MAX_BYTES,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    max_redirects: int = DEFAULT_MAX_REDIRECTS,
    client_factory: Callable[[], httpx.Client] | None = None,
) -> FetchResult:
    _validate_https_url(url, allowlist_hosts)

    def _make_client() -> httpx.Client:
        return httpx.Client(
            timeout=timeout_s,
            follow_redirects=False,
            verify=True,
        )

    client_factory = client_factory or _make_client
    current = url
    redirects = 0

    with client_factory() as client:
        while True:
            _validate_https_url(current, allowlist_hosts)
            try:
                response = client.get(current)
            except httpx.HTTPError as exc:
                raise FetchError(f"HTTP error for {current}: {exc}") from exc

            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("location")
                if not location:
                    raise FetchError(f"redirect without location from {current}")
                redirects += 1
                if redirects > max_redirects:
                    raise FetchError(f"too many redirects from {url}")
                parsed = urlparse(location)
                if not parsed.netloc:
                    base = urlparse(current)
                    current = f"{base.scheme}://{base.netloc}{location}"
                else:
                    current = location
                continue

            if response.status_code >= 400:
                raise FetchError(f"HTTP {response.status_code} for {current}")

            content_type = response.headers.get("content-type", "")
            if expected_content_types and not _content_type_matches(
                content_type, expected_content_types
            ):
                raise FetchError(
                    f"unexpected content-type {content_type!r} for {current}; "
                    f"expected {expected_content_types}"
                )

            body = b""
            truncated = False
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > max_bytes:
                    body = body[:max_bytes]
                    truncated = True
                    break

            return FetchResult(
                url=current,
                status_code=response.status_code,
                content_type=content_type,
                body=body,
                truncated=truncated,
            )

    raise FetchError("unreachable")
