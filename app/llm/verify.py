"""Verify LLM explanation claims — conservative grounding, abstain on weak support."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.contracts.evidence import EvidencePack
from app.contracts.llm_explanation import LLMExplanationOutput
from app.contracts.reasoning import ReasoningOutcome

_AMOUNT_RE = re.compile(r"€\s*\d+[\d.,]*|\d+\.\d{2}\s*eur", re.I)
_SUBSTANTIVE_SUMMARY_RE = re.compile(
    r"\b(eligible|ineligible|income|threshold|means|residen|depend|carer)\b", re.I
)


@dataclass
class VerificationIssue:
    code: str
    message: str


@dataclass
class VerificationResult:
    ok: bool
    issues: list[VerificationIssue] = field(default_factory=list)
    claims_total: int = 0
    claims_supported: int = 0
    claims_unsupported: int = 0
    supported_claim_texts: list[str] = field(default_factory=list)

    @property
    def unsupported_claim_rate(self) -> float:
        if self.claims_total == 0:
            return 0.0
        return self.claims_unsupported / self.claims_total


def verify_explanation(
    *,
    output: LLMExplanationOutput,
    reasoning: ReasoningOutcome,
    evidence: EvidencePack | None,
    require_substantive_claims: bool = True,
) -> VerificationResult:
    issues: list[VerificationIssue] = []
    supported = 0
    unsupported = 0
    supported_texts: list[str] = []
    total = len(output.claims)

    if output.outcome_class != reasoning.outcome_class.value:
        issues.append(
            VerificationIssue(
                code="outcome_mismatch",
                message="LLM outcome_class differs from deterministic reasoning",
            )
        )
    if output.rule_track != str(reasoning.rule_track):
        issues.append(
            VerificationIssue(
                code="track_mismatch",
                message="LLM rule_track differs from reasoning",
            )
        )

    if require_substantive_claims and total == 0:
        issues.append(
            VerificationIssue(
                code="empty_claims_required",
                message="substantive explanation requires at least one verified claim",
            )
        )

    chunk_map = {c.chunk_id: c for c in (evidence.chunks if evidence else [])}
    for claim in output.claims:
        claim_ok = True
        if not claim.chunk_ids:
            issues.append(
                VerificationIssue(code="missing_chunk_ids", message="claim must cite evidence")
            )
            claim_ok = False
        for cid in claim.chunk_ids:
            if cid not in chunk_map:
                issues.append(
                    VerificationIssue(
                        code="fabricated_citation",
                        message=f"chunk_id not in retrieved evidence: {cid}",
                    )
                )
                claim_ok = False
                continue
            span = chunk_map[cid].text or ""
            ground = assess_claim_grounding(claim.text, span)
            if not ground.supported:
                issues.append(
                    VerificationIssue(
                        code=ground.failure_code or "unsupported_claim",
                        message=f"claim not reliably grounded in chunk {cid}",
                    )
                )
                claim_ok = False
        if _AMOUNT_RE.search(claim.text):
            issues.append(
                VerificationIssue(
                    code="numeric_invention",
                    message="claim contains currency amounts not verified here",
                )
            )
            claim_ok = False
        if claim_ok and claim.chunk_ids:
            supported += 1
            supported_texts.append(claim.text.strip())
        elif claim.chunk_ids:
            unsupported += 1

    for url in ("http://", "https://", "www."):
        if url in output.summary.lower():
            issues.append(
                VerificationIssue(code="invented_url", message="summary must not include URLs")
            )
            break

    if _summary_needs_claims(output.summary) and not supported_texts:
        issues.append(
            VerificationIssue(
                code="unsupported_summary",
                message="summary contains substantive eligibility content without verified claims",
            )
        )

    if total > 0 and unsupported > 0:
        issues.append(
            VerificationIssue(
                code="partial_unsupported",
                message=f"{unsupported}/{total} claims could not be verified",
            )
        )

    ok = not issues and (not require_substantive_claims or supported > 0)
    return VerificationResult(
        ok=ok,
        issues=issues,
        claims_total=total,
        claims_supported=supported,
        claims_unsupported=unsupported,
        supported_claim_texts=supported_texts,
    )


def _summary_needs_claims(summary: str) -> bool:
    stripped = summary.strip()
    if len(stripped) < 20:
        return False
    return bool(_SUBSTANTIVE_SUMMARY_RE.search(stripped))


@dataclass(frozen=True)
class GroundingAssessment:
    supported: bool
    failure_code: str | None = None


def assess_claim_grounding(claim_text: str, span: str) -> GroundingAssessment:
    """
    Conservative phrase-overlap check — not semantic entailment; abstains when uncertain.
    """
    if not claim_text.strip() or not span.strip():
        return GroundingAssessment(supported=False, failure_code="empty_span")

    phrase = _longest_claim_phrase(claim_text)
    if not phrase:
        return GroundingAssessment(supported=False, failure_code="no_verifiable_phrase")

    span_norm = _normalize(span)
    phrase_norm = _normalize(phrase)
    if phrase_norm not in span_norm:
        return GroundingAssessment(supported=False, failure_code="phrase_absent")

    if _negation_mismatch(claim_text, span):
        return GroundingAssessment(supported=False, failure_code="negation_mismatch")

    return GroundingAssessment(supported=True)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def _longest_claim_phrase(claim_text: str) -> str | None:
    words = [
        w
        for w in re.findall(r"[a-zA-Z']+", claim_text.lower())
        if w not in _STOPWORDS and len(w) > 2
    ]
    if len(words) < 3:
        return None
    for length in range(min(8, len(words)), 2, -1):
        for i in range(0, len(words) - length + 1):
            return " ".join(words[i : i + length])
    return None


def _negation_mismatch(claim_text: str, span: str) -> bool:
    claim_l = claim_text.lower()
    span_l = span.lower()
    claim_neg = " not " in f" {claim_l} " or " ineligible" in claim_l
    span_neg = " not " in f" {span_l} " or " ineligible" in span_l
    if claim_neg != span_neg and ("eligible" in claim_l or "ineligible" in claim_l):
        return True
    return False


_STOPWORDS = frozenset(
    {
        "this",
        "that",
        "with",
        "from",
        "your",
        "their",
        "only",
        "indicative",
        "confirm",
        "the",
        "and",
        "for",
    }
)