"""Write docs/results.md from what `make demo` left in build/ and site/.

Compares every figure with tests/expected_figures.csv and the truth files, writes the
results page either way, and exits with 1 if anything is off. The text depends only on
the data, never on the clock, so running it twice writes the same file.
"""

import csv
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD, SITE, TRUTH = ROOT / "build", ROOT / "site", ROOT / "data" / "truth"
NIGHTS = ["2026-06-01", "2026-06-02", "2026-06-03"]
OUT = ROOT / "docs" / "results.md"
LABELS = {
    "persons_rows": "Filas de personas",
    "persons_unique": "Personas distintas",
    "accounts": "Cuentas",
    "sales_rows": "Ventas",
    "sales_anonymous": "Ventas sin cliente identificado",
    "checks_failed": "Comprobaciones que fallan",
    "failed_codes": "Cuáles",
    "reconciliation_diff_sales": "Ventas que faltan",
    "published": "Se publica",
    "nightly_exit_code": "Código de salida de la orden",
}


def read_jsonl(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def eur(text):
    """'8953.73' -> '8.953,73 €' (Spanish format, as on the page)."""
    whole, cents = text.split(".")
    return f"{int(whole):,}".replace(",", ".") + f",{cents} €"


def page_people(html):
    raw = re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S).group(1)
    return {p["id"]: p for p in json.loads(raw)}


def main():
    reports = {n: json.loads((BUILD / "reports" / f"{n}.json").read_text(encoding="utf-8")) for n in NIGHTS}
    with open(ROOT / "tests" / "expected_figures.csv", newline="", encoding="utf-8") as f:
        expected = {row.pop("figure"): row for row in csv.DictReader(f)}
    published = read_jsonl(SITE / "PUBLISHED.jsonl")
    blocked = read_jsonl(BUILD / "blocked.jsonl")
    html = (SITE / "index.html").read_text(encoding="utf-8")
    problems = []

    # 1. The figures of each night. The exit code is 0 when published and 1 when blocked (cli.main).
    got = {}
    for n, r in reports.items():
        g4 = next(c for c in r["checks"] if c["code"] == "G4_reconciliation")
        got[n] = {k: str(v) for k, v in r["figures"].items()}
        got[n].update(
            checks_failed=str(len(r["failed"])),
            failed_codes=", ".join(c.split("_")[0] for c in r["failed"]) or "—",
            reconciliation_diff_sales=str(g4["diff_sales"]),
            published="sí" if r["published"] else "no",
            nightly_exit_code="0" if r["published"] else "1",
        )
    rows = []
    for figure, want in expected.items():
        cells = []
        for n in NIGHTS:
            ok = got[n].get(figure) == want[n]
            problems += [] if ok else [f"{figure} {n}: expected {want[n]}, got {got[n].get(figure)}"]
            cells.append(want[n] if ok else f"**{got[n].get(figure)}** (esperado {want[n]})")
        rows.append(f"| {LABELS[figure]} | " + " | ".join(cells) + " |")

    # 2. Facts that involve more than one file.
    truth2 = json.loads((TRUTH / "2026-06-02.json").read_text(encoding="utf-8"))
    g4_2 = next(c for c in reports["2026-06-02"]["checks"] if c["code"] == "G4_reconciliation")
    live_sha = hashlib.sha256(html.encode("utf-8")).hexdigest()
    first_sha = published[0]["sha256"] if published else None
    history = BUILD / "history" / "2026-06-01.html"
    history_sha = hashlib.sha256(history.read_bytes()).hexdigest() if history.exists() else None
    people = page_people(html)
    spots = json.loads((TRUTH / "spot_checks.json").read_text(encoding="utf-8"))
    spot_lines, spots_ok = [], True
    for s in spots:
        p = people.get(s["person_id"], {})
        page = (len(p.get("accounts", [])), p.get("sales_count"), p.get("sales_amount_eur"))
        ok = page == (s["accounts"], s["sales_count"], s["sales_amount_eur"])
        spots_ok &= ok
        spot_lines.append(f"| {s['person_id']} | {s['accounts']} | {s['sales_count']} | "
                          f"{eur(s['sales_amount_eur'])} | {'sí' if ok else 'NO'} |")
    external = bool(re.search(r"https?:", html, re.I) or
                    re.search(r"""(?:src|href)\s*=\s*["']?\s*//""", html, re.I))
    facts = [
        ("Diferencia en euros de la noche 2 = importe de las 12 ventas quitadas",
         f"{eur(g4_2['diff_eur'])} = {eur(truth2['reconciliation_diff_eur'])}",
         g4_2["diff_eur"] == truth2["reconciliation_diff_eur"]),
        ("Tras la noche 2, `site/index.html` sigue siendo la página de la noche 1",
         f"página de la noche 1 guardada en el historial: `{(history_sha or '-')[:12]}…`",
         history_sha is not None and history_sha == first_sha),
        ("`site/PUBLISHED.jsonl` tiene 2 líneas y `build/blocked.jsonl` 1",
         f"{len(published)} y {len(blocked)}", len(published) == 2 and len(blocked) == 1),
        ("La página publicada es la última de `PUBLISHED.jsonl`",
         f"`{live_sha[:12]}…`", bool(published) and published[-1]["sha256"] == live_sha),
        ("Las tres personas de control cuadran en la página de la noche 3", "tabla de abajo", spots_ok),
        ("Ningún enlace, `src` ni `href` apunta fuera", "ninguno" if not external else "hay alguno",
         not external),
    ]
    problems += [f"{name}: {value}" for name, value, ok in facts if not ok]

    checks_rows = []
    for c in reports["2026-06-02"]["checks"]:
        checks_rows.append(f"| {c['code']} | {'pasa' if c['result'] == 'pass' else '**falla**'} | {c['detail']} |")

    lines = [
        "# Resultados de la demostración",
        "",
        "Escrito por `scripts/write_results.py` tras `make demo`: las tres noches seguidas sobre un `site/` vacío.",
        "No lo edites a mano.",
        "",
        "## Cifras de cada noche",
        "",
        "| Cifra | Noche 1 (2026-06-01) | Noche 2 (2026-06-02) | Noche 3 (2026-06-03) |",
        "|---|---|---|---|",
        *rows,
        "",
        "## Otras comprobaciones",
        "",
        "| Qué | Valor | Cuadra |",
        "|---|---|---|",
        *[f"| {name} | {value} | {'sí' if ok else 'NO'} |" for name, value, ok in facts],
        "",
        "## Por qué se bloqueó la noche 2",
        "",
        "| Comprobación | Resultado | Detalle |",
        "|---|---|---|",
        *checks_rows,
        "",
        "## Personas de control (página publicada de la noche 3)",
        "",
        "| Persona | Cuentas | Ventas | Importe | Cuadra |",
        "|---|---|---|---|---|",
        *spot_lines,
        "",
        f"**Resultado:** {'todo cuadra' if not problems else 'HAY DIFERENCIAS'}.",
        "",
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    for p in problems:
        print(f"MISMATCH: {p}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
