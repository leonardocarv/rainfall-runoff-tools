"""Command-line interface (``rrt``).

Only commands that need no pending scientific decision exist so far. Further
commands (fetch, delineate, prepare-forcing, simulate, ...) are added in the
phase that approves them.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from datetime import UTC, datetime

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


def _utc_arg(text: str) -> datetime:
    t = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise argparse.ArgumentTypeError("give UTC times with Z, e.g. 2026-12-02T06:00Z")
    return t.astimezone(UTC)


def _cmd_ops_cycle(args: argparse.Namespace) -> int:
    from .operational import ops_cycle

    code = ops_cycle(load_config(args.config), now=args.now, fetch_era5=not args.no_era5_fetch)
    print({0: "ok", 2: "failed", 3: "degraded"}.get(code, str(code)))
    return code


def _cmd_ops_hindcast(args: argparse.Namespace) -> int:
    from .operational import load_case, run_hindcast

    end = run_hindcast(load_case(load_config(args.config)))
    print(f"ERA5 state at {end}Z")
    return 0


def _cmd_ops_export(args: argparse.Namespace) -> int:
    from pathlib import Path

    from .operational import export_hindcast

    paths = export_hindcast(load_config(args.config), args.start, args.end, Path(args.out))
    print(paths["discharge"])
    return 0


def _cmd_publish(args: argparse.Namespace) -> int:
    import logging
    from pathlib import Path

    from .publish.deliver import latest_cycle_dir, publish_cycle

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    cfg = load_config(args.config)
    d = Path(args.cycle_dir) if args.cycle_dir else latest_cycle_dir(cfg)
    res = publish_cycle(cfg, d, replace=args.replace)
    print(f"{res.run_id} {'already published' if res.skipped else 'published'}")
    return 0


def _cmd_ops_clean(args: argparse.Namespace) -> int:
    from .operational import clean_local

    removed = clean_local(load_config(args.config), args.keep_days)
    print(f"removed {len(removed)} cycle folders")
    return 0


def _cmd_publish_retention(args: argparse.Namespace) -> int:
    from .publish.deliver import retention

    deleted = retention(load_config(args.config))
    print(f"deleted {len(deleted)} objects")
    return 0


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

    p = sub.add_parser(
        "ops-cycle",
        help="operational cycle: ERA5 update, hindcast, GFS bridge and forecast, product",
    )
    p.add_argument("config")
    p.add_argument("--now", type=_utc_arg, default=None, help="UTC time to act as now")
    p.add_argument("--no-era5-fetch", action="store_true", help="do not request ERA5 from CDS")
    p.set_defaults(func=_cmd_ops_cycle)

    p = sub.add_parser("ops-hindcast", help="advance the ERA5 hindcast state only")
    p.add_argument("config")
    p.set_defaults(func=_cmd_ops_hindcast)

    p = sub.add_parser("ops-export-hindcast", help="standard product from stored ERA5 statistics")
    p.add_argument("config")
    p.add_argument("start", type=_utc_arg, help="intervals ending after this UTC time")
    p.add_argument("end", type=_utc_arg, help="up to and including this UTC time")
    p.add_argument("out", help="output directory")
    p.set_defaults(func=_cmd_ops_export)

    p = sub.add_parser("publish", help="upload a cycle product (+ ERA5 hindcast) to the bucket")
    p.add_argument("config")
    p.add_argument("--cycle-dir", help="product folder (default: last successful cycle)")
    p.add_argument(
        "--replace", action="store_true", help="re-upload a cycle already published (new version)"
    )
    p.set_defaults(func=_cmd_publish)

    p = sub.add_parser("ops-clean", help="delete local cycle products/caches older than N days")
    p.add_argument("config")
    p.add_argument("--keep-days", type=int, default=14)
    p.set_defaults(func=_cmd_ops_clean)

    p = sub.add_parser("publish-retention", help="delete published cycles older than retention")
    p.add_argument("config")
    p.set_defaults(func=_cmd_publish_retention)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
