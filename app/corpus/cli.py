"""Corpus review and approval CLI."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.contracts.corpus_approval import ApprovalTransitionError
from app.corpus.activation import activate_release, load_active_pointer, rollback_active
from app.corpus.approval import approve_release, reject_release
from app.corpus.review_display import format_review_report
from app.ingestion.storage import latest_pointer, release_dir


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="HealthCare Navigator — corpus review & approval")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--data-dir", type=Path, default=Path("data"))
    sub = parser.add_subparsers(dest="command", required=True)

    review = sub.add_parser("review", parents=[common], help="Display release review report")
    review.add_argument("--release-id", required=True)

    approve = sub.add_parser(
        "approve", parents=[common], help="Approve corpus for retrieval (human confirmed)"
    )
    approve.add_argument("--release-id", required=True)
    approve.add_argument("--reviewer-id", required=True)
    approve.add_argument("--confirm-approve", action="store_true")
    approve.add_argument("--notes", default=None)
    approve.add_argument(
        "--fixture-label",
        default=None,
        help="Required label for synthetic test corpus only",
    )

    reject = sub.add_parser("reject", parents=[common], help="Reject corpus release")
    reject.add_argument("--release-id", required=True)
    reject.add_argument("--reviewer-id", required=True)
    reject.add_argument("--confirm-reject", action="store_true")
    reject.add_argument("--notes", default=None)

    activate = sub.add_parser(
        "activate", parents=[common], help="Set active approved release for retrieval"
    )
    activate.add_argument("--release-id", required=True)
    activate.add_argument("--performed-by", required=True)
    activate.add_argument("--confirm-activate", action="store_true")
    activate.add_argument("--fixture-label", default=None)

    rollback = sub.add_parser("rollback", parents=[common], help="Roll back active corpus pointer")
    rollback.add_argument("--to-release-id", default=None)
    rollback.add_argument("--performed-by", required=True)
    rollback.add_argument("--confirm-rollback", action="store_true")

    sub.add_parser("status", parents=[common], help="Show latest ingested and active corpus")
    return parser


def _resolve_release(data_dir: Path, release_id: str | None) -> str:
    if release_id:
        return release_id
    pointer = latest_pointer(data_dir)
    if not pointer.exists():
        raise SystemExit("no release-id and no latest_release.json")
    from app.ingestion.storage import LatestReleasePointer

    return LatestReleasePointer.model_validate_json(pointer.read_text()).corpus_release_id


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "review":
            rid = args.release_id
            if not release_dir(args.data_dir, rid).exists():
                print(f"release not found: {rid}", file=sys.stderr)
                return 1
            print(format_review_report(args.data_dir, rid))
            return 0

        if args.command == "approve":
            approve_release(
                args.data_dir,
                args.release_id,
                reviewer_id=args.reviewer_id,
                confirm_approve=args.confirm_approve,
                reviewer_notes=args.notes,
                fixture_label=args.fixture_label,
            )
            print(f"approved release {args.release_id}")
            return 0

        if args.command == "reject":
            reject_release(
                args.data_dir,
                args.release_id,
                reviewer_id=args.reviewer_id,
                confirm_reject=args.confirm_reject,
                reviewer_notes=args.notes,
            )
            print(f"rejected release {args.release_id}")
            return 0

        if args.command == "activate":
            activate_release(
                args.data_dir,
                args.release_id,
                performed_by=args.performed_by,
                confirm_activate=args.confirm_activate,
                fixture_label=args.fixture_label,
            )
            print(f"activated {args.release_id}")
            return 0

        if args.command == "rollback":
            rollback_active(
                args.data_dir,
                to_release_id=args.to_release_id,
                performed_by=args.performed_by,
                confirm_rollback=args.confirm_rollback,
            )
            print("rollback complete")
            return 0

        if args.command == "status":
            active = load_active_pointer(args.data_dir)
            latest = latest_pointer(args.data_dir)
            print(f"active: {active.corpus_release_id if active else None}")
            if latest.exists():
                print(f"latest_ingested: {latest.read_text(encoding='utf-8')[:120]}…")
            return 0
    except ApprovalTransitionError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
