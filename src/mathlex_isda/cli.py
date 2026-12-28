"""The ``isda-check`` and ``isda-extract`` commands.

Exit codes of ``isda-check``: 0 when every term matches, 1 when anything needs
review, 2 when the check cannot run.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from mathlex_isda import app, report
from mathlex_isda.app import CannotRunError
from mathlex_isda.terms import FORMS

ALL_MATCH, TO_REVIEW, CANNOT_RUN = 0, 1, 2


def batch(folder: Path, form: str | None, complete: bool = False) -> int:
    """Check every pair in a folder and print one line each, then a summary."""
    paired = app.pairing(folder)
    found = paired.pairs
    if not found and not paired.unclear:
        sys.stderr.write(
            f"Cannot run the check: {folder} holds no record with an agreement "
            "of the same name beside it\n"
        )
        return CANNOT_RUN
    tally = {"all match": 0, "to review": 0, "could not run": len(paired.unclear)}
    # A name that could pair two ways is not checked: nothing is chosen for
    # the person.
    for unclear, reason in paired.unclear:
        name = unclear.relative_to(folder).as_posix()
        sys.stdout.write(f"{name}: could not run: {reason}\n")
    for agreement_path, record_path in paired.nearly_alike:
        names = " and ".join(
            path.relative_to(folder).as_posix()
            for path in (agreement_path, record_path)
        )
        sys.stdout.write(f"{names}: {app.NEARLY_ALIKE}\n")
    for agreement_path, record_path in found:
        # The same name on every system: forward slashes, as in a URL.
        name = record_path.relative_to(folder).with_suffix("").as_posix()
        try:
            outcome = app.check_files(agreement_path, record_path, form).report
        except CannotRunError as problem:
            tally["could not run"] += 1
            sys.stdout.write(f"{name}: could not run: {problem}\n")
            continue
        clear = outcome.all_match and not (complete and outcome.not_in_record)
        tally["all match" if clear else "to review"] += 1
        counts = ", ".join(f"{n} {result}" for result, n in outcome.counts().items())
        about = (
            f", {len(outcome.problems)} about the record" if outcome.problems else ""
        )
        if complete and outcome.not_in_record:
            about += f", {len(outcome.not_in_record)} not in the record"
        sys.stdout.write(f"{name}: {outcome.form}: {counts or 'no terms'}{about}\n")
    summary = ", ".join(f"{count} {what}" for what, count in tally.items())
    total = len(found) + len(paired.unclear)
    sys.stdout.write(f"\n{total} pairs: {summary}.\n{report.NOTICE}\n")
    return ALL_MATCH if tally["all match"] == total else TO_REVIEW


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="isda-check",
        description="Check that a data record matches a Credit Support Annex.",
    )
    parser.add_argument(
        "agreement", type=Path, nargs="?", help="HTML, Word, text or PDF"
    )
    parser.add_argument(
        "record", type=Path, nargs="?", help="Common Domain Model JSON, or CSV"
    )
    parser.add_argument(
        "--form", choices=FORMS, help="the annex's form, when its heading does not say"
    )
    parser.add_argument(
        "--json", action="store_true", help="print the report as data, not as text"
    )
    parser.add_argument(
        "--bundle", type=Path, help="keep the bundle and the verdict in this folder"
    )
    parser.add_argument(
        "--complete",
        action="store_true",
        help="exit 1 when the record leaves out a term the kit checks on this form",
    )
    parser.add_argument(
        "--batch",
        type=Path,
        metavar="FOLDER",
        help="check every record in a folder against the agreement of the same name",
    )
    options = parser.parse_args(arguments)
    if options.batch is not None:
        if options.agreement or options.json or options.bundle:
            parser.error(
                "--batch takes a folder and nothing else but --form and --complete"
            )
        return batch(options.batch, options.form, options.complete)
    if options.agreement is None or options.record is None:
        parser.error("name an agreement and a record, or use --batch FOLDER")
    try:
        outcome = app.check_files(
            options.agreement, options.record, options.form, options.bundle
        ).report
    except CannotRunError as problem:
        sys.stderr.write(f"Cannot run the check: {problem}\n")
        return CANNOT_RUN
    render = report.as_json if options.json else report.render
    sys.stdout.write(render(outcome))
    if options.complete and outcome.not_in_record:
        # A record that leaves terms out was asked to be treated as not done.
        return TO_REVIEW
    return ALL_MATCH if outcome.all_match else TO_REVIEW


def extract_main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="isda-extract",
        description="Draft a record from a Credit Support Annex. The draft is "
        "marked unreviewed: a person must check it before it is used.",
    )
    parser.add_argument("agreement", type=Path, help="HTML, Word, text or PDF")
    parser.add_argument(
        "--form", choices=FORMS, help="the annex's form, when its heading does not say"
    )
    options = parser.parse_args(arguments)
    try:
        draft, _ = app.draft(options.agreement, options.form)
    except CannotRunError as problem:
        sys.stderr.write(f"Cannot draft a record: {problem}\n")
        return CANNOT_RUN
    sys.stdout.write(draft.csv())
    for term_id, reason in draft.left_out.items():
        sys.stderr.write(f"left out: {term_id}: {reason}\n")
    sys.stderr.write(
        f"{len(draft.values)} terms drafted, {len(draft.left_out)} left out. "
        "This draft is unreviewed: check every value against the agreement.\n"
    )
    return ALL_MATCH


if __name__ == "__main__":
    raise SystemExit(main())
