"""Command-line interface (``rrt``).

Only commands that need no pending scientific decision exist so far. Further
commands (fetch, delineate, prepare-forcing, simulate, ...) are added in the
phase that approves them.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from pydantic import ValidationError

from . import __version__
from .config import load_config
from .provenance import storage_report


def _cmd_validate(args: argparse.Namespace) -> int:
    try:
        cfg = load_config(args.config)
    except (ValidationError, ValueError, OSError) as exc:
        print(f"INVALID {args.config}\n{exc}", file=sys.stderr)
        return 1
    pending = cfg.pending_fields()
    print(f"OK case_id={cfg.case_id}")
    if pending:
        print("pending decisions (null fields): " + ", ".join(pending))
    return 0


def _cmd_storage(args: argparse.Namespace) -> int:
    try:
        rows = storage_report(load_config(args.config))
    except (ValidationError, ValueError, OSError) as exc:
        print(f"ERROR {args.config}\n{exc}", file=sys.stderr)
        return 1
    status = 0
    for row in rows:
        mark = "OVER BUDGET" if row.over_budget else ("WARNING" if row.near_budget else "ok")
        budget = "    -" if row.budget_gb is None else f"{row.budget_gb:6.1f}"
        print(f"{row.area:9s} {row.used_gb:9.3f} / {budget} GB  {mark}  {row.path}")
        if row.over_budget:
            status = 2
    return status


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rrt", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("validate-config", help="validate a case configuration file")
    p.add_argument("config")
    p.set_defaults(func=_cmd_validate)

    p = sub.add_parser("storage", help="report disk use against the configured budget")
    p.add_argument("config")
    p.set_defaults(func=_cmd_storage)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
