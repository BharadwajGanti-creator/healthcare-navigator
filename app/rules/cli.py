"""Rule artifact review and approval CLI."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.contracts.corpus_approval import ApprovalTransitionError
from app.rules.approval import activate_rule_set, approve_artifact, reject_artifact, submit_pending
from app.rules.loader import load_active_rule_set
from app.rules.storage import load_artifact, pending_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="HealthCare Navigator — rule artifacts")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--data-dir", type=Path, default=Path("data"))
    sub = parser.add_subparsers(dest="command", required=True)

    review = sub.add_parser("review", parents=[common])
    review.add_argument("--artifact-id", required=True)

    approve = sub.add_parser("approve", parents=[common])
    approve.add_argument("--artifact-id", required=True)
    approve.add_argument("--reviewer-id", required=True)
    approve.add_argument("--confirm-approve", action="store_true")
    approve.add_argument("--allow-test-only", action="store_true")
    approve.add_argument("--fixture-label", default=None)

    reject = sub.add_parser("reject", parents=[common])
    reject.add_argument("--artifact-id", required=True)
    reject.add_argument("--reviewer-id", required=True)
    reject.add_argument("--confirm-reject", action="store_true")

    activate = sub.add_parser("activate", parents=[common])
    activate.add_argument("--corpus-release-id", required=True)
    activate.add_argument("--reviewer-id", required=True)
    activate.add_argument("--confirm-activate", action="store_true")
    activate.add_argument("--allow-test-only", action="store_true")

    load_cmd = sub.add_parser("load-check", parents=[common])
    load_cmd.add_argument("--allow-test-only", action="store_true")

    submit = sub.add_parser("submit-pending", parents=[common])
    submit.add_argument("--artifact-file", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "review":
            path = pending_path(args.data_dir, args.artifact_id)
            if not path.exists():
                print("not found in pending", file=sys.stderr)
                return 1
            art = load_artifact(path)
            print(art.model_dump_json(indent=2))
            return 0
        if args.command == "submit-pending":
            art = load_artifact(args.artifact_file)
            submit_pending(args.data_dir, art)
            print(f"submitted pending {art.artifact_id}")
            return 0
        if args.command == "approve":
            approve_artifact(
                args.data_dir,
                args.artifact_id,
                reviewer_id=args.reviewer_id,
                confirm_approve=args.confirm_approve,
                allow_test_only=args.allow_test_only,
                fixture_label=args.fixture_label,
            )
            print("approved")
            return 0
        if args.command == "reject":
            reject_artifact(
                args.data_dir,
                args.artifact_id,
                reviewer_id=args.reviewer_id,
                confirm_reject=args.confirm_reject,
            )
            print("rejected")
            return 0
        if args.command == "activate":
            activate_rule_set(
                args.data_dir,
                args.corpus_release_id,
                reviewer_id=args.reviewer_id,
                confirm_activate=args.confirm_activate,
                allow_test_only=args.allow_test_only,
            )
            print("activated")
            return 0
        if args.command == "load-check":
            bundle = load_active_rule_set(
                args.data_dir,
                allow_test_only=args.allow_test_only,
                assessment_date=__import__("datetime").date.today(),
            )
            print(f"loaded {len(bundle.artifacts)} artifacts")
            return 0
    except (ApprovalTransitionError, Exception) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
