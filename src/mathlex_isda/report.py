"""The report: one result for every term in the record.

Only the kernel's verdict makes a term Match or Mismatch. The other results
say why a term never reached the kernel.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

NOTICE = (
    "This is a rehearsal. It checks that a record matches the agreement for the "
    "terms listed, and warrants nothing."
)


class Result(StrEnum):
    MATCH = "Match"
    MISMATCH = "Mismatch"
    NOT_FOUND = "Not found"
    NOT_READ = "Not read"
    AMBIGUOUS = "Ambiguous"
    NOT_STATED = "Not stated"


@dataclass(frozen=True)
class Quote:
    """Words of the agreement, and where they are."""

    text: str
    path: tuple[str | int, ...]
    start: int
    end: int

    @property
    def location(self) -> str:
        where = " ".join(str(step) for step in self.path)
        return f"{where}, characters {self.start} to {self.end}"


@dataclass(frozen=True)
class Finding:
    """What the report says about one term."""

    term: str
    result: Result
    record_value: str
    quotes: tuple[Quote, ...] = ()
    from_pdf_text: bool = False


@dataclass(frozen=True)
class Report:
    """Every finding of one check, in the record's order."""

    form: str
    findings: tuple[Finding, ...]
    verdict: str | None = None

    @property
    def all_match(self) -> bool:
        return all(finding.result is Result.MATCH for finding in self.findings)


def render(report: Report) -> str:
    """The report as text for a person."""
    lines = [f"Form: {report.form}", ""]
    for finding in report.findings:
        lines.append(_headline(finding))
        lines.extend(
            f'    agreement: "{quote.text}" ({quote.location})'
            for quote in finding.quotes
        )
    counts = ", ".join(
        f"{count} {result.value}"
        for result in Result
        if (count := sum(f.result is result for f in report.findings))
    )
    total = len(report.findings)
    noun = "term" if total == 1 else "terms"
    lines += ["", f"{total} {noun} in the record: {counts or 'none'}."]
    lines.append(NOTICE)
    return "\n".join(lines) + "\n"


def _headline(finding: Finding) -> str:
    result = finding.result.value
    if finding.result is Result.MATCH and finding.from_pdf_text:
        result = "Match, from PDF text"
    return f"{finding.term}: {result}. Record: {finding.record_value}"
