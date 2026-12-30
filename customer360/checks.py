"""Data checks G1 to G6 on a loaded extract, and page checks G7 and G8 on the built candidate page.

Every check runs even if an earlier one failed. Each returns a dict with `code`, `result`
("pass" or "fail") and a readable `detail`.
"""

import json
import re
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

EXPECTED_COLUMNS = {
    "persons": ["person_id", "full_name", "email", "phone", "postal_code", "tax_id", "first_seen"],
    "accounts": ["person_id", "source_system", "account_id", "created_at"],
    "sales": ["sale_key", "source_system", "person_id", "sold_at", "kind", "amount_eur"],
    "control_totals": ["source_system", "sales_count", "sales_amount_eur"],
    "manifest": ["extracted_at", "snapshot"],
}
MAX_AGE = timedelta(hours=26)
MAX_DROP = Decimal("0.05")
MAX_PAGE_BYTES = 5_000_000  # 5 MB
FULL_TAX_ID = re.compile(r"\b\d{8}[A-Z]\b")
NINE_DIGITS = re.compile(r"\d{9}")
FULL_EMAIL = re.compile(r"[\w.+-]@[\w-]+\.\w+")  # a masked one has a dot (•) right before the @


def _result(code, ok, detail, **extra):
    return {"code": code, "result": "pass" if ok else "fail", "detail": detail, **extra}


def _tables(con):
    return {r[0] for r in con.execute("SELECT table_name FROM information_schema.tables").fetchall()}


def g1_schema(con):
    problems = []
    tables = _tables(con)
    for table, wanted in EXPECTED_COLUMNS.items():
        if table not in tables:
            problems.append(f"{table}: file missing")
            continue
        have = {r[0] for r in con.execute(f"DESCRIBE {table}").fetchall()}
        missing = [c for c in wanted if c not in have]
        if missing:
            problems.append(f"{table}: missing column(s) {', '.join(missing)}")
    return _result("G1_schema", not problems, "; ".join(problems) or "all files and columns present")


def g2_unique_person(con):
    dupes = [r[0] for r in con.execute(
        "SELECT person_id FROM persons GROUP BY person_id HAVING count(*) > 1 ORDER BY person_id"
    ).fetchall()]
    if dupes:
        return _result("G2_unique_person", False, f"repeated person_id: {', '.join(dupes)}", repeated=dupes)
    return _result("G2_unique_person", True, "every person_id appears once")


def g3_links(con):
    counts = con.execute("""
        SELECT
          (SELECT count(*) FROM accounts a
            WHERE a.person_id IS NULL OR a.person_id NOT IN (SELECT person_id FROM persons)),
          (SELECT count(*) FROM sales s
            WHERE s.person_id IS NOT NULL AND s.person_id NOT IN (SELECT person_id FROM persons)),
          (SELECT count(DISTINCT p.person_id) FROM persons p
            WHERE p.person_id NOT IN (SELECT person_id FROM accounts WHERE person_id IS NOT NULL))
    """).fetchone()
    labels = ["accounts with no person", "sales with unknown person", "persons with no account"]
    problems = [f"{n} {label}" for n, label in zip(counts, labels) if n]
    return _result("G3_links", not problems, "; ".join(problems) or "every link resolves")


def g4_reconciliation(con):
    # Control total minus what arrived: positive means sales are missing from the extract.
    # Amounts are cast to DECIMAL(12,2) before summing, never to floating point.
    rows = con.execute("""
        WITH got AS (
          SELECT source_system, count(*) AS n, sum(CAST(amount_eur AS DECIMAL(12,2))) AS eur
          FROM sales GROUP BY source_system
        ), ctl AS (
          SELECT source_system, CAST(sales_count AS INTEGER) AS n,
                 CAST(sales_amount_eur AS DECIMAL(12,2)) AS eur
          FROM control_totals
        )
        SELECT coalesce(ctl.source_system, got.source_system) AS system,
               coalesce(ctl.n, 0) - coalesce(got.n, 0) AS diff_n,
               coalesce(ctl.eur, 0) - coalesce(got.eur, 0) AS diff_eur
        FROM ctl FULL OUTER JOIN got USING (source_system)
        ORDER BY system
    """).fetchall()
    diff_sales = sum(r[1] for r in rows)
    diff_eur = sum((r[2] for r in rows), Decimal("0.00"))
    off = [f"{s}: {n} sales, {e} EUR" for s, n, e in rows if n or e]
    ok = not off
    detail = "every system matches its control total" if ok else "control total minus extract, " + "; ".join(off)
    return _result("G4_reconciliation", ok, detail,
                   diff_sales=diff_sales, diff_eur=str(diff_eur.quantize(Decimal("0.01"))))


