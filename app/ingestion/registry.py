"""Load and validate the YAML source registry."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import yaml
from pydantic import BaseModel, HttpUrl, field_validator

from app.contracts.evidence import AuthorityTier


class SourceRegistryEntry(BaseModel):
    source_id: str
    canonical_url: HttpUrl
    expected_content_types: list[str]
    authority_tier: AuthorityTier
    url_verified_at: date | None = None
    effective_from: date | None = None

    @field_validator("expected_content_types")
    @classmethod
    def non_empty_types(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("expected_content_types must not be empty")
        return value


class SourceRegistry(BaseModel):
    scheme: Literal["gp_visit_card"]
    allowlist_hosts: list[str]
    sources: list[SourceRegistryEntry]

    @field_validator("allowlist_hosts")
    @classmethod
    def normalize_hosts(cls, hosts: list[str]) -> list[str]:
        return [h.strip().lower() for h in hosts]

    @field_validator("sources")
    @classmethod
    def unique_source_ids(cls, sources: list[SourceRegistryEntry]) -> list[SourceRegistryEntry]:
        ids = [s.source_id for s in sources]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate source_id in registry")
        return sources

    def host_allowed(self, url: str) -> bool:
        host = urlparse(url).hostname
        if not host:
            return False
        return host.lower() in set(self.allowlist_hosts)

    def get(self, source_id: str) -> SourceRegistryEntry | None:
        for entry in self.sources:
            if entry.source_id == source_id:
                return entry
        return None


def load_source_registry(path: Path | None = None) -> SourceRegistry:
    registry_path = path or Path(__file__).with_name("sources.yaml")
    data = yaml.safe_load(registry_path.read_text(encoding="utf-8"))
    registry = SourceRegistry.model_validate(data)
    for entry in registry.sources:
        if not registry.host_allowed(str(entry.canonical_url)):
            raise ValueError(f"registry URL host not in allowlist: {entry.source_id}")
    return registry
