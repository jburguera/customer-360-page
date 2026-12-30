"""Write the three synthetic nightly extracts, their truth files and a sha256 manifest.

Everything comes from one seed, so two runs produce byte-identical files.
Night 1 is a normal night, night 2 is night 1 with exactly three defects,
night 3 is night 1 unchanged plus new persons, accounts and sales.
"""

import csv
import hashlib
import json
import random
import unicodedata
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from faker import Faker

SEED = 20261211
DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"
EMAIL_DOMAINS = ["correo.example", "buzon.example", "mail.example"]
SYSTEMS = ["webshop", "pos", "erp"]
ACCOUNT_PREFIX = {"webshop": "WEB", "pos": "POS", "erp": "ERP"}

PERSON_COLS = ["person_id", "full_name", "email", "phone", "postal_code", "tax_id", "first_seen"]
ACCOUNT_COLS = ["person_id", "source_system", "account_id", "created_at"]
SALE_COLS = ["sale_key", "source_system", "person_id", "sold_at", "kind", "amount_eur"]
CONTROL_COLS = ["source_system", "sales_count", "sales_amount_eur"]

AMOUNT_CENTS = {"order": (800, 280_000), "sale": (500, 280_000), "repair": (1_500, 25_000)}

NIGHT1, NIGHT2, NIGHT3 = "2026-06-01", "2026-06-02", "2026-06-03"
EXTRACTED_AT = {
    NIGHT1: "2026-06-01T02:00:00Z",
    NIGHT2: "2026-05-30T02:00:00Z",  # defect 3: a stale extract, 3 days old
    NIGHT3: "2026-06-03T02:00:00Z",
}
EXPECTED_FAILED = {
    NIGHT1: [],
    NIGHT2: ["G2_unique_person", "G4_reconciliation", "G5_freshness"],
    NIGHT3: [],
}


class Ids:
    """Running counters so ids keep growing from night 1 to night 3."""

    def __init__(self):
        self.person = 0
        self.sale = 0
        self.account = {s: 0 for s in SYSTEMS}


def random_day(rng, start, end):
    return start + timedelta(days=rng.randint(0, (end - start).days))


def random_moment(rng, start, end):
    return start + timedelta(seconds=rng.randint(0, int((end - start).total_seconds())))


def email_for(name, rng, used):
    # first name + first surname, without accents or spaces
    words = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower().split()
    base = "".join(c for c in words[0] if c.isalnum()) + "." + "".join(c for c in words[-2] if c.isalnum())
    domain = rng.choice(EMAIL_DOMAINS)
    email, n = f"{base}@{domain}", 1
    while email in used:
        n += 1
        email = f"{base}{n}@{domain}"
    used.add(email)
    return email


def tax_id(rng, used):
    # "99" + 6 digits + the valid check letter of the 8-digit number
    while True:
        number = 99_000_000 + rng.randint(0, 999_999)
        if number not in used:
            used.add(number)
            return f"{number}{DNI_LETTERS[number % 23]}"


def make_persons(fake, rng, ids, counts, seen_from, seen_to, used):
    """One person per entry of `counts`, with that many accounts."""
    persons, accounts = [], []
    for n_accounts in counts:
        ids.person += 1
        pid = f"P{ids.person:05d}"
        name = f"{fake.first_name()} {fake.last_name()} {fake.last_name()}"
        first_seen = random_day(rng, seen_from, seen_to)
        persons.append({
            "person_id": pid,
            "full_name": name,
            "email": email_for(name, rng, used["email"]),
            "phone": "0" + f"{rng.randint(0, 99_999_999):08d}",
            "postal_code": f"{rng.randint(1, 52):02d}{rng.randint(0, 999):03d}",
            "tax_id": tax_id(rng, used["tax"]),
            "first_seen": first_seen.isoformat(),
        })
        if n_accounts == 1:
            systems = [rng.choice(["webshop", "pos"])]
        elif n_accounts == 2:
            systems = sorted(rng.sample(SYSTEMS, 2), key=SYSTEMS.index)
        else:
            systems = list(SYSTEMS)
        opened = [random_day(rng, first_seen, seen_to) for _ in systems]
        opened[opened.index(min(opened))] = first_seen  # a customer since their first account
        for system, created in zip(systems, opened):
            ids.account[system] += 1
            accounts.append({
                "person_id": pid,
                "source_system": system,
                "account_id": f"{ACCOUNT_PREFIX[system]}{ids.account[system]:06d}",
                "created_at": created.isoformat(),
            })
    return persons, accounts


