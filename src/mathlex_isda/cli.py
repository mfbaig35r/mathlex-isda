"""The ``isda-check`` and ``isda-extract`` commands.

Exit codes of ``isda-check``: 0 when every term matches, 1 when anything needs
review, 2 when the check cannot run.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from mathlex_isda import forms, read, record, report
from mathlex_isda.bundle import KernelRefusalError
from mathlex_isda.check import UnexpectedVerdictError, check
from mathlex_isda.extract import extract
from mathlex_isda.terms import FORMS

ALL_MATCH, TO_REVIEW, CANNOT_RUN = 0, 1, 2
AGREEMENTS = (".htm", ".html", ".docx", ".txt", ".pdf")
RECORDS = (".json", ".csv")


class CannotRunError(Exception):
    """The check cannot run, for a reason to show the person."""


def run(
    agreement_path: Path, record_path: Path, form: str | None, keep: Path | None = None
) -> report.Report:
    """One check, with every way it can fail to run turned into one error."""
    try:
        agreement = read.read(agreement_path)
        stated = record.read(record_path)
        outcome = check(agreement, stated, form or forms.detect(agreement), keep=keep)
    except (read.UnreadableError, record.RecordError, OSError) as problem:
        raise CannotRunError(str(problem)) from problem
    except forms.UnknownFormError as problem:
        raise CannotRunError(f"{agreement_path.name}: {problem}") from problem
    except (KernelRefusalError, UnexpectedVerdictError) as fault:
        raise CannotRunError(f"the kit failed; please report this: {fault}") from fault
    if not outcome.findings:
        # Nothing was checked, so there is nothing to report as matching.
        raise CannotRunError(
            f"{record_path.name}: the record states no term the kit checks on this form"
        )
    return outcome


def pairs(folder: Path) -> list[tuple[Path, Path]]:
    """Every record in a folder that has an agreement of the same name beside
    it, such as ``annex.json`` and ``annex.pdf``."""
    found = []
    for stated in sorted(p for p in folder.rglob("*") if p.suffix.lower() in RECORDS):
        beside = [stated.with_suffix(suffix) for suffix in AGREEMENTS]
        agreements = [path for path in beside if path.exists()]
        if agreements:
            found.append((agreements[0], stated))
    return found


def batch(folder: Path, form: str | None) -> int:
    """Check every pair in a folder and print one line each, then a summary."""
    found = pairs(folder)
    if not found:
        sys.stderr.write(
            f"Cannot run the check: {folder} holds no record with an agreement "
            "of the same name beside it\n"
        )
        return CANNOT_RUN
    tally = {"all match": 0, "to review": 0, "could not run": 0}
    for agreement_path, record_path in found:
        # The same name on every system: forward slashes, as in a URL.
        name = record_path.relative_to(folder).with_suffix("").as_posix()
        try:
            outcome = run(agreement_path, record_path, form)
        except CannotRunError as problem:
            tally["could not run"] += 1
            sys.stdout.write(f"{name}: could not run: {problem}\n")
            continue
        tally["all match" if outcome.all_match else "to review"] += 1
        counts = ", ".join(f"{n} {result}" for result, n in outcome.counts().items())
        about = (
            f", {len(outcome.problems)} about the record" if outcome.problems else ""
        )
        sys.stdout.write(f"{name}: {outcome.form}: {counts or 'no terms'}{about}\n")
    summary = ", ".join(f"{count} {what}" for what, count in tally.items())
    sys.stdout.write(f"\n{len(found)} pairs: {summary}.\n{report.NOTICE}\n")
    return ALL_MATCH if tally["all match"] == len(found) else TO_REVIEW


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
        "--batch",
        type=Path,
        metavar="FOLDER",
        help="check every record in a folder against the agreement of the same name",
    )
    options = parser.parse_args(arguments)
    if options.batch is not None:
        if options.agreement or options.json or options.bundle:
            parser.error("--batch takes a folder and nothing else but --form")
        return batch(options.batch, options.form)
    if options.agreement is None or options.record is None:
        parser.error("name an agreement and a record, or use --batch FOLDER")
    try:
        outcome = run(options.agreement, options.record, options.form, options.bundle)
    except CannotRunError as problem:
        sys.stderr.write(f"Cannot run the check: {problem}\n")
        return CANNOT_RUN
    render = report.as_json if options.json else report.render
    sys.stdout.write(render(outcome))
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
        agreement = read.read(options.agreement)
        draft = extract(agreement, options.form or forms.detect(agreement))
    except (read.UnreadableError, OSError) as problem:
        sys.stderr.write(f"Cannot draft a record: {problem}\n")
        return CANNOT_RUN
    except forms.UnknownFormError as problem:
        sys.stderr.write(
            f"Cannot draft a record: {options.agreement.name}: {problem}\n"
        )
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
