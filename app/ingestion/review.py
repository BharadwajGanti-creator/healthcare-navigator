"""Human-review artifact generation — no automatic rule activation."""

from __future__ import annotations

from datetime import UTC, datetime

from app.contracts.evidence import ApprovalRecord, ApprovalStatus, SourceSnapshot
from app.contracts.ingestion_artifacts import (
    HumanReviewPacket,
    ProposedRuleCandidate,
)
from app.ingestion.chunking import stable_chunk_id
from app.ingestion.parse import ParsedDocument, contains_currency_tokens


def build_proposed_rule_candidates(
    *,
    parsed: ParsedDocument,
    source_id: str,
    corpus_release_id: str,
    content_sha256: str,
) -> list[ProposedRuleCandidate]:
    """
    Flag sections that may contain policy numerics for human review only.
    Does not populate production rate tables.
    """
    pending = ApprovalRecord(status=ApprovalStatus.PENDING)
    candidates: list[ProposedRuleCandidate] = []
    for index, section in enumerate(parsed.sections):
        if not contains_currency_tokens(section.text) and "threshold" not in section.text.lower():
            continue
        candidate_id = stable_chunk_id(
            source_id=source_id,
            content_sha256=content_sha256,
            section_index=index,
            heading_path=[*section.heading_path, "candidate"],
        )
        candidates.append(
            ProposedRuleCandidate(
                candidate_id=candidate_id,
                source_id=source_id,
                corpus_release_id=corpus_release_id,
                heading_path=section.heading_path,
                excerpt_preview=section.text[:500],
                contains_currency_tokens=contains_currency_tokens(section.text),
                approval=pending,
            )
        )
    return candidates


def build_review_packet(
    *,
    corpus_release_id: str,
    snapshots: list[SourceSnapshot],
    parse_issues: list,
    proposed_candidates: list[ProposedRuleCandidate],
    discrepancies: list[str] | None = None,
) -> HumanReviewPacket:
    return HumanReviewPacket(
        corpus_release_id=corpus_release_id,
        generated_at=datetime.now(UTC),
        scheme="gp_visit_card",
        snapshots=snapshots,
        parse_issues=parse_issues,
        proposed_rule_candidates=proposed_candidates,
        discrepancies=discrepancies or [],
        approval=ApprovalRecord(status=ApprovalStatus.PENDING),
    )


def render_review_markdown(packet: HumanReviewPacket) -> str:
    lines = [
        f"# Ingestion review — {packet.corpus_release_id}",
        "",
        f"Generated: {packet.generated_at.isoformat()}",
        f"Release approval: **{packet.approval.status.value}** (not active for reasoning)",
        "",
        "## Sources",
    ]
    for snap in packet.snapshots:
        lines.append(
            f"- `{snap.source_id}` sha256=`{snap.content_sha256[:12]}…` "
            f"tier={snap.authority_tier.value} snap_approval={snap.approval.status.value}"
        )
    if packet.parse_issues:
        lines.extend(["", "## Parse issues"])
        for issue in packet.parse_issues:
            lines.append(f"- [{issue.severity.value}] {issue.source_id}: {issue.message}")
    if packet.proposed_rule_candidates:
        lines.extend(["", "## Proposed rule candidates (pending human review)"])
        for cand in packet.proposed_rule_candidates:
            lines.append(
                f"- `{cand.candidate_id}` from `{cand.source_id}` "
                f"currency_tokens={cand.contains_currency_tokens}"
            )
    if packet.discrepancies:
        lines.extend(["", "## Discrepancies"])
        for item in packet.discrepancies:
            lines.append(f"- {item}")
    lines.extend(
        [
            "",
            "## Operator action",
            "Approve or reject only after manual verification against HSE primary sources.",
        ]
    )
    return "\n".join(lines)
