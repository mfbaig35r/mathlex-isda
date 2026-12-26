"""One check: an agreement and a record in, a report out.

The order matters. The finder runs first and is given term names only, never
the record's values. A term goes to the kernel only when the finder located it
exactly once, in wording its conversion reads. The kernel alone decides whether
it matches.
"""

from __future__ import annotations

from pathlib import Path

from mathlex_isda import bundle
from mathlex_isda.find import Finder, Found
from mathlex_isda.find.patterns import PatternFinder
from mathlex_isda.read import Agreement
from mathlex_isda.record import Record
from mathlex_isda.report import Finding, Quote, Report, Result
from mathlex_isda.terms import TERMS, Json

MISMATCH_CODE = "core.claim.value"
TEXT_LAYER = "text_layer"


class UnexpectedVerdictError(Exception):
    """The kernel found a fault that is not a mismatch between the record and
    the agreement. This is a fault in the kit, never a result to report."""


def check(
    agreement: Agreement,
    record: Record,
    form: str,
    finder: Finder | None = None,
    keep: Path | None = None,
) -> Report:
    """Check every term of the record against the agreement."""
    located = locate(agreement, list(record), finder or PatternFinder())
    early = {
        term_id: _before_kernel(term_id, found, agreement)
        for term_id, found in located.items()
    }
    citations = [
        bundle.Citation(TERMS[term_id], located[term_id][0])
        for term_id, result in early.items()
        if result is None
    ]
    verdict = bundle.verdict(bundle.build(form, record, citations, agreement), keep)
    decided = _decided(verdict)
    findings = tuple(
        Finding(
            term=term_id,
            result=early[term_id] or decided[term_id][0],
            record_value=value,
            quotes=tuple(_quote(found, agreement) for found in located[term_id]),
            from_pdf_text=early[term_id] is None and decided[term_id][1],
        )
        for term_id, value in record.items()
    )
    return Report(form, findings, str(verdict["bundle"]))


def locate(
    agreement: Agreement, term_ids: list[str], finder: Finder
) -> dict[str, list[Found]]:
    """Ask the finder for each term. It receives names, never values."""
    return {term_id: finder.find(term_id, agreement) for term_id in term_ids}


def _before_kernel(
    term_id: str, found: list[Found], agreement: Agreement
) -> Result | None:
    """The result of a term that cannot go to the kernel, or None if it can."""
    if not found:
        return Result.NOT_FOUND
    if len(found) > 1:
        return Result.AMBIGUOUS
    if not TERMS[term_id].reads(_quote(found[0], agreement).text):
        return Result.NOT_READ
    return None


def _decided(verdict: dict[str, Json]) -> dict[str, tuple[Result, bool]]:
    """Each claim's result as the kernel decided it, and whether the claim
    rests on a PDF's text layer."""
    faults = [*verdict["failures"]]
    decided: dict[str, tuple[Result, bool]] = {}
    for document in verdict["documents"]:
        faults += document["failures"]
        for certificate in document["certificates"]:
            codes = {failure["code"] for failure in certificate["failures"]}
            if codes - {MISMATCH_CODE}:
                faults += certificate["failures"]
            result = Result.MISMATCH if codes else Result.MATCH
            layered = TEXT_LAYER in certificate["capped_by"]
            decided[certificate["claim"]] = (result, layered)
    if faults:
        reasons = "; ".join(f"{f['code']}: {f['message']}" for f in faults)
        raise UnexpectedVerdictError(f"the kernel reported: {reasons}")
    return decided


def _quote(found: Found, agreement: Agreement) -> Quote:
    passage = agreement.passages[found.passage]
    text = passage.text[found.start : found.end]
    return Quote(text, passage.path, found.start, found.end)
