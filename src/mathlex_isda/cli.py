"""The ``isda-check`` command.

Exit codes: 0 when every term matches, 1 when anything needs review, 2 when
the check cannot run.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from mathlex_isda import forms, read, record, report
from mathlex_isda.bundle import KernelRefusalError
from mathlex_isda.check import UnexpectedVerdictError, check
from mathlex_isda.terms import FORMS


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="isda-check",
        description="Check that a data record matches a Credit Support Annex.",
    )
    parser.add_argument("agreement", type=Path, help="HTML, Word, text or PDF")
    parser.add_argument("record", type=Path, help="Common Domain Model JSON, or CSV")
    parser.add_argument(
        "--form",
        choices=FORMS,
        help="the annex's form, when its heading does not say",
    )
    parser.add_argument(
        "--json", action="store_true", help="print the report as data, not as text"
    )
    parser.add_argument(
        "--bundle", type=Path, help="keep the bundle and the verdict in this folder"
    )
    options = parser.parse_args(arguments)
    try:
        agreement = read.read(options.agreement)
        outcome = check(
            agreement,
            record.read(options.record),
            options.form or forms.detect(agreement),
            keep=options.bundle,
        )
    except (read.UnreadableError, record.RecordError, OSError) as problem:
        sys.stderr.write(f"Cannot run the check: {problem}\n")
        return 2
    except forms.UnknownFormError as problem:
        sys.stderr.write(f"Cannot run the check: {options.agreement.name}: {problem}\n")
        return 2
    except (KernelRefusalError, UnexpectedVerdictError) as fault:
        sys.stderr.write(f"The kit failed; please report this: {fault}\n")
        return 2
    if options.json:
        sys.stdout.write(report.as_json(outcome))
        return 0 if outcome.all_match else 1
    sys.stdout.write(report.render(outcome))
    return 0 if outcome.all_match else 1


if __name__ == "__main__":
    raise SystemExit(main())
