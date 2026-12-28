"""Record what the kit makes of each development filing.

    python scripts/dev_snapshot.py

Writes fixtures/edgar-dev-results.json: for each exhibit, the form the kit
detects and every term that is not a Match. A test fails when the kit's
results differ from this file, so a change to the finder shows as a diff here,
to be read before it is committed. This is a guard against regressions on
filings the kit has seen. It is not a measure of the kit.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from mathlex_isda import forms, read
from mathlex_isda.check import check
from mathlex_isda.record import Record, from_csv

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "edgar-dev.json"
RESULTS = ROOT / "fixtures" / "edgar-dev-results.json"
FILINGS = ROOT / ".samples" / "edgar"


def file_name(annex: dict) -> str:
    """The name an exhibit is kept under: a plain text exhibit stays text."""
    return annex["id"] + (".txt" if annex["url"].lower().endswith(".txt") else ".htm")


def stated(annex: dict) -> Record:
    rows = (f'{term},"{value}"' for term, value in annex["values"].items())
    return from_csv("\n".join(["term,value", *rows]) + "\n")


def result(annex: dict, filings: Path) -> dict:
    """The form detected, and each term that did not match, with any note."""
    try:
        agreement = read.read(filings / file_name(annex))
        detected: str | None = forms.detect(agreement)
    except (read.UnreadableError, forms.UnknownFormError):
        # A file the kit refuses to read is recorded as one it does not
        # recognise: nothing in it was checked.
        return {"form": None, "not_matched": {}, "notes": {}}
    if detected is None or not annex["values"] or detected != annex["form"]:
        return {"form": detected, "not_matched": {}, "notes": {}}
    report = check(agreement, stated(annex), detected)
    return {
        "form": detected,
        "not_matched": {
            f.term: f.result.value for f in report.findings if f.result.value != "Match"
        },
        "notes": {f.term: f.note for f in report.findings if f.note},
    }


def snapshot(filings: Path = FILINGS) -> dict:
    annexes = json.loads(FIXTURE.read_text(encoding="utf-8"))["annexes"]
    return {annex["id"]: result(annex, filings) for annex in annexes}


def main() -> int:
    text = json.dumps(snapshot(), indent=2, ensure_ascii=False) + "\n"
    RESULTS.write_text(text, encoding="utf-8", newline="\n")
    sys.stdout.write(f"wrote {RESULTS.name}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
