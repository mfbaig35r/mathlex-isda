"""Choose a held-out set by rule, from search results alone.

    python scripts/select_heldout.py heldout-2
    python scripts/select_heldout.py heldout-6 english
    python scripts/select_heldout.py heldout-7 english-heading

Asks the SEC's full-text search for exhibits that contain both "Elections and
Variables" and "Credit Support Annex", and chooses among them by the rule
below. With "english", the exhibit must also contain "Transferor", the word
the title transfer annexes use for a party; the fixture then says the set is
for the English law forms. It reads only what the search returns about each exhibit: its filing,
its filer, its date and its file name. It never fetches or opens an exhibit,
so nobody building the kit sees the set.

The rule, so that the choice owes nothing to what the kit can read:

1. Exhibits only (EX-...), .htm files only. With "english-heading", plain
   text exhibits (.txt) too, the search is for "Credit Support Annex" and
   "Subject to English Law" alone, and rule 5 has no quota: there are too
   few of these annexes to leave any out.
2. Nothing from a filer that already has an annex in any fixture, or that is
   named in docs/REQUIREMENTS.md.
3. One exhibit for each filer: the first in the order below.
4. Order: by the SHA-256 of the search's id for the exhibit. This is fixed
   and has nothing to do with the exhibit's content.
5. A quota for each period, because filings bunch in 2006 to 2008: QUOTAS.
   Take the first of each period, in that order, up to its quota.

Running it again gives the same set unless the SEC's index has changed. It
refuses to overwrite a fixture that exists.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEARCH = "https://efts.sec.gov/LATEST/search-index"
QUERY = '"Elections and Variables" "Credit Support Annex"'
# The same, for annexes that transfer title. The word is in the form's
# printed text, so it does not depend on anything the parties elected.
# "english" chose the sixth set and missed: the word is also in filings
# around New York annexes, and 11 of its 14 exhibits were New York annexes.
# "english-heading" asks for the words of the English forms' own heading. On
# the 107 filings whose forms are known it finds 4, of which 3 are English
# law annexes, where "english" finds 40, of which 2 are.
QUERIES = {
    None: QUERY,
    "english": f'{QUERY} "Transferor"',
    "english-heading": '"Credit Support Annex" "Subject to English Law"',
}
# The file kinds a set may hold, where it is more than web pages.
KINDS = {"english-heading": (".htm", ".txt")}
# Sets that take every exhibit the rule allows, with no quota for a period.
EVERY = {"english-heading"}
EVERYTHING = "No quota was applied: every exhibit the rule allows was taken."
DATES = ("2001-01-01", "2026-12-01")
QUOTAS = {(2001, 2005): 4, (2006, 2008): 6, (2009, 2016): 4, (2017, 2026): 6}
USER_AGENT = "mathlex-isda/0.1.0"
PAGE, PAUSE, ATTEMPTS = 100, 1.0, 4
ARCHIVE = "https://www.sec.gov/Archives/edgar/data/"
FILING = re.compile(r"/Archives/edgar/data/(\d+)/")


def search(start: int, wanted: str = QUERY) -> dict:
    query = urllib.parse.urlencode(
        {
            "q": wanted,
            "dateRange": "custom",
            "startdt": DATES[0],
            "enddt": DATES[1],
            "from": start,
        },
        quote_via=urllib.parse.quote,
    )
    request = urllib.request.Request(  # noqa: S310
        f"{SEARCH}?{query}", headers={"User-Agent": USER_AGENT}
    )
    # The search sometimes answers with a server error; wait and ask again.
    for attempt in range(ATTEMPTS):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
                return json.load(response)["hits"]
        except urllib.error.HTTPError as error:
            if error.code < 500 or attempt == ATTEMPTS - 1:
                raise
            time.sleep(PAUSE * 5 * (attempt + 1))
    raise AssertionError("unreachable")


def all_hits(wanted: str = QUERY) -> list[dict]:
    first = search(0, wanted)
    hits = list(first["hits"])
    for start in range(PAGE, first["total"]["value"], PAGE):
        time.sleep(PAUSE)
        hits += search(start, wanted)["hits"]
    return hits


def known_filers() -> set[str]:
    """Filers already used: in a fixture, or named in the requirements."""
    texts = [
        path.read_text(encoding="utf-8") for path in (ROOT / "fixtures").glob("*.json")
    ]
    texts.append((ROOT / "docs" / "REQUIREMENTS.md").read_text(encoding="utf-8"))
    return {cik.lstrip("0") for text in texts for cik in FILING.findall(text)}


def choose(
    hits: list[dict],
    known: set[str],
    kinds: tuple[str, ...] = (".htm",),
    quotas: dict | None = None,
) -> list[dict]:
    quotas = QUOTAS if quotas is None else quotas
    ordered = sorted(
        hits, key=lambda hit: hashlib.sha256(hit["_id"].encode()).hexdigest()
    )
    taken: dict[tuple[int, int], list[dict]] = {period: [] for period in QUOTAS}
    seen = set(known)
    for hit in ordered:
        source = hit["_source"]
        accession, _, name = hit["_id"].partition(":")
        filers = {cik.lstrip("0") for cik in source["ciks"]}
        year = int(source["file_date"][:4])
        period = next((p for p in QUOTAS if p[0] <= year <= p[1]), None)
        if (
            period is None
            or len(taken[period]) >= quotas[period]
            or not source["file_type"].startswith("EX-")
            or not name.lower().endswith(kinds)
            or filers & seen
        ):
            continue
        seen |= filers
        cik = source["ciks"][0].lstrip("0")
        taken[period].append(
            {
                "id": f"{year}-{cik}",
                "described_as": f"{source['file_type']}, filed {source['file_date']}",
                "form": None,
                "url": f"{ARCHIVE}{cik}/{accession.replace('-', '')}/{name}",
                "sha256": None,
                "values": {},
                "notes": [],
            }
        )
    return [annex for period in QUOTAS for annex in taken[period]]


def short_of(annexes: list[dict], quotas: dict | None = None) -> str:
    """Which periods gave fewer exhibits than their quota, in words."""
    quotas = QUOTAS if quotas is None else quotas
    if float("inf") in quotas.values():
        return f" {EVERYTHING}"
    years = [int(annex["id"][:4]) for annex in annexes]
    short = [
        f"{low} to {high}: {found} of {quota}"
        for (low, high), quota in quotas.items()
        if (found := sum(low <= year <= high for year in years)) < quota
    ]
    return f" Fewer than the quota were found for {'; '.join(short)}." if short else ""


def main() -> int:
    law = sys.argv[2] if len(sys.argv) == 3 else None
    if (
        len(sys.argv) not in (2, 3)
        or not re.fullmatch(r"heldout-\d+", sys.argv[1])
        or law not in QUERIES
    ):
        sys.stderr.write(
            "usage: select_heldout.py heldout-N [english|english-heading]\n"
        )
        return 2
    target = ROOT / "fixtures" / f"edgar-{sys.argv[1]}.json"
    if target.exists():
        sys.stderr.write(f"{target.name} exists; a held-out set is chosen once\n")
        return 2
    wanted = QUERIES[law]
    hits = all_hits(wanted)
    quotas = dict.fromkeys(QUOTAS, float("inf")) if law in EVERY else QUOTAS
    annexes = choose(hits, known_filers(), KINDS.get(law, (".htm",)), quotas)
    fixture = {
        "status": "NOT RECORDED. No expected value has been recorded yet. The kit must "
        "not be run on these annexes until a person has recorded every value and "
        "changed this line to begin with RECORDED, saying who recorded them and when.",
        "chosen_by": f"scripts/select_heldout.py from {len(hits)} search results for "
        f"{wanted}, filed {DATES[0]} to {DATES[1]}. The rule is in that script."
        + short_of(annexes, quotas),
        **({"law": "english"} if law else {}),
        "annexes": annexes,
    }
    text = json.dumps(fixture, indent=2, ensure_ascii=False) + "\n"
    target.write_text(text, encoding="utf-8", newline="\n")
    sys.stdout.write(f"{len(annexes)} annexes chosen from {len(hits)} results\n")
    for annex in annexes:
        sys.stdout.write(f"  {annex['id']:20}{annex['described_as']}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
