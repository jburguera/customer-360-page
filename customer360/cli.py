"""Command line entry point: generate, check, build, publish and nightly."""

import argparse
import json
from datetime import datetime
from pathlib import Path

COMMANDS = {
    "generate": "write the synthetic nightly extracts",
    "check": "load one extract and run the data checks G1 to G6",
    "build": "build the candidate page in build/candidate/index.html",
    "publish": "run G7 and G8 on the candidate and publish it only if all eight checks pass",
    "nightly": "load, check, build and publish or block",
}
PAGE_CHECKS = ("G7_privacy", "G8_size")


def _utc_time(text):
    value = datetime.fromisoformat(text)
    if value.tzinfo is None:
        raise argparse.ArgumentTypeError("--now needs a time zone, e.g. 2026-06-01T04:00:00Z")
    return value


def _iso(now):
    return now.isoformat().replace("+00:00", "Z")


def _report_path(build_dir, snapshot):
    return Path(build_dir) / "reports" / f"{snapshot}.json"


def _write_report(build_dir, report):
    out = _report_path(build_dir, report["snapshot"])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def check(snapshot, now, extracts="data/extracts", build_dir="build", site_dir="site"):
    """Load one night, run G1..G6, write build/reports/<snapshot>.json and return the report."""
    from customer360.checks import figures, last_published_persons, run_data_checks
    from customer360.load import load

    con = load(Path(extracts) / snapshot, Path(build_dir) / "customer360.duckdb")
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
        "now": _iso(now),
        "checks": results,
        "failed": [r["code"] for r in results if r["result"] == "fail"],
        "figures": counts,
    }
    _write_report(build_dir, report)
    return report


def build(snapshot, extracts="data/extracts", build_dir="build"):
    """Load one night and write the candidate page. Returns its path."""
    from customer360.build import build_candidate
    from customer360.load import load

    candidate = Path(build_dir) / "candidate" / "index.html"
    candidate.unlink(missing_ok=True)  # never leave yesterday's candidate behind
    con = load(Path(extracts) / snapshot, Path(build_dir) / "customer360.duckdb")
    try:
        return build_candidate(con, snapshot, build_dir)
    finally:
        con.close()


def publish_or_block(snapshot, now, build_dir="build", site_dir="site"):
    """Add G7 and G8 to the night's report, then publish if all eight pass or block if not.

    Returns the full report, with `published` set to True or False.
    """
    from customer360.checks import run_page_checks
    from customer360.publish import block, publish

    report_path = _report_path(build_dir, snapshot)
    if not report_path.exists():
        raise SystemExit(f"no report for {snapshot}: run `check` first")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    data_results = [r for r in report["checks"] if r["code"] not in PAGE_CHECKS]

    candidate = Path(build_dir) / "candidate" / "index.html"
    page_results = run_page_checks(candidate)
    # The candidate must be this night's page, not one left over from another night.
    if candidate.exists() and f'data-snapshot="{snapshot}"' not in candidate.read_text(encoding="utf-8"):
        for r in page_results:
            r.update(result="fail", detail=f"candidate page is not for {snapshot}")

    results = data_results + page_results
    failed = [r["code"] for r in results if r["result"] == "fail"]
    now_text = _iso(now)
    if failed:
        block(snapshot, now_text, failed, build_dir)
    else:
        publish(candidate, snapshot, now_text, report["figures"]["persons_unique"], site_dir, build_dir)
    report.update(now=now_text, checks=results, failed=failed, published=not failed)
    _write_report(build_dir, report)
    return report


def nightly(snapshot, now, extracts="data/extracts", build_dir="build", site_dir="site"):
    """The whole night: load and check the data, build the page, check it, publish or block."""
    check(snapshot, now, extracts, build_dir, site_dir)
    try:
        build(snapshot, extracts, build_dir)
    except Exception as exc:  # noqa: BLE001 - no page means G7 and G8 fail and nothing is published
        print(f"build failed: {exc}")
    return publish_or_block(snapshot, now, build_dir, site_dir)


def _print_report(report, build_dir):
    for r in report["checks"]:
        print(f"{r['result'].upper():4}  {r['code']:18}  {r['detail']}")
    print(f"report: {_report_path(build_dir, report['snapshot'])}")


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
            continue
        cmd.add_argument("--snapshot", required=True, help="night, e.g. 2026-06-01")
        if name != "build":
            cmd.add_argument("--now", required=True, type=_utc_time,
                             help="build time in UTC, e.g. 2026-06-01T04:00:00Z (the computer clock is never used)")
        # Hidden folders, so the tests never touch the real build/ and site/.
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
        _print_report(report, args.build_dir)
        return 1 if report["failed"] else 0
    if args.command == "build":
        print(f"candidate: {build(args.snapshot, args.extracts, args.build_dir)}")
        return 0
    if args.command == "publish":
        report = publish_or_block(args.snapshot, args.now, args.build_dir, args.site_dir)
    else:  # nightly
        report = nightly(args.snapshot, args.now, args.extracts, args.build_dir, args.site_dir)
    _print_report(report, args.build_dir)
    print(f"PUBLISHED to {Path(args.site_dir) / 'index.html'}" if report["published"] else
          f"BLOCKED: {', '.join(report['failed'])} (site/ left untouched)")
    return 0 if report["published"] else 1
