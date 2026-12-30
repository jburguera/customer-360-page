"""Masking, the candidate page, G7 and G8, and the three nights published in a row.

Folders live under build/test_page, inside the repo, so the real build/ and site/ are never touched.
"""

import csv
import hashlib
import json
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

import customer360.build
from customer360.cli import build, check, main, publish_or_block
from customer360.mask import email_key, mask_email, mask_phone, mask_tax_id

ROOT = Path(__file__).resolve().parent.parent
EXTRACTS = ROOT / "data" / "extracts"
WORK = ROOT / "build" / "test_page"
NIGHTS = ["2026-06-01", "2026-06-02", "2026-06-03"]
N1, N3 = NIGHTS[0], NIGHTS[2]


def at(night):
    return datetime.fromisoformat(f"{night}T04:00:00+00:00")


def fresh(name):
    folder = WORK / name
    shutil.rmtree(folder, ignore_errors=True)
    return folder


def page_data(html):
    raw = re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S).group(1)
    return json.loads(raw)


def failed_codes(report):
    return [r["code"] for r in report["checks"] if r["result"] == "fail"]


# --- masking ----------------------------------------------------------------

def test_masking():
    assert mask_email("alondra.colom@mail.example") == "a•••@mail.example"
    assert mask_phone("027467816") == "••• ••• 816"
    assert mask_tax_id("99959937M") == "•••••937M"
    assert mask_email("") == mask_phone(None) == mask_tax_id("") == ""


def test_email_key_is_fnv1a_and_ignores_case_and_spaces():
    assert email_key("a") == "e40c292c"  # published FNV-1a 32-bit test vector
    assert email_key(" A@B.example ") == email_key("a@b.example")


# --- the three nights in a row ------------------------------------------------

@pytest.fixture(scope="module")
def demo():
    """Run the three nights over an empty site/, keeping what the tests need after each one."""
    build_dir, site_dir = fresh("demo_build"), fresh("demo_site")
    out = {}
    for night in NIGHTS:
        code = main(["nightly", "--snapshot", night, "--now", f"{night}T04:00:00Z",
                     "--build-dir", str(build_dir), "--site-dir", str(site_dir)])
        report = json.loads((build_dir / "reports" / f"{night}.json").read_text(encoding="utf-8"))
        live = site_dir / "index.html"
        out[night] = {"code": code, "report": report,
                      "sha256": hashlib.sha256(live.read_bytes()).hexdigest() if live.exists() else None}
    out["build"], out["site"] = build_dir, site_dir
    return out


def test_figures_of_each_night(demo):
    with open(ROOT / "tests" / "expected_figures.csv", newline="", encoding="utf-8") as f:
        expected = {row.pop("figure"): row for row in csv.DictReader(f)}
    for night in NIGHTS:
        report, code = demo[night]["report"], demo[night]["code"]
        g4 = next(r for r in report["checks"] if r["code"] == "G4_reconciliation")
        got = {k: str(v) for k, v in report["figures"].items()}
        got.update(
            checks_failed=str(len(report["failed"])),
            failed_codes=", ".join(c.split("_")[0] for c in report["failed"]) or "—",
            reconciliation_diff_sales=str(g4["diff_sales"]),
            published="sí" if report["published"] else "no",
            nightly_exit_code=str(code),
        )
        assert len(report["checks"]) == 8
        assert got == {k: v[night] for k, v in expected.items()}, night


def test_night2_diff_eur_is_the_removed_sales(demo):
    truth = json.loads((ROOT / "data" / "truth" / "2026-06-02.json").read_text(encoding="utf-8"))
    g4 = next(r for r in demo["2026-06-02"]["report"]["checks"] if r["code"] == "G4_reconciliation")
    assert g4["diff_eur"] == truth["reconciliation_diff_eur"]


