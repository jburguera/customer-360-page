"""Checks on the synthetic extracts. Expected counts are written here by hand from SPEC 5.2,
never read from the truth files, so a generator bug cannot hide behind its own output."""

import csv
import hashlib
import json
import re
import shutil
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pytest

from generator.generate import generate

DATA = Path(__file__).resolve().parent.parent / "data"
N1, N2, N3 = "2026-06-01", "2026-06-02", "2026-06-03"
NIGHTS = [N1, N2, N3]
FILES = ["persons.csv", "accounts.csv", "sales.csv", "control_totals.csv", "manifest.json"]

EXPECTED = {  # persons rows, accounts, sales, anonymous, extracted_at
    N1: (300, 450, 2400, 150, "2026-06-01T02:00:00Z"),
    N2: (301, 450, 2388, 150, "2026-05-30T02:00:00Z"),
    N3: (320, 480, 2560, 160, "2026-06-03T02:00:00Z"),
}
DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"


def rows(night, name):
    # csv gives every value as text: leading zeros in phones and postal codes survive
    with open(DATA / "extracts" / night / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def manifest(night):
    return json.loads((DATA / "extracts" / night / "manifest.json").read_text(encoding="utf-8"))


def raw(night, name):
    return (DATA / "extracts" / night / name).read_bytes()


def sales_by_system(sales):
    out = {}
    for s in sales:
        n, amount = out.get(s["source_system"], (0, Decimal("0")))
        out[s["source_system"]] = (n + 1, amount + Decimal(s["amount_eur"]))
    return out


def accounts_per_person(accounts):
    return Counter(Counter(a["person_id"] for a in accounts).values())


# --- counts (SPEC 5.2) -------------------------------------------------------------

@pytest.mark.parametrize("night", NIGHTS)
def test_files_and_counts(night):
    persons_n, accounts_n, sales_n, anonymous_n, extracted_at = EXPECTED[night]
    assert sorted(p.name for p in (DATA / "extracts" / night).iterdir()) == sorted(FILES)
    assert len(rows(night, "persons.csv")) == persons_n
    assert len(rows(night, "accounts.csv")) == accounts_n
    sales = rows(night, "sales.csv")
    assert len(sales) == sales_n
    assert sum(s["person_id"] == "" for s in sales) == anonymous_n
    assert manifest(night) == {"extracted_at": extracted_at, "snapshot": night}


def test_night1_shape():
    assert accounts_per_person(rows(N1, "accounts.csv")) == {1: 180, 2: 90, 3: 30}
    sales = rows(N1, "sales.csv")
    assert Counter(s["source_system"] for s in sales) == {"webshop": 1400, "pos": 1000}
    assert {s["source_system"] for s in sales if s["person_id"] == ""} == {"pos"}


# --- night 2: exactly three defects, nothing else ----------------------------------

def test_night2_has_exactly_three_defects():
    p1, p2 = rows(N1, "persons.csv"), rows(N2, "persons.csv")
    # defect 1: one persons row repeated exactly; removing it gives night 1 back
    dup_ids = [pid for pid, n in Counter(p["person_id"] for p in p2).items() if n > 1]
    assert len(dup_ids) == 1
    twins = [p for p in p2 if p["person_id"] == dup_ids[0]]
    assert twins[0] == twins[1]
    p2_without = list(p2)
    p2_without.remove(twins[1])
    assert p2_without == p1

    # defect 2: 12 webshop sales with a person are missing, the rest is identical
    s1, s2 = rows(N1, "sales.csv"), rows(N2, "sales.csv")
    keys2 = {s["sale_key"] for s in s2}
    missing = [s for s in s1 if s["sale_key"] not in keys2]
    assert len(missing) == 12
    assert all(s["source_system"] == "webshop" and s["person_id"] for s in missing)
    assert s2 == [s for s in s1 if s["sale_key"] in keys2]

    # control totals and accounts unchanged
    assert raw(N2, "control_totals.csv") == raw(N1, "control_totals.csv")
    assert raw(N2, "accounts.csv") == raw(N1, "accounts.csv")

    # defect 3: extract taken 3 days before the night (only the manifest dates differ)
    assert manifest(N1)["extracted_at"] == "2026-06-01T02:00:00Z"
    assert manifest(N2)["extracted_at"] == "2026-05-30T02:00:00Z"

    # the missing amount is the one the truth file announces
    truth = json.loads((DATA / "truth" / f"{N2}.json").read_text(encoding="utf-8"))
    assert truth["duplicated_person_id"] == dup_ids[0]
    assert sorted(truth["removed_sale_keys"]) == sorted(s["sale_key"] for s in missing)
    assert truth["reconciliation_diff_sales"] == 12
    assert Decimal(truth["reconciliation_diff_eur"]) == sum(Decimal(s["amount_eur"]) for s in missing)


# --- night 3: night 1 unchanged plus new rows --------------------------------------

def test_night3_extends_night1():
    for name in ("persons.csv", "accounts.csv", "sales.csv"):
        old, new = rows(N1, name), rows(N3, name)
        assert new[: len(old)] == old, f"{name}: night 1 rows changed"
    new_accounts = rows(N3, "accounts.csv")[450:]
    assert accounts_per_person(new_accounts) == {1: 10, 2: 10}
    new_ids = {p["person_id"] for p in rows(N3, "persons.csv")[300:]}
    assert {a["person_id"] for a in new_accounts} == new_ids
    new_sales = rows(N3, "sales.csv")[2400:]
    assert Counter(s["source_system"] for s in new_sales) == {"webshop": 90, "pos": 70}
    anonymous = [s for s in new_sales if s["person_id"] == ""]
    assert len(anonymous) == 10 and {s["source_system"] for s in anonymous} == {"pos"}


# --- value rules -------------------------------------------------------------------

@pytest.mark.parametrize("night", NIGHTS)
def test_value_rules(night):
    persons = rows(night, "persons.csv")
    for p in persons:
        assert re.fullmatch(r"P\d{5}", p["person_id"])
        assert re.fullmatch(r"[^@\s]+@[a-z]+\.example", p["email"]), p["email"]
        assert re.fullmatch(r"0\d{8}", p["phone"]), p["phone"]
        assert re.fullmatch(r"\d{5}", p["postal_code"])
        assert re.fullmatch(r"99\d{6}[A-Z]", p["tax_id"])
        assert p["tax_id"][8] == DNI_LETTERS[int(p["tax_id"][:8]) % 23]
    # leading zeros are really there, so a numeric read would break them
    assert any(p["postal_code"].startswith("0") for p in persons)
    assert any(p["phone"].startswith("00") for p in persons)

    ids = {p["person_id"] for p in persons}
    accounts = rows(night, "accounts.csv")
    systems_of = {}
    for a in accounts:
        assert a["source_system"] in {"webshop", "pos", "erp"}
        assert a["person_id"] in ids
        systems_of.setdefault(a["person_id"], set()).add(a["source_system"])
    assert set(systems_of) == ids  # every person has at least one account

    for s in rows(night, "sales.csv"):
        assert s["source_system"] in {"webshop", "pos"}
        assert s["kind"] in {"order", "sale", "repair"}
        assert re.fullmatch(r"\d+\.\d{2}", s["amount_eur"]), s["amount_eur"]
        assert Decimal("5.00") <= Decimal(s["amount_eur"]) <= Decimal("3000.00")
        if s["person_id"]:
            assert s["source_system"] in systems_of[s["person_id"]]


@pytest.mark.parametrize("night", [N1, N3])
def test_control_totals_match(night):
    control = {c["source_system"]: (int(c["sales_count"]), Decimal(c["sales_amount_eur"]))
               for c in rows(night, "control_totals.csv")}
    assert all(re.fullmatch(r"\d+\.\d{2}", c["sales_amount_eur"]) for c in rows(night, "control_totals.csv"))
    assert control == sales_by_system(rows(night, "sales.csv"))


def test_control_totals_do_not_match_night2():
    control = {c["source_system"]: int(c["sales_count"]) for c in rows(N2, "control_totals.csv")}
    actual = sales_by_system(rows(N2, "sales.csv"))
    assert control["webshop"] - actual["webshop"][0] == 12
    assert control["pos"] == actual["pos"][0]


# --- truth files -------------------------------------------------------------------

@pytest.mark.parametrize("night", NIGHTS)
def test_truth_agrees_with_extract(night):
    truth = json.loads((DATA / "truth" / f"{night}.json").read_text(encoding="utf-8"))
    persons_n, accounts_n, sales_n, anonymous_n, _ = EXPECTED[night]
    assert (truth["persons_rows"], truth["accounts"], truth["sales_rows"], truth["sales_anonymous"]) == \
        (persons_n, accounts_n, sales_n, anonymous_n)
    assert truth["persons_unique"] == len({p["person_id"] for p in rows(night, "persons.csv")})
    expected_failed = ["G2_unique_person", "G4_reconciliation", "G5_freshness"] if night == N2 else []
    assert truth["expected_failed_checks"] == expected_failed


def test_spot_checks():
    spot = json.loads((DATA / "truth" / "spot_checks.json").read_text(encoding="utf-8"))
    assert len(spot) == 3
    accounts = Counter(a["person_id"] for a in rows(N3, "accounts.csv"))
    sales = rows(N3, "sales.csv")
    for person in spot:
        mine = [s for s in sales if s["person_id"] == person["person_id"]]
        assert accounts[person["person_id"]] == person["accounts"] == 3
        assert len(mine) == person["sales_count"] > 0
        assert sum(Decimal(s["amount_eur"]) for s in mine) == Decimal(person["sales_amount_eur"])


# --- determinism -------------------------------------------------------------------

def test_manifest_matches_files():
    for line in (DATA / "MANIFEST.sha256").read_text(encoding="utf-8").splitlines():
        digest, rel = line.split("  ")
        assert hashlib.sha256((DATA / rel).read_bytes()).hexdigest() == digest, rel


def test_generator_is_deterministic():
    # a fresh run in a scratch folder inside the repo reproduces the committed data byte for byte
    scratch = DATA.parent / "build" / "test_generate"
    shutil.rmtree(scratch, ignore_errors=True)
    generate(scratch)
    assert (scratch / "MANIFEST.sha256").read_bytes() == (DATA / "MANIFEST.sha256").read_bytes()
