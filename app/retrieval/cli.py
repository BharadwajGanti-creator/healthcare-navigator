"""FTS index build and query CLI."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.retrieval.fts_index import activate_index, build_index
from app.retrieval.service import retrieve_lexical


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="HealthCare Navigator — FTS retrieval")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--data-dir", type=Path, default=Path("data"))
    sub = parser.add_subparsers(dest="command", required=True)

    index_cmd = sub.add_parser(
        "index", parents=[common], help="Build FTS index for approved release"
    )
    index_cmd.add_argument("--release-id", required=True)
    index_cmd.add_argument("--force", action="store_true")
    index_cmd.add_argument("--activate", action="store_true")

    query_cmd = sub.add_parser(
        "query", parents=[common], help="Lexical query against approved index"
    )
    query_cmd.add_argument("--release-id", default=None)
    query_cmd.add_argument("--query", required=True)
    query_cmd.add_argument("--top-k", type=int, default=5)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "index":
            path = build_index(args.data_dir, args.release_id, force=args.force)
            print(f"indexed {args.release_id} -> {path}")
            if args.activate:
                activate_index(args.data_dir, args.release_id)
                print("index activated")
            return 0
        if args.command == "query":
            pack = retrieve_lexical(
                args.data_dir,
                query=args.query,
                corpus_release_id=args.release_id,
                top_k=args.top_k,
            )
            print(json.dumps(pack.model_dump(mode="json"), indent=2))
            return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
