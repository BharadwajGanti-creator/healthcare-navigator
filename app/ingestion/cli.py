"""CLI for ingestion jobs."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from uuid import uuid4

from app.contracts.ingestion import IngestionJobRequest
from app.ingestion.pipeline import IngestionOptions, run_ingestion


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="HealthCare Navigator — document ingestion")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data"),
        help="Corpus storage root (default: ./data)",
    )
    parser.add_argument("--registry", type=Path, default=None, help="Override sources.yaml path")
    parser.add_argument(
        "--fixture-dir", type=Path, default=None, help="Local fixtures (no network)"
    )
    parser.add_argument("--dry-run", action="store_true", help="Validate registry only")
    parser.add_argument(
        "--live-fetch",
        action="store_true",
        help="Fetch from registry URLs (HTTPS allowlist enforced)",
    )
    parser.add_argument("--force-refresh", action="store_true", help="Ignore prior content hashes")
    parser.add_argument("--source-id", action="append", dest="source_ids")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.dry_run and not args.fixture_dir and not args.live_fetch:
        print(
            "Refusing to run: specify --fixture-dir and/or --live-fetch, or use --dry-run",
            file=sys.stderr,
        )
        return 2

    job = IngestionJobRequest(
        job_id=uuid4(),
        force_refresh=args.force_refresh,
        source_ids=args.source_ids,
    )
    options = IngestionOptions(
        data_dir=args.data_dir,
        registry_path=args.registry,
        fixture_dir=args.fixture_dir,
        dry_run=args.dry_run,
        live_fetch=args.live_fetch,
    )
    result = run_ingestion(job, options)
    print(
        f"success={result.success} release={result.corpus_release_id} "
        f"snapshots={len(result.snapshots)}"
    )
    for error in result.errors:
        print(f"error [{error.code}]: {error.message}", file=sys.stderr)
    return 0 if result.success else 1


if __name__ == "__main__":
    raise SystemExit(main())
