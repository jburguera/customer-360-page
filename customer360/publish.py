"""Atomic publication of the candidate page, its history and the two logs (SPEC 7.2)."""

import hashlib
import json
import os
import shutil
from pathlib import Path


def _append(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def _last_line(path):
    if not path.exists():
        return None
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return json.loads(lines[-1]) if lines else None


def publish(candidate, snapshot, now_text, persons, site_dir="site", build_dir="build"):
    """Put the candidate live. Only call this when all eight checks passed.

    1. Keep the page now live in build/history/<its snapshot>.html.
    2. Copy the candidate to site/index.html.tmp, then rename it over site/index.html.
       A rename within one folder is atomic: readers see the old page or the new one, never half.
    3. Append a line to site/PUBLISHED.jsonl, with `persons` for the next night's G6.
    """
    site_dir, build_dir = Path(site_dir), Path(build_dir)
    site_dir.mkdir(parents=True, exist_ok=True)
    live, log = site_dir / "index.html", site_dir / "PUBLISHED.jsonl"

    previous = _last_line(log)
    if live.exists() and previous:
        history = build_dir / "history" / f"{previous['snapshot']}.html"
        history.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(live, history)

    tmp = site_dir / "index.html.tmp"
    shutil.copyfile(candidate, tmp)
    os.replace(tmp, live)

    record = {
        "snapshot": snapshot,
        "published_at": now_text,
        "sha256": hashlib.sha256(live.read_bytes()).hexdigest(),
        "checks": "all_pass",
        "persons": persons,
    }
    _append(log, record)
    return record


def block(snapshot, now_text, failed, build_dir="build"):
    """Leave site/ untouched and record why in build/blocked.jsonl."""
    record = {"snapshot": snapshot, "blocked_at": now_text, "failed": failed}
    _append(Path(build_dir) / "blocked.jsonl", record)
    return record
