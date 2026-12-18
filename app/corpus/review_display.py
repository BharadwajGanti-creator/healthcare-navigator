"""Human-readable corpus review output."""

from __future__ import annotations

from pathlib import Path

from app.corpus.releases import load_chunks, load_review_packet, load_snapshots


def format_review_report(data_dir: Path, release_id: str) -> str:
    review = load_review_packet(data_dir, release_id)
    snapshots = load_snapshots(data_dir, release_id)
    chunks = load_chunks(data_dir, release_id)

    lines = [
        f"# Corpus review — {release_id}",
        "",
        f"Release approval: {review.approval.status.value}",
        f"Generated: {review.generated_at.isoformat()}",
        "",
        "## Sources",
    ]
    for snap in snapshots:
        eff = snap.effective_from.isoformat() if snap.effective_from else "UNKNOWN"
        lines.append(
            f"- {snap.source_id}\n"
            f"  url: {snap.canonical_url}\n"
            f"  sha256: {snap.content_sha256}\n"
            f"  snapshot_approval: {snap.approval.status.value}\n"
            f"  effective_from: {eff} (not inferred from fetched_at)"
        )

    if review.parse_issues:
        lines.extend(["", "## Parse issues"])
        for issue in review.parse_issues:
            lines.append(f"- [{issue.severity.value}] {issue.source_id}: {issue.message}")

    lines.extend(["", f"## Chunks ({len(chunks)} total, first 5 shown)"])
    for chunk in chunks[:5]:
        heading = " > ".join(chunk.heading_path) or "(no heading)"
        lines.append(
            f"- {chunk.chunk_id[:12]}… source={chunk.source_id} page={chunk.page_number} "
            f"heading={heading}\n  preview: {chunk.text[:120]}…"
        )

    if review.proposed_rule_candidates:
        lines.extend(["", "## Proposed rule candidates (NOT approved with corpus)"])
        for cand in review.proposed_rule_candidates:
            lines.append(
                f"- {cand.candidate_id} source={cand.source_id} "
                f"approval={cand.approval.status.value} currency={cand.contains_currency_tokens}"
            )

    lines.extend(
        [
            "",
            "## Approval scope reminder",
            "- Corpus approval authorises retrieval snapshots only.",
            "- Structured eligibility rules require separate future approval.",
        ]
    )
    return "\n".join(lines)
