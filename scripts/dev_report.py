"""Check the fetched development annexes against their expected values.

    python scripts/fetch_edgar.py
    python scripts/dev_report.py

Reads fixtures/edgar-dev.json and the files scripts/fetch_edgar.py fetched,
and prints each annex's report. While the fixture's status says DRAFT, its
values have not been checked by a person, so nothing printed here is a test
result: a Mismatch may be an error in the draft.

These are public filings about real companies. A finding here says the
expected value and the filing differ. It is never an error in a live contract.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from mathlex_isda import forms, read, report
from mathlex_isda.check import check
from mathlex_isda.record import Record, from_csv
from mathlex_isda.terms import CITIES

ROOT = Path(__file__).resolve().parents[1]
PLAIN = {
    "party_a": "party_a",
    "party_b": "party_b",
    "annex_date": "annex_date",
    "master_date": "master_date",
    "base_currency": "base_currency",
    "threshold_a": "threshold.party_a",
    "threshold_b": "threshold.party_b",
    "mta_a": "mta.party_a",
    "mta_b": "mta.party_b",
    "threshold_a_zero_on_event": "threshold.party_a.zero_on_event",
    "threshold_b_zero_on_event": "threshold.party_b.zero_on_event",
}


def as_record(annex: dict) -> tuple[Record, list[str]]:
    """The fixture's expected values as a record, and what could not be used."""
    rows: list[tuple[str, str]] = []
    skipped: list[str] = []
    for key, term in PLAIN.items():
        value = annex.get(key)
        if value is not None:
            rows.append(
                (term, str(value).lower() if isinstance(value, bool) else value)
            )
    if annex.get("mta_zero_on_event") is not None:
        flag = str(annex["mta_zero_on_event"]).lower()
        rows += [
            (f"mta.{party}.zero_on_event", flag) for party in ("party_a", "party_b")
        ]
    if annex.get("rounding") is not None:
        rows += [
            (f"rounding.{which}.amount", annex["rounding"])
            for which in ("delivery", "return")
        ]
    for key, terms in (
        (
            "notification_time",
            ("notification_time.party_a", "notification_time.party_b"),
        ),
        ("resolution_time", ("resolution_time",)),
    ):
        stated = annex.get(key)
        if isinstance(stated, str) and " " in stated:
            clock, city = stated.split(" ", 1)
            for term in terms:
                rows += [
                    (term, clock),
                    (f"{term}.city", CITIES.get(city.lower(), city)),
                ]
        elif stated is not None:
            skipped.append(f"{key}: the fixture gives {stated!r}; not checked")
    lines = ["term,value", *(f'{term},"{value}"' for term, value in rows)]
    return from_csv("\n".join(lines) + "\n"), skipped


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--fixture", type=Path, default=ROOT / "fixtures" / "edgar-dev.json"
    )
    parser.add_argument("--folder", type=Path, default=ROOT / ".samples" / "edgar")
    options = parser.parse_args()
    fixture = json.loads(options.fixture.read_text(encoding="utf-8"))
    sys.stdout.write(f"{fixture['status']}\n")
    for annex in fixture["annexes"]:
        sys.stdout.write(f"\n===== {annex['id']} ({annex['url']})\n")
        path = options.folder / f"{annex['id']}.htm"
        if not path.exists():
            sys.stdout.write("not fetched: run scripts/fetch_edgar.py\n")
            continue
        try:
            agreement = read.read(path)
        except read.UnreadableError as problem:
            sys.stdout.write(f"cannot check: {problem}\n")
            continue
        try:
            detected = forms.detect(agreement)
        except forms.UnknownFormError as problem:
            detected = annex["form"]
            sys.stdout.write(f"form not detected ({problem}) Using the fixture's.\n")
        if detected != annex["form"]:
            sys.stdout.write(
                f"form: detected {detected}, the fixture says {annex['form']}\n"
            )
        stated, skipped = as_record(annex)
        outcome = check(
            agreement, Record(stated.values, (*stated.problems, *skipped)), detected
        )
        sys.stdout.write(report.render(outcome))
        if annex.get("note"):
            sys.stdout.write(f"Fixture note: {annex['note']}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
