"""Finders: where in the agreement each term is stated.

A finder reads the agreement and nothing else. It is never given the record's
values: a finder that knew the expected value could pick whichever text agrees
with it and hide a real mismatch (docs/REQUIREMENTS.md, section 3, rule 1).
A finder reports every candidate it sees and never chooses between them.
"""

from __future__ import annotations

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


class Flat:
    """An agreement's passages as one text, one passage per line, so a pattern
    can follow a sentence across a page break. A value must still sit inside
    one passage, because a quote cannot cross passages."""

    def __init__(self, agreement: Agreement, passages: int | None = None) -> None:
        texts = [passage.text for passage in agreement.passages[:passages]]
        self.text = "\n".join(texts)
        self.starts: list[int] = []
        position = 0
        for passage in texts:
            self.starts.append(position)
            position += len(passage) + 1
        self._lengths = [len(passage) for passage in texts]

    def found(self, start: int, end: int) -> Found | None:
        """The span as a place in one passage, or None when it crosses two."""
        if not self.starts:
            return None
        index = bisect_right(self.starts, start) - 1
        offset = self.starts[index]
        if end - offset > self._lengths[index]:
            return None
        return Found(index, start - offset, end - offset)
