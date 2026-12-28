"""What the commands and the server both do with files.

One check of an agreement and a record, a draft, a look at an agreement, and
the pairing of a folder. The commands and the server call these and nothing
else, so they cannot disagree about a result.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from mathlex_kernel.core import canonical

from mathlex_isda import forms, read, record
from mathlex_isda.bundle import KernelRefusalError
from mathlex_isda.check import UnexpectedVerdictError, check
from mathlex_isda.extract import Draft, extract
from mathlex_isda.report import Report

AGREEMENTS = (".htm", ".html", ".docx", ".txt", ".pdf")
RECORDS = (".json", ".csv")


class CannotRunError(Exception):
    """The work cannot be done, for a reason to show the person."""


def _plainly(problem: Exception) -> str:
    """A problem in words for a person. The system's own message for a file
    it cannot open leads with an error number and the whole path."""
    if isinstance(problem, OSError) and problem.strerror and problem.filename:
        return f"{Path(str(problem.filename)).name}: {problem.strerror}"
    return str(problem)


@dataclass(frozen=True)
class Checked:
    """One check: the report, and the two things it was made from."""

    report: Report
    agreement: read.Agreement
    stated: record.Record


def check_files(
    agreement_path: Path, record_path: Path, form: str | None, keep: Path | None = None
) -> Checked:
    """One check, with every way it can fail to run turned into one error."""
    try:
        agreement = read.read(agreement_path)
        stated = record.read(record_path)
        outcome = check(agreement, stated, form or forms.detect(agreement), keep=keep)
    except (read.UnreadableError, record.RecordError, OSError) as problem:
        raise CannotRunError(_plainly(problem)) from problem
    except forms.UnknownFormError as problem:
        raise CannotRunError(f"{agreement_path.name}: {problem}") from problem
    except (KernelRefusalError, UnexpectedVerdictError) as fault:
        raise CannotRunError(f"the kit failed; please report this: {fault}") from fault
    if not outcome.findings:
        # Nothing was checked, so there is nothing to report as matching.
        raise CannotRunError(
            f"{record_path.name}: the record states no term the kit checks on this form"
        )
    return Checked(outcome, agreement, stated)


def draft(agreement_path: Path, form: str | None) -> tuple[Draft, str]:
    """A draft record from an agreement, and the form it was read as."""
    try:
        agreement = read.read(agreement_path)
        form = form or forms.detect(agreement)
        return extract(agreement, form), form
    except (read.UnreadableError, OSError) as problem:
        raise CannotRunError(_plainly(problem)) from problem
    except forms.UnknownFormError as problem:
        raise CannotRunError(f"{agreement_path.name}: {problem}") from problem


@dataclass(frozen=True)
class Look:
    """What the kit can tell about an agreement before any check."""

    address: str
    media_type: str
    # What the words are read from when not the file itself: "PDF text".
    read_from: str
    passages: int
    form: str | None
    # Why the kit names no form, in words for a person.
    no_form: str


def inspect(agreement_path: Path) -> Look:
    """Whether the kit can read an agreement, and the form it is on."""
    try:
        agreement = read.read(agreement_path)
    except (read.UnreadableError, OSError) as problem:
        raise CannotRunError(_plainly(problem)) from problem
    try:
        form, no_form = forms.detect(agreement), ""
    except forms.UnknownFormError as problem:
        form, no_form = None, str(problem)
    layer = agreement.layer
    return Look(
        address=layer.of if layer else canonical.content_address(agreement.data),
        media_type=agreement.media_type,
        read_from=layer.called if layer else "",
        passages=len(agreement.passages),
        form=form,
        no_form=no_form,
    )


@dataclass(frozen=True)
class Pairing:
    """A folder's records and agreements, paired by name. Nothing is chosen
    for the person: a name that could pair two ways is not paired."""

    pairs: tuple[tuple[Path, Path], ...]
    # Names that could pair more than one way, each with the reason.
    unclear: tuple[tuple[Path, str], ...]
    agreements_alone: tuple[Path, ...]
    records_alone: tuple[Path, ...]
    # An agreement and a record left alone in one folder, whose names differ
    # only in punctuation, spaces or capitals. Shown, and never paired.
    nearly_alike: tuple[tuple[Path, Path], ...] = ()


def pairing(folder: Path) -> Pairing:
    """Pair every record with the agreement of the same name beside it, such
    as ``annex.json`` and ``annex.pdf``."""
    files = sorted(path for path in folder.rglob("*") if path.is_file())
    records = [path for path in files if path.suffix.lower() in RECORDS]
    agreements = [path for path in files if path.suffix.lower() in AGREEMENTS]
    by_name: dict[Path, list[Path]] = {}
    for stated in records:
        by_name.setdefault(stated.with_suffix(""), []).append(stated)
    pairs, unclear, alone, paired = [], [], [], set()
    for name, stated in by_name.items():
        beside = [path for path in agreements if path.with_suffix("") == name]
        paired.update(beside)
        if not beside:
            alone += stated
        elif len(stated) > 1:
            unclear.append((name, "more than one record has this name"))
        elif len(beside) > 1:
            unclear.append((name, "more than one agreement has this name"))
        else:
            pairs.append((beside[0], stated[0]))
    agreements_alone = tuple(path for path in agreements if path not in paired)
    return Pairing(
        tuple(pairs),
        tuple(unclear),
        agreements_alone,
        tuple(alone),
        tuple(
            (agreement, stated)
            for agreement in agreements_alone
            for stated in alone
            if agreement.parent == stated.parent
            and _letters(agreement)
            and _letters(agreement) == _letters(stated)
        ),
    )


NEARLY_ALIKE = (
    "not paired: the names differ only in punctuation, spaces or capitals. "
    "If they belong together, name them as a pair"
)


def _letters(path: Path) -> str:
    """A file's name without its ending, as letters and digits alone."""
    return re.sub(r"[\W_]+", "", path.stem).casefold()
