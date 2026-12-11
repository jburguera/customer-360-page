"""Load one nightly extract into DuckDB. Every CSV value is kept as text; the checks cast later."""

import json
from pathlib import Path

import duckdb

CSV_FILES = ["persons", "accounts", "sales", "control_totals"]


def load(extract_dir, db_path=":memory:") -> duckdb.DuckDBPyConnection:
    """Create one text table per CSV that exists, plus a one-row `manifest` table.

    A missing file is simply not loaded: G1 reports it, and the other checks fail on their own.
    """
    extract_dir = Path(extract_dir)
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        Path(db_path).unlink(missing_ok=True)  # each night starts from an empty database
    con = duckdb.connect(str(db_path))
    for name in CSV_FILES:
        path = extract_dir / f"{name}.csv"
        if path.exists():
            # all_varchar keeps leading zeros; empty fields arrive as NULL
            con.execute(
                f"CREATE TABLE {name} AS SELECT * FROM read_csv(?, header = true, all_varchar = true)",
                [str(path)],
            )
    manifest = extract_dir / "manifest.json"
    if manifest.exists():
        m = json.loads(manifest.read_text(encoding="utf-8"))
        con.execute(
            "CREATE TABLE manifest AS SELECT ?::VARCHAR AS extracted_at, ?::VARCHAR AS snapshot",
            [m.get("extracted_at"), m.get("snapshot")],
        )
    return con
