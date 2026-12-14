"""Take docs/screenshot.png of the published page, with one person's card open.

Uses a Chromium-based browser already installed on the computer, headless and with a
throwaway profile under build/. It installs nothing: with no browser it says so and exits 1.
Set CHROME=/path/to/browser to choose one.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "site" / "index.html"
OUT = ROOT / "docs" / "screenshot.png"
PERSON = "P00052"  # a control person with 3 accounts and sales over 1.000 €
CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome", "chromium", "chromium-browser",
]


def find_browser():
    for name in [os.environ.get("CHROME")] + CANDIDATES:
        if name and (Path(name).is_file() or shutil.which(name)):
            return shutil.which(name) or name
    return None


def main():
    browser = find_browser()
    if not browser:
        print("no Chromium-based browser found: set CHROME=/path/to/browser")
        return 1
    if not PAGE.exists():
        print("no published page: run `make demo` first")
        return 1
    profile = ROOT / "build" / "browser-profile"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
        "--disable-background-networking", "--disable-extensions",
        f"--user-data-dir={profile}", "--window-size=1280,1500",
        f"--screenshot={OUT}", f"{PAGE.as_uri()}#{PERSON}",
    ], check=True, capture_output=True, timeout=120)
    shutil.rmtree(profile, ignore_errors=True)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