def sale_amount(rng, kind):
    """Most sales are small (a tube, a helmet) and a few are a whole bike; repairs are cheaper."""
    low, high = AMOUNT_CENTS[kind]
    draw = rng.randint(500, 300_000)
    return f"{Decimal(low + (high - low) * draw ** 4 // 300_000 ** 4) / 100:.2f}"


def make_sales(rng, ids, accounts, n_webshop, n_pos_known, n_anonymous, start, end):
    """Sales for the window; a person only buys in a system where they have an account."""
    buyers = {s: sorted({a["person_id"] for a in accounts if a["source_system"] == s}) for s in ("webshop", "pos")}
    raw = []
    for system, n, anonymous in (("webshop", n_webshop, False), ("pos", n_pos_known, False), ("pos", n_anonymous, True)):
        for _ in range(n):
            kind = "order" if system == "webshop" else ("repair" if rng.random() < 0.2 else "sale")
            raw.append({
                "source_system": system,
                "person_id": "" if anonymous else rng.choice(buyers[system]),
                "sold_at": random_moment(rng, start, end).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "kind": kind,
                "amount_eur": sale_amount(rng, kind),
            })
    raw.sort(key=lambda r: r["sold_at"])  # stable sort: ties keep generation order
    sales = []
    for r in raw:
        ids.sale += 1
        sales.append({"sale_key": f"S{ids.sale:06d}", **r})
    return sales


def totals_by_system(sales):
    out = {}
    for system in ("webshop", "pos"):
        rows = [s for s in sales if s["source_system"] == system]
        out[system] = {"count": len(rows), "amount_eur": f"{sum(Decimal(s['amount_eur']) for s in rows):.2f}"}
    return out


def build_nights():
    fake = Faker("es_ES")
    fake.seed_instance(SEED)
    rng = random.Random(SEED)
    ids = Ids()
    used = {"email": set(), "tax": set()}

    # Night 1: 300 persons (180 with 1 account, 90 with 2, 30 with 3), 2,400 sales
    counts = [1] * 180 + [2] * 90 + [3] * 30
    rng.shuffle(counts)
    persons1, accounts1 = make_persons(fake, rng, ids, counts, date(2023, 1, 1), date(2025, 5, 31), used)
    sales1 = make_sales(rng, ids, accounts1, 1400, 850, 150,
                        datetime(2025, 6, 1), datetime(2026, 5, 31, 23, 59, 59))
    night1 = {"persons": persons1, "accounts": accounts1, "sales": sales1,
              "control": totals_by_system(sales1)}

    # Night 2: night 1 with a repeated person row and 12 webshop sales missing
    dup = rng.choice(persons1)
    persons2 = []
    for p in persons1:
        persons2.append(p)
        if p is dup:
            persons2.append(dict(p))
    removed = sorted(rng.sample([s["sale_key"] for s in sales1 if s["source_system"] == "webshop"], 12))
    sales2 = [s for s in sales1 if s["sale_key"] not in removed]
    night2 = {"persons": persons2, "accounts": accounts1, "sales": sales2,
              "control": night1["control"],  # the source systems still report night 1
              "duplicated_person_id": dup["person_id"], "removed_sale_keys": removed}

    # Night 3: night 1 unchanged + 20 persons (10 with 1 account, 10 with 2) + 160 sales
    counts = [1] * 10 + [2] * 10
    rng.shuffle(counts)
    new_persons, new_accounts = make_persons(fake, rng, ids, counts, date(2026, 6, 1), date(2026, 6, 1), used)
    accounts3 = accounts1 + new_accounts
    new_sales = make_sales(rng, ids, accounts3, 90, 60, 10,
                           datetime(2026, 6, 1, 2, 0, 0), datetime(2026, 6, 2, 23, 59, 59))
    sales3 = sales1 + new_sales
    night3 = {"persons": persons1 + new_persons, "accounts": accounts3, "sales": sales3,
              "control": totals_by_system(sales3)}

    # Spot checks: three persons with 3 accounts, figures as of night 3
    three = sorted(p["person_id"] for p in persons1
                   if sum(a["person_id"] == p["person_id"] for a in accounts1) == 3)
    spot = []
    for pid in sorted(rng.sample(three, 3)):
        mine = [s for s in sales3 if s["person_id"] == pid]
        spot.append({"person_id": pid, "accounts": 3, "sales_count": len(mine),
                     "sales_amount_eur": f"{sum(Decimal(s['amount_eur']) for s in mine):.2f}"})

    return {NIGHT1: night1, NIGHT2: night2, NIGHT3: night3}, spot


