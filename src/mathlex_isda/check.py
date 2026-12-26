"""One check: an agreement and a record in, a report out.

The order matters. The finder runs first and is given term names only, never
the record's values. A term goes to the kernel only when the finder located it
exactly once, in wording one of its readings accepts. The kernel alone decides
whether it matches.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from mathlex_isda import bundle
from mathlex_isda.find import Finder, Found
from mathlex_isda.find.patterns import PatternFinder
from mathlex_isda.read import Agreement
from mathlex_isda.record import Record
from mathlex_isda.report import Finding, Quote, Report, Result
from mathlex_isda.terms import TERMS, Json, Term

MISMATCH_CODE = "core.claim.value"
TEXT_LAYER = "text_layer"
# Space the kernel's normalizations do not fold. Words holding any are not read.
ODD_SPACE = re.compile(r"[^\S \t\n\u00a0]")
NAMES = ("party_a", "party_b")


class UnexpectedVerdictError(Exception):
    """The kernel found a fault that is not a mismatch between the record and
    the agreement. This is a fault in the kit, never a result to report."""


@dataclass(frozen=True)
class Located:
    """A term before the kernel sees it: where it was found, and either the
    claims to make or the reason there are none."""

    found: tuple[Found, ...]
    citations: tuple[bundle.Citation, ...] = ()
    result: Result | None = None


def check(
    agreement: Agreement,
    record: Record,
    form: str,
    finder: Finder | None = None,
    keep: Path | None = None,
) -> Report:
    """Check every term of the record against the agreement."""
    asked = {t: v for t, v in record.values.items() if form in TERMS[t].forms}
    problems = [
        *record.problems,
        *(
            f"{term_id}: not a term of this form; it was not checked"
            for term_id in record.values
            if term_id not in asked
        ),
    ]
    places = locate(agreement, list(asked), finder or PatternFinder())
    located = {
        term_id: _prepare(TERMS[term_id], asked[term_id], places[term_id], agreement)
        for term_id in asked
    }
    citations = [c for term in located.values() for c in term.citations]
    built = bundle.build(form, asked, citations, agreement)
    verdict = bundle.verdict(built, keep)
    decided = _decided(verdict)
    findings = tuple(
        _finding(term_id, asked[term_id], located[term_id], decided, agreement)
        for term_id in asked
    )
    return Report(form, findings, tuple(problems), str(verdict["bundle"]))


def locate(
    agreement: Agreement, term_ids: list[str], finder: Finder
) -> dict[str, list[Found]]:
    """Ask the finder for each term. It receives names, never values."""
    return {term_id: finder.find(term_id, agreement) for term_id in term_ids}


def _prepare(
    term: Term, value: str, found: list[Found], agreement: Agreement
) -> Located:
    """Decide whether a term can go to the kernel, from where it was found and
    how the agreement words it. The record's value is used only to fill in the
    claims; it never changes which words are quoted."""
    places = tuple(found)
    if not found:
        return Located(places, result=Result.NOT_FOUND)
    if len(found) > 1:
        return Located(places, result=Result.AMBIGUOUS)
    place = found[0]
    words = _quote(place, agreement).text
    if ODD_SPACE.search(words):
        return Located(places, result=Result.NOT_READ)
    for reading in term.readings:
        spans = reading.spans(words)
        if spans is None:
            continue
        if not reading.parts:
            return Located(places, result=Result.NOT_STATED)
        citations = tuple(
            bundle.Citation(
                part.claim_id(term.id),
                part.of_record(value),
                Found(
                    place.passage,
                    place.start + spans[part.group][0],
                    place.start + spans[part.group][1],
                ),
                part.conversion,
                part.fold_case,
            )
            for part in reading.parts
        )
        return Located(places, citations)
    return Located(places, result=Result.NOT_READ)


def _finding(
    term_id: str,
    value: str,
    located: Located,
    decided: dict[str, tuple[Result, bool]],
    agreement: Agreement,
) -> Finding:
    quotes = tuple(_quote(found, agreement) for found in located.found)
    if located.result is not None:
        return Finding(term_id, located.result, value, quotes)
    parts = [decided[citation.claim_id] for citation in located.citations]
    mismatch = any(result is Result.MISMATCH for result, _ in parts)
    result = Result.MISMATCH if mismatch else Result.MATCH
    note = ""
    if term_id in NAMES:
        shown = bundle.normalized(quotes[0].text)
        if mismatch and _same_but_for_an_ending(value, shown):
            note = "differs: check the name"
        elif not mismatch and shown != bundle.normalized(value):
            note = "capitals differ"
    return Finding(term_id, result, value, quotes, any(p[1] for p in parts), note)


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


def _same_but_for_an_ending(one: str, other: str) -> bool:
    """Two names where one only adds to the end of the other, or that differ
    only in case and punctuation: "Zenith Capital Holdings" and "Zenith Capital
    Holdings Ltd."."""
    a, b = (re.sub(r"[^a-z0-9]+", " ", name.lower()).strip() for name in (one, other))
    return bool(a and b) and (a.startswith(b) or b.startswith(a))
