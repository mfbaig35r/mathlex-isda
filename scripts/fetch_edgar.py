"""Fetch the development annexes from SEC filings into .samples/edgar/.

    python scripts/fetch_edgar.py

The list is fixtures/edgar-dev.json. The filings are public but are never
committed here: they hold form text. Each file's hash is printed, and checked
against the fixture when the fixture records one.

The SEC asks automated clients to say who they are and to go slowly. Set
MATHLEX_ISDA_USER_AGENT to a name and contact of your own, as the SEC asks
(https://www.sec.gov/os/accessing-edgar-data). Requests are a second apart.

The held-out annexes of docs/REQUIREMENTS.md, section 6, are not in the list
and this script must never fetch them.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "edgar-dev.json"
TARGET = ROOT / ".samples" / "edgar"
USER_AGENT = os.environ.get("MATHLEX_ISDA_USER_AGENT") or "mathlex-isda/0.1.0"
ALLOWED = "https://www.sec.gov/Archives/edgar/data/"
PAUSE = 1.0


def fetch(url: str) -> bytes:
    if not url.startswith(ALLOWED):
        raise ValueError(f"not an SEC filing address: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        return response.read()


def main() -> int:
    TARGET.mkdir(parents=True, exist_ok=True)
    failed = 0
    for annex in json.loads(FIXTURE.read_text(encoding="utf-8"))["annexes"]:
        path = TARGET / f"{annex['id']}.htm"
        if not path.exists():
            try:
                path.write_bytes(fetch(annex["url"]))
            except (urllib.error.URLError, TimeoutError) as error:
                sys.stdout.write(f"FAILED  {annex['id']}: {error}\n")
                failed += 1
                continue
            time.sleep(PAUSE)
        digest = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
        wanted = annex.get("sha256")
        state = "ok" if wanted in (None, digest) else f"CHANGED (fixture has {wanted})"
        failed += state != "ok"
        sys.stdout.write(f"{state:8}{annex['id']:28}{digest}\n")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
