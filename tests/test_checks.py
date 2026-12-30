"""Checks G1..G6 on the three nights and on copies tampered with inside the test.

Expected results are written here by hand; the truth files are only
used for the exact euro difference of night 2, which only the generator knows.
"""

import csv
import json
import shutil
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from customer360.checks import run_data_checks
from customer360.cli import check, main
from customer360.load import load

ROOT = Path(__file__).resolve().parent.parent
EXTRACTS = ROOT / "data" / "extracts"
WORK = ROOT / "build" / "test_checks"  # inside the repo, never the system temp folder
N1, N2, N3 = "2026-06-01", "2026-06-02", "2026-06-03"


def at(night, hour=4):
    return datetime.fromisoformat(f"{night}T{hour:02d}:00:00+00:00")


def failed(results):
    return [r["code"] for r in results if r["result"] == "fail"]


def by_code(results, code):
    return next(r for r in results if r["code"] == code)


def tampered(case, night=N1):
    """Fresh copy of one night, to be changed by the test."""
    target = WORK / case
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(EXTRACTS / night, target)
    return target


def rewrite_csv(path, change):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields, rows = list(reader.fieldnames), list(reader)
    fields, rows = change(fields, rows)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def run(extract_dir, now, previous_persons=None):
    con = load(extract_dir)
    try:
        return run_data_checks(con, now, previous_persons)
    finally:
        con.close()


# --- the three nights --------------------------------------------------------

@pytest.mark.parametrize("night, expected", [
    (N1, []),
    (N2, ["G2_unique_person", "G4_reconciliation", "G5_freshness"]),
    (N3, []),
])
def test_nights_fail_exactly_the_expected_checks(night, expected):
    results = run(EXTRACTS / night, at(night))
    assert [r["code"] for r in results] == [f"G{i}_{n}" for i, n in enumerate(
        ["schema", "unique_person", "links", "reconciliation", "freshness", "volume"], 1)]
    assert failed(results) == expected


def test_night2_details():
    results = run(EXTRACTS / N2, at(N2))
    assert by_code(results, "G2_unique_person")["repeated"] == ["P00056"]
    g4 = by_code(results, "G4_reconciliation")
    truth = json.loads((ROOT / "data" / "truth" / f"{N2}.json").read_text(encoding="utf-8"))
    assert g4["diff_sales"] == 12
    assert g4["diff_eur"] == truth["reconciliation_diff_eur"] == "10520.17"
    assert by_code(results, "G5_freshness")["age_hours"] == 74.0


@pytest.mark.parametrize("night", [N1, N3])
def test_good_nights_reconcile_to_the_cent(night):
    g4 = by_code(run(EXTRACTS / night, at(night)), "G4_reconciliation")
    assert (g4["diff_sales"], g4["diff_eur"]) == (0, "0.00")


@pytest.mark.parametrize("night, code", [(N1, 0), (N2, 1), (N3, 0)])
def test_cli_writes_report_and_exit_code(night, code):
    build = WORK / "cli_build"
    argv = ["check", "--snapshot", night, "--now", f"{night}T04:00:00Z",
            "--build-dir", str(build), "--site-dir", str(WORK / "no_site")]
    assert main(argv) == code
    report = json.loads((build / "reports" / f"{night}.json").read_text(encoding="utf-8"))
    assert report["snapshot"] == night and report["now"] == f"{night}T04:00:00Z"
    assert len(report["checks"]) == 6
    assert bool(report["failed"]) == bool(code)
    assert (build / "customer360.duckdb").exists()


def test_report_figures():
    expected = {
        N1: (300, 300, 450, 2400, 150),
        N2: (301, 300, 450, 2388, 150),
        N3: (320, 320, 480, 2560, 160),
    }
    for night, values in expected.items():
        report = check(night, at(night), EXTRACTS, WORK / "fig_build", WORK / "no_site")
        f = report["figures"]
        got = (f["persons_rows"], f["persons_unique"], f["accounts"], f["sales_rows"], f["sales_anonymous"])
        assert got == values, night


# --- each check fails on its own ---------------------------------------------

def test_g1_missing_column_fails_alone():
    d = tampered("g1_column")
    rewrite_csv(d / "persons.csv", lambda f, r: ([c for c in f if c != "postal_code"], r))
    results = run(d, at(N1))
    assert failed(results) == ["G1_schema"]
    assert "persons: missing column(s) postal_code" in by_code(results, "G1_schema")["detail"]


def test_g1_missing_file_fails():
    d = tampered("g1_file")
    (d / "control_totals.csv").unlink()
    results = run(d, at(N1))
    assert "G1_schema" in failed(results)
    assert "control_totals: file missing" in by_code(results, "G1_schema")["detail"]


def test_g3_sale_with_unknown_person_fails_alone():
    d = tampered("g3_sale")

    def change(fields, rows):
        next(r for r in rows if r["person_id"])["person_id"] = "P99999"
        return fields, rows

    rewrite_csv(d / "sales.csv", change)
    results = run(d, at(N1))
    assert failed(results) == ["G3_links"]
    assert "1 sales with unknown person" in by_code(results, "G3_links")["detail"]


def test_g3_person_without_account_fails_alone():
    d = tampered("g3_person")

    def change(fields, rows):
        rows.append({**rows[0], "person_id": "P99999"})
        return fields, rows

    rewrite_csv(d / "persons.csv", change)
    results = run(d, at(N1))
    assert failed(results) == ["G3_links"]
    assert "1 persons with no account" in by_code(results, "G3_links")["detail"]


def test_g4_one_cent_off_fails_alone():
    d = tampered("g4_cent")

    def change(fields, rows):
        rows[0]["amount_eur"] = str(Decimal(rows[0]["amount_eur"]) + Decimal("0.01"))
        return fields, rows

    rewrite_csv(d / "sales.csv", change)
    results = run(d, at(N1))
    assert failed(results) == ["G4_reconciliation"]
    g4 = by_code(results, "G4_reconciliation")
    assert (g4["diff_sales"], g4["diff_eur"]) == (0, "-0.01")


def test_g5_limit_is_26_hours():
    extracted = datetime.fromisoformat("2026-06-01T02:00:00+00:00")
    assert failed(run(EXTRACTS / N1, extracted + timedelta(hours=26))) == []
    assert failed(run(EXTRACTS / N1, extracted + timedelta(hours=26, seconds=1))) == ["G5_freshness"]
    assert failed(run(EXTRACTS / N1, extracted - timedelta(seconds=1))) == ["G5_freshness"]  # from the future


def test_g6_persons_down_10_percent_fails_alone():
    # 300 persons tonight against 334 last published is a 10.2 % drop
    site = WORK / "g6_site"
    site.mkdir(parents=True, exist_ok=True)
    (site / "PUBLISHED.jsonl").write_text(
        json.dumps({"snapshot": "2026-05-31", "persons": 334}) + "\n", encoding="utf-8")
    report = check(N1, at(N1), EXTRACTS, WORK / "g6_build", site)
    assert report["failed"] == ["G6_volume"]


def test_g6_limit_is_5_percent():
    assert failed(run(EXTRACTS / N1, at(N1), previous_persons=315)) == []  # 4.8 % down
    assert failed(run(EXTRACTS / N1, at(N1), previous_persons=316)) == ["G6_volume"]  # 5.1 % down