def test_night2_never_reaches_site(demo):
    assert demo["2026-06-02"]["sha256"] == demo[N1]["sha256"]
    published = (demo["site"] / "PUBLISHED.jsonl").read_text(encoding="utf-8").splitlines()
    blocked = (demo["build"] / "blocked.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["snapshot"] for line in published] == [N1, N3]
    assert [json.loads(line)["snapshot"] for line in blocked] == ["2026-06-02"]
    assert json.loads(blocked[0])["failed"] == ["G2_unique_person", "G4_reconciliation", "G5_freshness"]
    assert not (demo["site"] / "index.html.tmp").exists()


def test_published_log_and_history(demo):
    lines = [json.loads(x) for x in (demo["site"] / "PUBLISHED.jsonl").read_text(encoding="utf-8").splitlines()]
    assert lines[-1] == {"snapshot": N3, "published_at": f"{N3}T04:00:00Z", "sha256": demo[N3]["sha256"],
                         "checks": "all_pass", "persons": 320}
    assert lines[0]["persons"] == 300
    # Night 3 replaced night 1's page, which is kept in the history.
    old = (demo["build"] / "history" / f"{N1}.html").read_bytes()
    assert hashlib.sha256(old).hexdigest() == demo[N1]["sha256"]


def test_spot_checks_on_published_night3(demo):
    people = {p["id"]: p for p in page_data((demo["site"] / "index.html").read_text(encoding="utf-8"))}
    spots = json.loads((ROOT / "data" / "truth" / "spot_checks.json").read_text(encoding="utf-8"))
    assert len(spots) == 3
    for s in spots:
        p = people[s["person_id"]]
        assert (len(p["accounts"]), p["sales_count"], p["sales_amount_eur"]) == \
            (s["accounts"], s["sales_count"], s["sales_amount_eur"])


def test_no_external_links(demo):
    html = (demo["site"] / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"https?:", html, re.I)
    assert not re.search(r"""(?:src|href)\s*=\s*["']?\s*//""", html, re.I)


def test_page_shape(demo):
    html = (demo["site"] / "index.html").read_text(encoding="utf-8")
    people = page_data(html)
    assert len(people) == 320 and all(len(p["last_sales"]) <= 20 for p in people)
    assert '<html lang="es" data-snapshot="2026-06-03">' in html
    assert "1.386.058,96 €" in html  # header total, night 3


def test_page_amounts_always_have_thousands_dot():
    """Run the page's own money() with node: 2935.23 must read 2.935,23 €."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    template = (ROOT / "templates" / "page.html.j2").read_text(encoding="utf-8")
    func = re.search(r"  function money\(amount\) \{.*?\n  \}\n", template, re.S).group(0)
    cases = {"5.00": "5,00 €", "999.99": "999,99 €", "2935.23": "2.935,23 €",
             "22275.02": "22.275,02 €", "3884843.42": "3.884.843,42 €"}
    script = func + f"console.log(JSON.stringify({json.dumps(list(cases))}.map(money)));"
    out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == list(cases.values())


# --- escaping ----------------------------------------------------------------------------

def test_name_with_script_tag_cannot_break_the_page():
    extracts = fresh("escape_extracts")  # holds one night folder, named like the real one
    shutil.copytree(EXTRACTS / N1, extracts / N1)
    persons = extracts / N1 / "persons.csv"
    rows = list(csv.reader(persons.open(encoding="utf-8")))
    evil = 'Ana </script><script>alert("x")</script> & <b>'
    rows[1][1] = evil
    with persons.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows(rows)

    html = build(N1, extracts, fresh("escape_build")).read_text(encoding="utf-8")
    assert html.count("</script>") == 2  # only the page's own two script tags close
    assert page_data(html)[0]["name"] == evil


# --- G7 and G8 fail on their own --------------------------------------------------

def _night1_with(build_dir, site_dir, change_page=None):
    check(N1, at(N1), EXTRACTS, build_dir, site_dir)
    candidate = build(N1, EXTRACTS, build_dir)
    if change_page:
        change_page(candidate)
    return publish_or_block(N1, at(N1), build_dir, site_dir)


def test_g7_unmasked_phone_fails_alone(monkeypatch):
    monkeypatch.setattr(customer360.build, "mask_phone", lambda phone: phone)
    build_dir, site_dir = fresh("g7_build"), fresh("g7_site")
    report = _night1_with(build_dir, site_dir)
    assert failed_codes(report) == ["G7_privacy"] and report["published"] is False
    assert not site_dir.exists()  # nothing written to site/
    assert "found in the page" in report["checks"][6]["detail"]


def test_g7_full_tax_id_is_caught():
    from customer360.checks import g7_privacy
    assert g7_privacy('{"tax_id": "99959937M"}')["result"] == "fail"
    assert g7_privacy('{"tax_id": "•••••937M"}')["result"] == "pass"


def test_g7_unmasked_email_fails_alone(monkeypatch):
    monkeypatch.setattr(customer360.build, "mask_email", lambda email: email)
    build_dir, site_dir = fresh("g7_email_build"), fresh("g7_email_site")
    report = _night1_with(build_dir, site_dir)
    assert failed_codes(report) == ["G7_privacy"] and not site_dir.exists()


def test_g7_full_email_is_caught():
    from customer360.checks import g7_privacy
    assert g7_privacy('{"email": "alondra.colom@mail.example"}')["result"] == "fail"
    assert g7_privacy('{"email": "a•••@mail.example"}')["result"] == "pass"


def test_g8_page_over_5_mb_fails_alone():
    def pad(candidate):
        with candidate.open("a", encoding="utf-8") as f:
            f.write("<!--" + "x" * 5_000_000 + "-->")

    build_dir, site_dir = fresh("g8_build"), fresh("g8_site")
    report = _night1_with(build_dir, site_dir, pad)
    assert failed_codes(report) == ["G8_size"] and report["published"] is False
    assert not site_dir.exists()


def test_candidate_from_another_night_is_refused():
    build_dir, site_dir = fresh("stale_build"), fresh("stale_site")
    build(N1, EXTRACTS, build_dir)
    check(N3, at(N3), EXTRACTS, build_dir, site_dir)  # report for night 3, page of night 1
    report = publish_or_block(N3, at(N3), build_dir, site_dir)
    assert failed_codes(report) == ["G7_privacy", "G8_size"] and not site_dir.exists()