def write_csv(path, cols, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cols)
        for r in rows:
            w.writerow([r[c] for c in cols])


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def truth_for(snapshot, night):
    actual = totals_by_system(night["sales"])
    diff_sales = sum(night["control"][s]["count"] - actual[s]["count"] for s in actual)
    diff_eur = sum(Decimal(night["control"][s]["amount_eur"]) - Decimal(actual[s]["amount_eur"]) for s in actual)
    truth = {
        "snapshot": snapshot,
        "extracted_at": EXTRACTED_AT[snapshot],
        "persons_rows": len(night["persons"]),
        "persons_unique": len({p["person_id"] for p in night["persons"]}),
        "accounts": len(night["accounts"]),
        "sales_rows": len(night["sales"]),
        "sales_anonymous": sum(s["person_id"] == "" for s in night["sales"]),
        "sales_by_system": actual,
        "control_totals": night["control"],
        "reconciliation_diff_sales": diff_sales,
        "reconciliation_diff_eur": f"{diff_eur:.2f}",
        "expected_failed_checks": EXPECTED_FAILED[snapshot],
    }
    for key in ("duplicated_person_id", "removed_sale_keys"):
        if key in night:
            truth[key] = night[key]
    return truth


def generate(out_dir="data"):
    out = Path(out_dir)
    nights, spot = build_nights()
    for snapshot, night in nights.items():
        folder = out / "extracts" / snapshot
        folder.mkdir(parents=True, exist_ok=True)
        write_csv(folder / "persons.csv", PERSON_COLS, night["persons"])
        write_csv(folder / "accounts.csv", ACCOUNT_COLS, night["accounts"])
        write_csv(folder / "sales.csv", SALE_COLS, night["sales"])
        write_csv(folder / "control_totals.csv", CONTROL_COLS,
                  [{"source_system": s, "sales_count": v["count"], "sales_amount_eur": v["amount_eur"]}
                   for s, v in night["control"].items()])
        write_json(folder / "manifest.json", {"extracted_at": EXTRACTED_AT[snapshot], "snapshot": snapshot})
        (out / "truth").mkdir(parents=True, exist_ok=True)
        write_json(out / "truth" / f"{snapshot}.json", truth_for(snapshot, night))
    write_json(out / "truth" / "spot_checks.json", spot)

    # sha256 of every generated file, in `shasum -c` format, paths relative to out_dir
    files = sorted(p for sub in ("extracts", "truth") for p in (out / sub).rglob("*") if p.is_file())
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(out).as_posix()}" for p in files]
    (out / "MANIFEST.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out / "MANIFEST.sha256"
