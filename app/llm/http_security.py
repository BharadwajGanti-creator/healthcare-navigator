"""HTTPS and host allowlist guards for external LLM HTTP calls."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlparse


class HttpSecurityError(ValueError):
    pass


def validate_llm_api_base(api_base: str, *, allowed_hosts: frozenset[str]) -> str:
    parsed = urlparse(api_base.strip())
    if parsed.scheme != "https":
        raise HttpSecurityError("LLM API base must use HTTPS")
    if not parsed.netloc:
        raise HttpSecurityError("LLM API base host missing")
    host = parsed.hostname
    if not host:
        raise HttpSecurityError("LLM API base hostname missing")
    if _is_private_or_reserved(host):
        raise HttpSecurityError("LLM API host must not be private or link-local")
    if host not in allowed_hosts:
        raise HttpSecurityError(f"LLM API host not in allowlist: {host}")
    path = parsed.path.rstrip("/")
    return f"https://{parsed.netloc}{path}"


def _is_private_or_reserved(host: str) -> bool:
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        if host.lower() in {"localhost", "metadata.google.internal"}:
            return True
        return False
    return not ip.is_global