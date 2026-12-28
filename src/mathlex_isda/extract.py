"""Draft a record from an agreement.

A draft saves typing; it is not evidence. A record drawn from an agreement
proves nothing about that agreement, so every draft is marked unreviewed, and
a check that is handed one says so (docs/REQUIREMENTS.md, section 3, rule 5).

Each value is read the way a check reads it: the finder locates the words, a
reading accepts them, and the kernel's own derivation language converts them.
A term the finder cannot locate exactly once, or whose wording has no reading,
is left out and listed.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass

from mathlex_kernel.core import canonical, derive

from mathlex_isda.bundle import normalized
from mathlex_isda.find import Finder
from mathlex_isda.find.patterns import PatternFinder
from mathlex_isda.read import Agreement
from mathlex_isda.record import STATUS
from mathlex_isda.terms import TERMS, Json, Term

UNREVIEWED = "unreviewed draft, extracted by isda-extract from"


@dataclass(frozen=True)
class Draft:
    """The values the kit could read, and the terms it left out, with why."""

    source: str
    values: dict[str, str]
    left_out: dict[str, str]

    def csv(self) -> str:
        out = io.StringIO()
        rows = csv.writer(out, lineterminator="\n")
        rows.writerow(["term", "value"])
        rows.writerow([STATUS, f"{UNREVIEWED} {self.source}"])
        rows.writerows(self.values.items())
        return out.getvalue()


def extract(agreement: Agreement, form: str, finder: Finder | None = None) -> Draft:
    """Read every term of the form that the agreement states readably."""
    finder = finder or PatternFinder()
    values: dict[str, str] = {}
    left_out: dict[str, str] = {}
    for term in TERMS.values():
        if form not in term.forms:
            continue
        value, reason = _read(term, agreement, finder, form)
        if value is None:
            left_out[term.id] = reason
        else:
            values[term.id] = value
    original = agreement.layer.of if agreement.layer else None
    source = original or canonical.content_address(agreement.data)
    return Draft(source, values, left_out)


def _read(
    term: Term, agreement: Agreement, finder: Finder, form: str
) -> tuple[str | None, str]:
    found = finder.find(term.id, agreement)
    if len(found) != 1:
        return None, "not found" if not found else "stated in more than one place"
    place = found[0]
    words = agreement.passages[place.passage].text[place.start : place.end]
    for reading in term.readings_on(form):
        spans = reading.spans(words)
        if spans is None:
            continue
        if not reading.parts:
            return None, "not stated"
        parts = {
            part.name: _converted(part.conversion, words[slice(*spans[part.group])])
            for part in reading.parts
        }
        value = reading.value(parts)
        if term.shape.fullmatch(value):
            return value, ""
        return None, "wording not read"
    return None, "wording not read"


def _converted(conversion: Json | None, words: str) -> str:
    """The words as the kernel converts them, rendered as text."""
    quote = normalized(words)
    if conversion is None:
        return quote
    result = derive.value_to_json(derive.run(conversion, derive.Scope(quote)))
    return str(next(iter(result.values())))
