"""Fetch annexes from SEC filings into .samples/.

    python scripts/fetch_edgar.py              the development annexes
    python scripts/fetch_edgar.py --held-out   the held-out annexes

The development list is fixtures/edgar-dev.json. The filings are public but
are never committed here: they hold form text. Each file's hash is printed,
checked against the fixture when the fixture records one, and written into
the fixture when it does not.

The SEC asks automated clients to say who they are and to go slowly. Set
MATHLEX_ISDA_USER_AGENT to a name and contact of your own, as the SEC asks
(https://www.sec.gov/os/accessing-edgar-data). Requests are a second apart.

The held-out annexes (fixtures/edgar-heldout.json) are for the one final test
of docs/REQUIREMENTS.md, section 8. They are fetched only when asked for by
name, and nobody building the kit may open them before that test.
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
SETS = {
    False: (ROOT / "fixtures" / "edgar-dev.json", ROOT / ".samples" / "edgar"),
    True: (
        ROOT / "fixtures" / "edgar-heldout.json",
        ROOT / ".samples" / "edgar-heldout",
    ),
}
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
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--held-out",
        action="store_true",
        help="fetch the held-out annexes, for the one final test",
    )
    fixture_path, target = SETS[parser.parse_args().held_out]
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    target.mkdir(parents=True, exist_ok=True)
    failed = recorded = 0
    for annex in fixture["annexes"]:
        path = target / f"{annex['id']}.htm"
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
