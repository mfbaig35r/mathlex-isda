"""A held-out test: run once, at the end, and publish the numbers.

    python scripts/fetch_edgar.py --set heldout-2
    python scripts/held_out.py heldout-2

Runs the kit on a held-out set against fixtures/edgar-<set>.json and writes
the result to fixtures/edgar-<set>-result.json. It refuses to run until a
person has recorded the expected values, and it refuses to run twice: a
second run after changing the kit would no longer be a held-out test.

Targets (docs/REQUIREMENTS.md, section 8): at most 1% wrong readings, and at
least 80% of terms found and read. A wrong reading is a Mismatch against the
recorded value. Each one must be looked at by a person: it is either a fault
in the kit or a fault in the recorded value, and the result says which only
after that. The share read is given twice: over every annex, and over the
annexes whose form the kit recognised.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from mathlex_isda import forms, read
from mathlex_isda.check import check
from mathlex_isda.record import RecordError, from_csv
from mathlex_isda.terms import FORMS

ROOT = Path(__file__).resolve().parents[1]
READ = ("Match", "Mismatch")


def file_name(annex: dict) -> str:
    """The name an exhibit is kept under: a plain text exhibit stays text."""
    return annex["id"] + (".txt" if annex["url"].lower().endswith(".txt") else ".htm")


class NotReadyError(Exception):
    """The test cannot run yet, or must not run again."""


def ready(fixture: dict, filings: Path, result: Path) -> None:
    """Refuse unless the answers are recorded, the files are the recorded
    ones, and the test has not been run."""
    if result.exists():
        raise NotReadyError(
            f"the held-out test has been run: {result.name} exists. It runs once."
        )
    if not fixture["status"].startswith("RECORDED"):
        raise NotReadyError(
            "the expected values are not recorded: the fixture's status must begin "
            "with RECORDED and say who recorded them and when"
        )
    names_only = "measures" in fixture
    for annex in fixture["annexes"]:
        name = annex["id"]
        if annex["form"] not in (*FORMS, "other"):
            raise NotReadyError(
                f"{name}: form must be one of {', '.join(FORMS)} or other"
            )
        # A set that measures names only may have an annex whose heading
        # names no party: its form is still tested.
        if annex["form"] != "other" and not annex["values"] and not names_only:
            raise NotReadyError(f"{name}: no expected values are recorded")
        if not (filings / file_name(annex)).exists():
            raise NotReadyError(
                f"{name}: not fetched: run scripts/fetch_edgar.py --set <set>"
            )


def one(annex: dict, filings: Path) -> dict:
    """One annex's result: each term's outcome, or why it could not be checked."""
    lines = ["term,value", *(f'{t},"{v}"' for t, v in annex["values"].items())]
    stated = from_csv("\n".join(lines) + "\n")
    outcome = {"id": annex["id"], "form": annex["form"], "detected": None}
    try:
        agreement = read.read(filings / file_name(annex))
    except read.UnreadableError as problem:
        # The kit cannot read the file at all: every recorded term is a miss.
        missed = dict.fromkeys(stated.values, "Not found")
        return outcome | {"results": missed, "unreadable": str(problem)}
    except RecursionError:
        # The kit crashed reading the file. That is a fault in the kit, and
        # for the test every recorded term of the exhibit is a miss.
        missed = dict.fromkeys(stated.values, "Not found")
        crash = "the kit crashed: the HTML is nested too deeply for the reader"
        return outcome | {"results": missed, "unreadable": crash, "crashed": True}
    try:
        detected: str | None = forms.detect(agreement)
    except forms.UnknownFormError:
        detected = None
    outcome["detected"] = detected
    if annex["form"] == "other" or detected != annex["form"]:
        # Refused, or read as the wrong form: every recorded term is a miss.
        return outcome | {"results": dict.fromkeys(stated.values, "Not found")}
    report = check(agreement, stated, detected)
    return outcome | {
        "results": {f.term: f.result.value for f in report.findings},
        "problems": list(report.problems),
    }


def summary(annexes: list[dict]) -> dict:
    results = [r for annex in annexes for r in annex["results"].values()]
    total = len(results)
    counts = {name: results.count(name) for name in sorted(set(results))}
    read_ = sum(counts.get(name, 0) for name in READ)
    wrong = counts.get("Mismatch", 0)
    return {
        "terms": total,
        "counts": counts,
        "found_and_read": read_,
        "found_and_read_percent": round(100 * read_ / total, 1) if total else 0.0,
        "mismatches_to_review": wrong,
        "mismatch_percent": round(100 * wrong / total, 1) if total else 0.0,
        "recognised": _share([a for a in annexes if a["detected"] == a["form"]]),
        "forms_right": sum(
            a["detected"] == a["form"] for a in annexes if a["form"] != "other"
        ),
        "refused_rightly": sum(
            a["detected"] is None for a in annexes if a["form"] == "other"
        ),
    }


def _share(annexes: list[dict]) -> dict:
    """Terms read over the annexes whose form the kit recognised."""
    results = [r for annex in annexes for r in annex["results"].values()]
    read_ = sum(result in READ for result in results)
    percent = round(100 * read_ / len(results), 1) if results else 0.0
    return {"terms": len(results), "found_and_read": read_, "percent": percent}


def main() -> int:
    if len(sys.argv) != 2 or not re.fullmatch(r"heldout(-\d+)?", sys.argv[1]):
        sys.stderr.write("usage: held_out.py heldout-N\n")
        return 2
    name = sys.argv[1]
    fixture_path = ROOT / "fixtures" / f"edgar-{name}.json"
    filings = ROOT / ".samples" / f"edgar-{name}"
    result_path = ROOT / "fixtures" / f"edgar-{name}-result.json"
    try:
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        ready(fixture, filings, result_path)
        annexes = [one(annex, filings) for annex in fixture["annexes"]]
    except (NotReadyError, RecordError, read.UnreadableError, OSError) as problem:
        sys.stderr.write(f"Cannot run the held-out test: {problem}\n")
        return 2
    result = {
        "fixture_status": fixture["status"],
        "summary": summary(annexes),
        "annexes": annexes,
    }
    text = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    result_path.write_text(text, encoding="utf-8", newline="\n")
    sys.stdout.write(json.dumps(result["summary"], indent=2) + "\n")
    sys.stdout.write(f"Written to {result_path.name}. This test does not run again.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
