"""Check the fetched development annexes against their expected values.

    python scripts/fetch_edgar.py
    python scripts/dev_report.py

Reads fixtures/edgar-dev.json and the files scripts/fetch_edgar.py fetched,
and prints each annex's report. The fixture's status line, printed first,
says who checked its values.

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

ROOT = Path(__file__).resolve().parents[1]


def file_name(annex: dict) -> str:
    """The name an exhibit is kept under: a plain text exhibit stays text."""
    return annex["id"] + (".txt" if annex["url"].lower().endswith(".txt") else ".htm")


def as_record(annex: dict) -> Record:
    """The fixture's expected values as a record."""
    rows = (f'{term},"{value}"' for term, value in annex["values"].items())
    return from_csv("\n".join(["term,value", *rows]) + "\n")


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
        path = options.folder / file_name(annex)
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
        outcome = check(agreement, as_record(annex), detected)
        sys.stdout.write(report.render(outcome))
        for note in annex["notes"]:
            sys.stdout.write(f"Fixture note: {note}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
