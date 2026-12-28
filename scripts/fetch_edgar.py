"""Fetch annexes from SEC filings into .samples/.

    python scripts/fetch_edgar.py                    the development annexes
    python scripts/fetch_edgar.py --set heldout-2    a held-out set

Each set is a fixture, fixtures/edgar-<set>.json, and its files go to
.samples/edgar-<set>/ (the development set's to .samples/edgar/). The filings
are public but are never committed here: they hold form text. Each file's
hash is printed, checked against the fixture when the fixture records one,
and written into the fixture when it does not.

The SEC asks automated clients to say who they are and to go slowly. Set
MATHLEX_ISDA_USER_AGENT to a name and contact of your own, as the SEC asks
(https://www.sec.gov/os/accessing-edgar-data). Requests are a second apart.

A held-out set is for one final test (docs/REQUIREMENTS.md, section 8). It is
fetched only when asked for by name, and nobody building the kit may open its
files before that test has run.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEVELOPMENT = "dev"


def paths(name: str) -> tuple[Path, Path]:
    """A set's fixture and the folder its files go to."""
    folder = "edgar" if name == DEVELOPMENT else f"edgar-{name}"
    return ROOT / "fixtures" / f"edgar-{name}.json", ROOT / ".samples" / folder


USER_AGENT = os.environ.get("MATHLEX_ISDA_USER_AGENT") or "mathlex-isda/0.1.0"
ALLOWED = "https://www.sec.gov/Archives/edgar/data/"
PAUSE = 1.0


def file_name(annex: dict) -> str:
    """The name an exhibit is kept under: a plain text exhibit stays text."""
    return annex["id"] + (".txt" if annex["url"].lower().endswith(".txt") else ".htm")


def fetch(url: str) -> bytes:
    if not url.startswith(ALLOWED):
        raise ValueError(f"not an SEC filing address: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        return response.read()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--set",
        default=DEVELOPMENT,
        help="which set to fetch: dev (the default), heldout, heldout-2",
    )
    fixture_path, target = paths(parser.parse_args().set)
    if not fixture_path.exists():
        sys.stderr.write(f"no such set: {fixture_path.name} does not exist\n")
        return 2
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    target.mkdir(parents=True, exist_ok=True)
    failed = recorded = 0
    for annex in fixture["annexes"]:
        path = target / file_name(annex)
        if not path.exists():
            try:
                path.write_bytes(fetch(annex["url"]))
            except (urllib.error.URLError, TimeoutError) as error:
                sys.stdout.write(f"FAILED  {annex['id']}: {error}\n")
                failed += 1
                continue
            time.sleep(PAUSE)
        digest = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
        if annex.get("sha256") is None:
            annex["sha256"] = digest
            recorded += 1
        state = (
            "ok" if annex["sha256"] == digest else f"CHANGED (was {annex['sha256']})"
        )
        failed += state != "ok"
        sys.stdout.write(f"{state:8}{annex['id']:28}{digest}\n")
    if recorded:
        text = json.dumps(fixture, indent=2, ensure_ascii=False) + "\n"
        fixture_path.write_text(text, encoding="utf-8", newline="\n")
        sys.stdout.write(f"recorded {recorded} hashes in {fixture_path.name}\n")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
