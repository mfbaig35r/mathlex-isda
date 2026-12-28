"""The report: one result for every term in the record.

Only the kernel's verdict makes a term Match or Mismatch. The other results
say why a term never reached the kernel.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum

NOTICE = (
    "This is a rehearsal. It checks that a record matches the agreement for the "
    "terms listed, and warrants nothing."
)
EXPLAINED = {
    "Match": "the agreement states this value",
    "Mismatch": "the agreement states a different value",
    "Not found": "the kit could not locate the term in the agreement",
    "Not read": "the kit located the term but does not read its wording",
    "Ambiguous": "the agreement states the term in more than one place, and the "
    "places do not all match the record",
    "Blank": "the agreement has a place for this value and it is not filled in",
    "No clause found": "the kit found no such clause for this party; the note "
    "says whether the record claims there is one",
    "No currency found": "the kit found no currency it knows beside the amount",
}


class Result(StrEnum):
    MATCH = "Match"
    MISMATCH = "Mismatch"
    NOT_FOUND = "Not found"
    NOT_READ = "Not read"
    AMBIGUOUS = "Ambiguous"
    BLANK = "Blank"
    NO_CLAUSE = "No clause found"
    NO_CURRENCY = "No currency found"


@dataclass(frozen=True)
class Quote:
    """Words of the agreement, and where they are."""

    text: str
    path: tuple[str | int, ...]
    start: int
    end: int
    # The page of the PDF, when the agreement is one.
    page: int | None = None

    @property
    def location(self) -> str:
        where = " ".join(str(step) for step in self.path)
        page = f"PDF page {self.page}, " if self.page else ""
        return f"{page}{where}, characters {self.start} to {self.end}"


@dataclass(frozen=True)
class Finding:
    """What the report says about one term."""

    term: str
    result: Result
    record_value: str
    quotes: tuple[Quote, ...] = ()
    # What the words were read from when not the agreement itself: "PDF text".
    from_layer: str = ""
    note: str = ""


@dataclass(frozen=True)
class Report:
    """Every finding of one check, in the record's order."""

    form: str
    findings: tuple[Finding, ...]
    problems: tuple[str, ...] = ()
    bundle: str | None = None
    # The content addresses of the files checked: the agreement as it was
    # given (a PDF, not its text), and the record file.
    agreement: str = ""
    record: str = ""
    # Terms the kit checks on this form that the record does not state. They
    # were not checked, and a report must not hide that.
    not_in_record: tuple[str, ...] = ()

    @property
    def all_match(self) -> bool:
        """Nothing to review: every term matches and the record has no problem."""
        matched = all(finding.result is Result.MATCH for finding in self.findings)
        # A check of no terms has shown nothing, so it is never a success.
        return bool(self.findings) and matched and not self.problems

    def counts(self) -> dict[str, int]:
        return {
            result.value: count
            for result in Result
            if (count := sum(f.result is result for f in self.findings))
        }


def render(report: Report) -> str:
    """The report as text for a person."""
    lines = [f"Form: {report.form}"]
    lines += [f"Agreement: {report.agreement}"] if report.agreement else []
    lines += [f"Record: {report.record}"] if report.record else []
    lines.append("")
    for finding in report.findings:
        lines.append(_headline(finding))
        lines.extend(
            f'    agreement: "{quote.text}" ({quote.location})'
            if quote.text
            else f"    agreement: nothing stated ({quote.location})"
            for quote in finding.quotes
        )
    if report.not_in_record:
        lines += [
            "",
            "Not checked, because the record does not state them: "
            + ", ".join(report.not_in_record)
            + ".",
        ]
    if report.problems:
        lines += ["", "About the record:"]
        lines.extend(f"  - {problem}" for problem in report.problems)
    total = len(report.findings)
    noun = "term" if total == 1 else "terms"
    counts = ", ".join(f"{count} {name}" for name, count in report.counts().items())
    lines += ["", f"{total} {noun} checked: {counts or 'none'}."]
    lines.extend(
        f"  {name}: {EXPLAINED[name]}." for name in report.counts() if name != "Match"
    )
    lines.append(NOTICE)
    return "\n".join(lines) + "\n"


def as_json(report: Report) -> str:
    """The same content as data."""
    data = {
        "form": report.form,
        "notice": NOTICE,
        "bundle": report.bundle,
        "agreement": report.agreement,
        "record": report.record,
        "counts": report.counts(),
        "problems": list(report.problems),
        "not_in_record": list(report.not_in_record),
        "findings": [
            {
                "term": finding.term,
                "result": finding.result.value,
                "record": finding.record_value,
                "from_layer": finding.from_layer,
                "note": finding.note,
                "agreement": [
                    {
                        "quote": quote.text,
                        "path": list(quote.path),
                        "start": quote.start,
                        "end": quote.end,
                        "page": quote.page,
                    }
                    for quote in finding.quotes
                ],
            }
            for finding in report.findings
        ],
    }
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def _headline(finding: Finding) -> str:
    result = finding.result.value
    if finding.result is Result.MATCH and finding.from_layer:
        result = f"Match, from {finding.from_layer}"
    note = f" ({finding.note})" if finding.note else ""
    return f"{finding.term}: {result}{note}. Record: {finding.record_value}"
