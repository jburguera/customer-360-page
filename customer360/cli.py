"""Command line entry point. Commands not yet implemented say so and exit with 2."""

import argparse
import json
from datetime import datetime
from pathlib import Path

COMMANDS = {
    "generate": "write the synthetic nightly extracts",
    "check": "load one extract and run the data checks",
    "build": "build the candidate page",
    "publish": "publish the candidate page if every check passes",
    "nightly": "load, check, build and publish or block",
}


def _utc_time(text):
    value = datetime.fromisoformat(text)
    if value.tzinfo is None:
        raise argparse.ArgumentTypeError("--now needs a time zone, e.g. 2026-06-01T04:00:00Z")
    return value


def check(snapshot, now, extracts="data/extracts", build_dir="build", site_dir="site"):
    """Load one night, run G1..G6, write build/reports/<snapshot>.json and return the report."""
    from customer360.checks import figures, last_published_persons, run_data_checks
    from customer360.load import load

    build_dir = Path(build_dir)
    con = load(Path(extracts) / snapshot, build_dir / "customer360.duckdb")
    try:
        results = run_data_checks(con, now, last_published_persons(site_dir))
        try:
            counts = figures(con)
        except Exception:  # noqa: BLE001 - a broken extract may lack a table; the checks already say so
            counts = None
    finally:
        con.close()
    report = {
        "snapshot": snapshot,
        "now": now.isoformat().replace("+00:00", "Z"),
        "checks": results,
        "failed": [r["code"] for r in results if r["result"] == "fail"],
        "figures": counts,
    }
    out = build_dir / "reports" / f"{snapshot}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="customer360",
        description="Build a one-file customer 360 page and publish it only if the data passes its checks.",
    )
    sub = parser.add_subparsers(dest="command", metavar="command")
    for name, help_text in COMMANDS.items():
        cmd = sub.add_parser(name, help=help_text)
        if name == "generate":
            cmd.add_argument("--out", default="data", help="output folder (default: data)")
        if name == "check":
            cmd.add_argument("--snapshot", required=True, help="night to check, e.g. 2026-06-01")
            cmd.add_argument("--now", required=True, type=_utc_time,
                             help="build time in UTC, e.g. 2026-06-01T04:00:00Z (the computer clock is never used)")
            cmd.add_argument("--extracts", default="data/extracts", help=argparse.SUPPRESS)
            cmd.add_argument("--build-dir", default="build", help=argparse.SUPPRESS)
            cmd.add_argument("--site-dir", default="site", help=argparse.SUPPRESS)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    if args.command == "generate":
        from generator.generate import generate

        print(f"wrote {generate(args.out)}")
        return 0
    if args.command == "check":
        report = check(args.snapshot, args.now, args.extracts, args.build_dir, args.site_dir)
        for r in report["checks"]:
            print(f"{r['result'].upper():4}  {r['code']:18}  {r['detail']}")
        print(f"report: {Path(args.build_dir) / 'reports' / (args.snapshot + '.json')}")
        return 1 if report["failed"] else 0
    print(f"'{args.command}' is not implemented yet.")
    return 2
