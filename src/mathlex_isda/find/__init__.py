"""Finders: where in the agreement each term is stated.

A finder reads the agreement and nothing else. It is never given the record's
values: a finder that knew the expected value could pick whichever text agrees
with it and hide a real mismatch (docs/REQUIREMENTS.md, section 3, rule 1).
A finder reports every candidate it sees and never chooses between them.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass
from typing import Protocol

from mathlex_isda.read import Agreement


@dataclass(frozen=True)
class Found:
    """One place the agreement states a term: a span of one passage. An empty
    span marks where a value would be and is not."""

    passage: int
    start: int
    end: int


class Finder(Protocol):
    """Finds a term's candidates in an agreement, from the agreement alone."""

    def find(self, term_id: str, agreement: Agreement) -> list[Found]: ...


# A passage that is only a page number, as a filing puts between two pages.
PAGE_NUMBER = re.compile(
    r"\s*(?:-\s*)?(?:page\s+)?\d{1,3}(?:\s+of\s+\d{1,3})?(?:\s*-)?\s*", re.I
)


class Flat:
    """An agreement's passages as one text, one passage per line, so a pattern
    can follow a sentence across a page break. Page numbers are left out. A
    value must still sit inside one passage, because a quote cannot cross
    passages."""

    def __init__(
        self, agreement: Agreement, start: int = 0, stop: int | None = None
    ) -> None:
        kept = [
            (index, passage.text)
            for index, passage in enumerate(agreement.passages[:stop])
            if index >= start and not PAGE_NUMBER.fullmatch(passage.text)
        ]
        self.passages = kept
        self.text = "\n".join(text for _, text in kept)
        self._passages = [index for index, _ in kept]
        self._lengths = [len(text) for _, text in kept]
        self.starts: list[int] = []
        position = 0
        for length in self._lengths:
            self.starts.append(position)
            position += length + 1

    def found(self, start: int, end: int) -> Found | None:
        """The span as a place in one passage, or None when it crosses two."""
        if not self.starts:
            return None
        index = bisect_right(self.starts, start) - 1
        offset = self.starts[index]
        if end - offset > self._lengths[index]:
            return None
        return Found(self._passages[index], start - offset, end - offset)


# The title of an annex, as the line that opens its heading.
TITLE = re.compile(
    r"\s*(?:(?:19|20)\d\d\s+)?(?:ISDA\s+)?credit\s+support\s+annex\b", re.I
)
TITLE_LENGTH = 120
BEFORE_TITLE, AFTER_TITLE = 8, 25


def heading(agreement: Agreement) -> Flat:
    """The heading of the annex: the lines around its title, where the form,
    the parties and the dates are named. An annex may sit inside another
    document, so the heading is found by the title, not taken from the top."""
    title = next(
        (
            index
            for index, passage in enumerate(agreement.passages)
            if len(passage.text) <= TITLE_LENGTH and TITLE.match(passage.text)
        ),
        0,
    )
    return Flat(agreement, max(0, title - BEFORE_TITLE), title + AFTER_TITLE)
