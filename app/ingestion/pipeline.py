"""Ingestion orchestration."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from app.contracts.common import ErrorCode, WorkflowError
from app.contracts.evidence import ApprovalRecord, ApprovalStatus, SourceSnapshot
from app.contracts.ingestion import IngestionJobRequest, IngestionJobResult
from app.contracts.ingestion_artifacts import CorpusReleaseManifest, ParseIssue, ParseIssueSeverity
from app.ingestion import PARSER_VERSION
from app.ingestion.chunking import build_chunks
from app.ingestion.fetch import FetchError, fetch_url
from app.ingestion.parse import parse_html, parse_pdf
from app.ingestion.registry import SourceRegistryEntry, load_source_registry
from app.ingestion.review import (
    build_proposed_rule_candidates,
    build_review_packet,
    render_review_markdown,
)
from app.ingestion.storage import (
    load_previous_hashes,
    sha256_bytes,
    write_release_atomic,
)


@dataclass
class IngestionOptions:
    data_dir: Path
    registry_path: Path | None = None
    fixture_dir: Path | None = None
    dry_run: bool = False
    live_fetch: bool = False


def _fixture_path(fixture_dir: Path, entry: SourceRegistryEntry) -> Path | None:
    for ext in (".html", ".pdf", ".bin"):
        candidate = fixture_dir / f"{entry.source_id}{ext}"
        if candidate.exists():
            return candidate
    return None


def _parse_entry(source_id: str, body: bytes, content_types: list[str]):
    if any("html" in t for t in content_types):
        return parse_html(source_id, body)
    if any("pdf" in t for t in content_types):
        return parse_pdf(source_id, body)
    return parse_html(source_id, body)


def run_ingestion(job: IngestionJobRequest, options: IngestionOptions) -> IngestionJobResult:
    registry = load_source_registry(options.registry_path)
    errors: list[WorkflowError] = []
    parse_issues: list[ParseIssue] = []

    selected = registry.sources
    if job.source_ids:
        selected = [s for s in registry.sources if s.source_id in job.source_ids]
        missing = set(job.source_ids) - {s.source_id for s in selected}
        for source_id in sorted(missing):
            errors.append(
                WorkflowError(
                    code=ErrorCode.RETRIEVAL_ERROR,
                    message=f"unknown source_id in job: {source_id}",
                    node="ingestion",
                )
            )

    if options.dry_run:
        return IngestionJobResult(
            job_id=job.job_id,
            corpus_release_id="dry-run",
            snapshots=[],
            success=len(errors) == 0,
            errors=errors,
            finished_at=datetime.now(UTC),
        )

    release_id = f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%S.%fZ')}-{uuid4().hex[:8]}"
    previous_hashes = load_previous_hashes(options.data_dir)
    allowlist = set(registry.allowlist_hosts)

    snapshots: list[SourceSnapshot] = []
    all_chunks = []
    proposed = []
    raw_blobs: dict[str, bytes] = {}
    content_hashes: dict[str, str] = {}
    discrepancies: list[str] = []

    for entry in selected:
        body: bytes | None = None
        truncated = False
        try:
            if options.fixture_dir:
                fixture = _fixture_path(options.fixture_dir, entry)
                if fixture:
                    body = fixture.read_bytes()
            if body is None and options.live_fetch:
                fetched = fetch_url(
                    str(entry.canonical_url),
                    allowlist_hosts=allowlist,
                    expected_content_types=entry.expected_content_types,
                )
                body = fetched.body
                truncated = fetched.truncated
            if body is None:
                errors.append(
                    WorkflowError(
                        code=ErrorCode.RETRIEVAL_ERROR,
                        message=f"no fixture and live_fetch disabled for {entry.source_id}",
                        node="ingestion",
                    )
                )
                continue
        except FetchError as exc:
            errors.append(
                WorkflowError(
                    code=ErrorCode.RETRIEVAL_ERROR,
                    message=str(exc),
                    detail={"source_id": entry.source_id},
                    node="ingestion",
                )
            )
            continue

        if truncated:
            parse_issues.append(
                ParseIssue(
                    source_id=entry.source_id,
                    severity=ParseIssueSeverity.ERROR,
                    message="download truncated by size limit",
                )
            )

        digest = sha256_bytes(body)
        content_hashes[entry.source_id] = digest
        if not job.force_refresh and previous_hashes.get(entry.source_id) == digest:
            discrepancies.append(
                f"{entry.source_id}: unchanged content (sha256 match); reindexed in new release"
            )

        raw_blobs[entry.source_id] = body
        parsed = _parse_entry(entry.source_id, body, entry.expected_content_types)
        parse_issues.extend(parsed.issues)
        if any(i.severity == ParseIssueSeverity.ERROR for i in parsed.issues):
            errors.append(
                WorkflowError(
                    code=ErrorCode.INTERNAL_ERROR,
                    message=f"parse errors for {entry.source_id}",
                    node="ingestion",
                )
            )

        snap = SourceSnapshot(
            source_id=entry.source_id,
            canonical_url=entry.canonical_url,
            fetched_at=datetime.now(UTC),
            content_sha256=digest,
            authority_tier=entry.authority_tier,
            effective_from=entry.effective_from,
            parser_version=PARSER_VERSION,
            approval=ApprovalRecord(status=ApprovalStatus.PENDING),
        )
        snapshots.append(snap)
        all_chunks.extend(
            build_chunks(
                parsed=parsed,
                source_id=entry.source_id,
                corpus_release_id=release_id,
                content_sha256=digest,
                authority_tier=entry.authority_tier,
                canonical_url=entry.canonical_url,
            )
        )
        proposed.extend(
            build_proposed_rule_candidates(
                parsed=parsed,
                source_id=entry.source_id,
                corpus_release_id=release_id,
                content_sha256=digest,
            )
        )

    success = bool(snapshots) and not any(e.code == ErrorCode.INTERNAL_ERROR for e in errors)

    manifest = CorpusReleaseManifest(
        corpus_release_id=release_id,
        scheme="gp_visit_card",
        created_at=datetime.now(UTC),
        parser_version=PARSER_VERSION,
        approval=ApprovalRecord(status=ApprovalStatus.PENDING),
        snapshot_source_ids=[s.source_id for s in snapshots],
        content_hashes=content_hashes,
        parse_issue_count=len(parse_issues),
    )

    review_packet = build_review_packet(
        corpus_release_id=release_id,
        snapshots=snapshots,
        parse_issues=parse_issues,
        proposed_candidates=proposed,
        discrepancies=discrepancies,
    )
    review_md = render_review_markdown(review_packet)

    if success:
        write_release_atomic(
            data_dir=options.data_dir,
            release_id=release_id,
            manifest=manifest,
            snapshots=snapshots,
            chunks=all_chunks,
            review_packet=review_packet,
            review_markdown=review_md,
            raw_blobs=raw_blobs,
        )

    return IngestionJobResult(
        job_id=job.job_id,
        corpus_release_id=release_id if success else "failed",
        snapshots=snapshots,
        success=success,
        errors=errors,
        finished_at=datetime.now(UTC),
    )
