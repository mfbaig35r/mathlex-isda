"""Finders: where in the agreement each term is stated.

A finder reads the agreement and nothing else. It is never given the record's
values: a finder that knew the expected value could pick whichever text agrees
with it and hide a real mismatch (docs/REQUIREMENTS.md, section 3, rule 1).
A finder reports every candidate it sees and never chooses between them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from mathlex_isda.read import Agreement


@dataclass(frozen=True)
class Found:
    """One place the agreement states a term: a span of one passage."""

    passage: int
    start: int
    end: int


class Finder(Protocol):
    """Finds a term's candidates in an agreement, from the agreement alone."""

    def find(self, term_id: str, agreement: Agreement) -> list[Found]: ...
