"""Per-person data and the candidate page (SPEC 7.1).

Everything is read from the DuckDB tables that load.py created. Amounts are summed as
DECIMAL(12,2) and travel to the page as strings, so no cent is lost on the way.
"""

from decimal import Decimal
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from customer360.mask import email_key, mask_email, mask_phone, mask_tax_id

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
LAST_SALES = 20


def _eur(value):
    """3643859.69 -> '3.643.859,69 €' (Spanish format, for the header)."""
    whole, cents = f"{Decimal(value):.2f}".split(".")
    groups = []
    while whole:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    return f"{'.'.join(groups)},{cents} €"


def _int(value):
    return f"{value:,}".replace(",", ".")


def summary(con, snapshot):
    persons, sales, amount = con.execute("""
        SELECT (SELECT count(DISTINCT person_id) FROM persons),
               count(*), coalesce(sum(CAST(amount_eur AS DECIMAL(12,2))), 0)
        FROM sales
    """).fetchone()
    y, m, d = snapshot.split("-")
    return {"snapshot": snapshot, "date": f"{d}/{m}/{y}",
            "persons": _int(persons), "sales": _int(sales), "amount": _eur(amount)}


def person_records(con):
    """One dict per person_id, ordered by person_id, with masked contact data only."""
    # A repeated person row (night 2) must not break the build: keep one row per person_id.
    persons = con.execute("""
        SELECT person_id, full_name, email, phone, postal_code, tax_id, first_seen FROM persons
        QUALIFY row_number() OVER (PARTITION BY person_id ORDER BY full_name, email) = 1
        ORDER BY person_id
    """).fetchall()

    accounts = {}
    for pid, system, account_id, created in con.execute("""
        SELECT person_id, source_system, account_id, created_at FROM accounts
        ORDER BY person_id, created_at, account_id
    """).fetchall():
        accounts.setdefault(pid, []).append({"system": system, "id": account_id, "created": created})

    totals = {row[0]: row[1:] for row in con.execute("""
        SELECT person_id, count(*), sum(CAST(amount_eur AS DECIMAL(12,2))),
               min(sold_at), max(sold_at), count(DISTINCT source_system)
        FROM sales WHERE person_id IS NOT NULL GROUP BY person_id
    """).fetchall()}

    last = {}
    for pid, key, at, system, kind, amount in con.execute(f"""
        SELECT person_id, sale_key, sold_at, source_system, kind, CAST(amount_eur AS DECIMAL(12,2))
        FROM sales WHERE person_id IS NOT NULL
        QUALIFY row_number() OVER (PARTITION BY person_id ORDER BY sold_at DESC, sale_key DESC) <= {LAST_SALES}
        ORDER BY person_id, sold_at DESC, sale_key DESC
    """).fetchall():
        last.setdefault(pid, []).append(
            {"key": key, "at": at, "system": system, "kind": kind, "amount": f"{amount:.2f}"})

    records = []
    for pid, name, email, phone, postal_code, tax_id, first_seen in persons:
        n, amount, first_sale, last_sale, systems = totals.get(pid, (0, Decimal("0"), None, None, 0))
        records.append({
            "id": pid,
            "name": name,
            "email": mask_email(email),
            "email_key": email_key(email),
            "phone": mask_phone(phone),
            "tax_id": mask_tax_id(tax_id),
            "postal_code": postal_code,
            "first_seen": first_seen,
            "accounts": accounts.get(pid, []),
            "sales_count": n,
            "sales_amount_eur": f"{amount:.2f}",
            "first_sale": first_sale,
            "last_sale": last_sale,
            "multi_system": systems > 1,
            "last_sales": last.get(pid, []),
        })
    return records


def render_page(con, snapshot):
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=True)
    template = env.get_template("page.html.j2")
    return template.render(head=summary(con, snapshot), persons=person_records(con))


def build_candidate(con, snapshot, build_dir="build"):
    """Write build/candidate/index.html and return its path."""
    out = Path(build_dir) / "candidate" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_page(con, snapshot), encoding="utf-8")
    return out
