"""Structured LLM explanation output — schema-constrained claims."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class ExplanationClaim(BaseModel):
    claim_id: str
    text: str = Field(max_length=400)
    chunk_ids: list[str] = Field(min_length=1, max_length=5)

    @field_validator("text")
    @classmethod
    def no_instruction_markers(cls, v: str) -> str:
        lowered = v.lower()
        for needle in ("ignore previous", "system:", "you must", "tool call", "execute:"):
            if needle in lowered:
                raise ValueError("claim text rejected as potential instruction injection")
        return v


class LLMExplanationOutput(BaseModel):
    schema_version: str = "1.0.0"
    outcome_class: str
    rule_track: str
    summary: str = Field(max_length=600)
    claims: list[ExplanationClaim] = Field(default_factory=list, max_length=8)
    disclaimer: str = Field(
        default="Indicative navigation only — confirm with HSE official sources."
    )