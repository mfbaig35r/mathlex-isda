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

from mathlex_kernel.core import canonical

from mathlex_isda import bundle
from mathlex_isda.find import Finder, Found, after_name
from mathlex_isda.find.patterns import PatternFinder
from mathlex_isda.read import Agreement
from mathlex_isda.record import Record
from mathlex_isda.report import Finding, Quote, Report, Result
from mathlex_isda.terms import AMOUNT_CURRENCIES, TERMS, Json, Term

MISMATCH_CODE = "core.claim.value"
TEXT_LAYER = "text_layer"
# A place left to fill in: a row of dots or a line, or nothing at all.
UNFILLED = re.compile(r"\s*(?:[._\u2026]|$)")
# Space the kernel's normalizations do not fold. Words holding any are not read.
ODD_SPACE = re.compile(r"[^\S \t\n\u00a0]")
NAMES = ("party_a", "party_b")
# How the parts a term is checked in are named to a person.
PART_NAMES = {"meridiem": "a.m. or p.m.", "hour24": "hour"}


class UnexpectedVerdictError(Exception):
    """The kernel found a fault that is not a mismatch between the record and
    the agreement. This is a fault in the kit, never a result to report."""


@dataclass(frozen=True)
class Located:
    """A term before the kernel sees it: where it was found, and either the
    claims to make for each place or the reason there are none."""

    found: tuple[Found, ...]
    candidates: tuple[tuple[bundle.Citation, ...], ...] = ()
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
    finder = finder or PatternFinder()
    problems += _currencies_left_out(agreement, asked, form, finder)
    places = locate(agreement, list(asked), finder)
    located = {
        term_id: _prepare(
            TERMS[term_id], asked[term_id], places[term_id], agreement, form
        )
        for term_id in asked
    }
    # A term stated in several places is checked in every one of them. A
    # claim has one place, so each further place goes in a bundle of its own.
    rounds = max((len(term.candidates) for term in located.values()), default=0)
    decided = []
    address = None
    for number in range(max(rounds, 1)):
        citations = [
            citation
            for term in located.values()
            if number < len(term.candidates)
            for citation in term.candidates[number]
        ]
        folder = keep if number == 0 or keep is None else keep / f"place-{number + 1}"
        verdict = bundle.verdict(
            bundle.build(form, asked, citations, agreement), folder
        )
        decided.append(_decided(verdict))
        address = address or str(verdict["bundle"])
    findings = tuple(
        _finding(term_id, asked[term_id], located[term_id], decided, agreement)
        for term_id in asked
    )
    original = agreement.layer.of if agreement.layer else None
    return Report(
        form,
        findings,
        tuple(problems),
        address,
        not_in_record=tuple(
            term.id
            for term in TERMS.values()
            if form in term.forms and term.id not in record.values
        ),
        agreement=original or canonical.content_address(agreement.data),
        record=record.source,
    )


def _currencies_left_out(
    agreement: Agreement, asked: dict[str, str], form: str, finder: Finder
) -> list[str]:
    """An amount is checked as a number, and its currency as a term of its
    own. A record that states the amount and not the currency leaves half of
    it unchecked: 250,000 matches whether the agreement says dollars or
    euros. Where the agreement writes a currency there, the report says so.
    An amount of nothing has no currency worth checking, as in a record."""
    left_out = []
    for term_id, value in asked.items():
        currency = TERMS.get(f"{term_id}.currency")
        if currency is None or form not in currency.forms or currency.id in asked:
            continue
        if not value.isdigit() or int(value) == 0:
            continue
        written = finder.find(currency.id, agreement)
        if any(place.end > place.start for place in written):
            left_out.append(
                f"{term_id}: the agreement writes a currency beside this amount "
                "and the record states none, so the currency was not checked"
            )
    return left_out


def locate(
    agreement: Agreement, term_ids: list[str], finder: Finder
) -> dict[str, list[Found]]:
    """Ask the finder for each term. It receives names, never values."""
    return {term_id: finder.find(term_id, agreement) for term_id in term_ids}


def _prepare(
    term: Term, value: str, found: list[Found], agreement: Agreement, form: str
) -> Located:
    """Decide whether a term can go to the kernel, from where it was found and
    how the agreement words it. The record's value is used only to fill in the
    claims; it never changes which words are quoted."""
    places = tuple(found)
    if not found:
        return Located(places, result=Result.NOT_FOUND)
    read = [_read(term, value, place, agreement, form) for place in found]
    if len(found) == 1 and isinstance(read[0], Result):
        return Located(places, result=read[0])
    if any(isinstance(reading, Result) for reading in read):
        # Stated more than once, and not every place can be read.
        return Located(places, result=Result.AMBIGUOUS)
    return Located(places, candidates=tuple(read))