def g5_freshness(con, now):
    raw = con.execute("SELECT extracted_at FROM manifest").fetchone()[0]
    extracted = datetime.fromisoformat(raw)
    age = now - extracted
    hours = age.total_seconds() / 3600
    ok = timedelta(0) <= age <= MAX_AGE  # an extract dated in the future is not to be trusted
    return _result("G5_freshness", ok, f"extract is {hours:.1f} h old (limit 26 h)", age_hours=round(hours, 1))


def g6_volume(con, previous_persons):
    persons = con.execute("SELECT count(DISTINCT person_id) FROM persons").fetchone()[0]
    if not previous_persons:
        return _result("G6_volume", True, f"{persons} persons; no previous publication to compare")
    drop = (Decimal(previous_persons) - persons) / Decimal(previous_persons)
    ok = drop <= MAX_DROP
    return _result("G6_volume", ok,
                   f"{persons} persons vs {previous_persons} last published ({-drop:+.1%})")


def run_data_checks(con, now, previous_persons=None):
    """Run G1..G6. A check that cannot even run (say, a missing table) counts as a fail."""
    steps = [
        ("G1_schema", lambda: g1_schema(con)),
        ("G2_unique_person", lambda: g2_unique_person(con)),
        ("G3_links", lambda: g3_links(con)),
        ("G4_reconciliation", lambda: g4_reconciliation(con)),
        ("G5_freshness", lambda: g5_freshness(con, now)),
        ("G6_volume", lambda: g6_volume(con, previous_persons)),
    ]
    results = []
    for code, step in steps:
        try:
            results.append(step())
        except Exception as exc:  # noqa: BLE001 - any error means the data is not fit to publish
            results.append(_result(code, False, f"could not run: {exc}"))
    return results


def g7_privacy(html):
    # The detail gives counts only: repeating the leaked values in the report would leak them again.
    html = html.replace("\\u2022", "•")  # inside the page's JSON the masking dot comes escaped
    tax, digits, emails = (len(p.findall(html)) for p in (FULL_TAX_ID, NINE_DIGITS, FULL_EMAIL))
    ok = not (tax or digits or emails)
    detail = "no full tax id, email or run of 9 digits" if ok else (
        f"{tax} full tax id(s), {emails} email(s) and {digits} run(s) of 9 digits found in the page")
    return _result("G7_privacy", ok, detail)


def g8_size(page_bytes):
    size = len(page_bytes)
    return _result("G8_size", size <= MAX_PAGE_BYTES,
                   f"page is {size / 1_000_000:.2f} MB (limit 5 MB)", bytes=size)


def run_page_checks(page_path):
    """Run G7 and G8 on the candidate page. A missing or unreadable page fails both."""
    try:
        data = Path(page_path).read_bytes()
    except OSError as exc:
        return [_result(code, False, f"could not run: {exc}") for code in ("G7_privacy", "G8_size")]
    return [g7_privacy(data.decode("utf-8", errors="replace")), g8_size(data)]


def figures(con):
    """Headline counts for the report."""
    q = lambda sql: con.execute(sql).fetchone()[0]  # noqa: E731
    return {
        "persons_rows": q("SELECT count(*) FROM persons"),
        "persons_unique": q("SELECT count(DISTINCT person_id) FROM persons"),
        "accounts": q("SELECT count(*) FROM accounts"),
        "sales_rows": q("SELECT count(*) FROM sales"),
        "sales_anonymous": q("SELECT count(*) FROM sales WHERE person_id IS NULL"),
    }


def last_published_persons(site_dir):
    """Persons on the last published page, from the last line of site/PUBLISHED.jsonl (None if none)."""
    log = Path(site_dir) / "PUBLISHED.jsonl"
    if not log.exists():
        return None
    lines = [line for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
    return json.loads(lines[-1]).get("persons") if lines else None