def _read(
    term: Term, value: str, place: Found, agreement: Agreement, form: str
) -> tuple[bundle.Citation, ...] | Result:
    """The claims for one place a term is stated, or why there are none."""
    words = _quote(place, agreement).text
    if ODD_SPACE.search(words):
        return Result.NOT_READ
    for reading in term.readings_on(form):
        spans = reading.spans(words)
        if spans is None:
            continue
        if not reading.parts:
            return _unset(term.id, place, agreement)
        return tuple(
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
    return Result.NOT_READ


def _finding(
    term_id: str,
    value: str,
    located: Located,
    decided: list[dict[str, tuple[Result, bool]]],
    agreement: Agreement,
) -> Finding:
    quotes = tuple(_quote(found, agreement) for found in located.found)
    if located.result is not None:
        note = _silence(term_id, value, located.result)
        return Finding(term_id, located.result, value, quotes, note=note)
    parts = [
        [decided[number][citation.claim_id] for citation in citations]
        for number, citations in enumerate(located.candidates)
    ]
    matched = [all(result is Result.MATCH for result, _ in place) for place in parts]
    layered = any(layer for place in parts for _, layer in place)
    from_layer = agreement.layer.called if layered and agreement.layer else ""
    if len(matched) > 1:
        # Every place says what the record says, or the term is ambiguous.
        result = Result.MATCH if all(matched) else Result.AMBIGUOUS
        return Finding(term_id, result, value, quotes, from_layer)
    result = Result.MATCH if matched[0] else Result.MISMATCH
    notes = []
    if not matched[0] and len(parts[0]) > 1:
        # A term checked in parts: say which parts differ, and no more.
        differing = [
            PART_NAMES.get(part, part)
            for citation, (decision, _) in zip(
                located.candidates[0], parts[0], strict=True
            )
            if decision is not Result.MATCH
            for part in [citation.claim_id.removeprefix(f"{term_id}.")]
        ]
        notes.append(f"differs in: {', '.join(differing)}")
    if term_id in NAMES:
        shown = bundle.normalized(quotes[0].text)
        if not matched[0] and _same_but_for_an_ending(value, shown):
            notes.append(f"differs: check the name ({_name_difference(value, shown)})")
        elif matched[0] and shown != bundle.normalized(value):
            notes.append("capitals differ")
        added = _after(located.found[0], agreement)
        if added:
            notes.append(f"the agreement adds: {added}")
    note = "; ".join(notes)
    return Finding(term_id, result, value, quotes, from_layer, note)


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


def _unset(term_id: str, place: Found, agreement: Agreement) -> Result:
    """Which kind of silence a place holds. A blank where a value belongs, an
    optional clause the kit did not find and an amount with no currency beside
    it are different things to a person. The record's value plays no part."""
    if term_id.endswith(".zero_on_event"):
        return Result.NO_CLAUSE
    if term_id.endswith(".currency"):
        after = agreement.passages[place.passage].text[place.end :]
        # The finder quotes a currency only beside an amount that is filled
        # in, so one printed here stands before a blank.
        printed = after.lower().startswith(tuple(AMOUNT_CURRENCIES))
        if not printed and not UNFILLED.match(after):
            return Result.NO_CURRENCY
    return Result.BLANK


def _silence(term_id: str, value: str, result: Result) -> str:
    """What to add where the agreement sets no value: whether the record
    agrees that there is no clause, and what is blank when it is not the term
    itself."""
    if result is Result.NO_CLAUSE:
        return f"the record says there is {'one' if value == 'true' else 'none'}"
    if result is Result.BLANK and term_id.endswith(".currency"):
        return "the amount it belongs to is blank"
    return ""


def _after(found: Found, agreement: Agreement) -> str:
    """What the agreement says of a party straight after its name."""
    return after_name(agreement.passages[found.passage].text, found.end)


def _quote(found: Found, agreement: Agreement) -> Quote:
    passage = agreement.passages[found.passage]
    text = passage.text[found.start : found.end]
    return Quote(text, passage.path, found.start, found.end, passage.page)


def _same_but_for_an_ending(one: str, other: str) -> bool:
    """Two names where one only adds to the end of the other, or that differ
    only in case and punctuation: "Zenith Capital Holdings" and "Zenith Capital
    Holdings Ltd."."""
    a, b = (re.sub(r"[^a-z0-9]+", " ", name.lower()).strip() for name in (one, other))
    return bool(a and b) and (a.startswith(b) or b.startswith(a))


def _name_difference(record: str, agreement: str) -> str:
    """What differs between two names that are the same but for an ending."""

    def keys(words: list[str]) -> list[str]:
        return [re.sub(r"[^a-z0-9]+", "", word.lower()) for word in words]

    ours, theirs = record.split(), agreement.split()
    shared = min(len(ours), len(theirs))
    if keys(ours[:shared]) != keys(theirs[:shared]):
        return "the endings differ"
    if len(theirs) > shared:
        return f'only the agreement has "{" ".join(theirs[shared:])}"'
    if len(ours) > shared:
        return f'only the record has "{" ".join(ours[shared:])}"'
    return "only punctuation or capitals differ"
