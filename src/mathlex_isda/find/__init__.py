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

    def passage_span(self, position: int) -> tuple[int, int]:
        """Where the passage that holds a position starts and ends. A passage
        of plain text can hold line breaks, so a line is not a passage."""
        if not self.starts:
            return 0, 0
        index = bisect_right(self.starts, position) - 1
        return self.starts[index], self.starts[index] + self._lengths[index]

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
# The same title on a line of its own inside a longer passage.
TITLE_LINE = re.compile(
    r"^[ \t]*(?:(?:19|20)\d\d[ \t]+)?(?:ISDA(?:\(R\)|\u00ae)?[ \t]+)?"
    r"credit[ \t]+support[ \t]+annex[ \t]*$",
    re.I | re.M,
)
# The line that opens an annex's elections, on its own.
ELECTIONS = re.compile(
    r"\s*(?:paragraph\s+1[13]\.?\s*[-\u2013\u2014:.]?\s*)?elections\s+and\s+variables\.?\s*",
    re.I,
)
BEFORE_TITLE, AFTER_TITLE = 8, 25
# The longest passage that can be a line of a heading before its title.
HEADING_LINE = 300
# A full form runs a few hundred passages from its title to its elections.
TITLE_TO_ELECTIONS = 600
# How far past its start an annex is read for what form it is.
ANNEX_LENGTH = 600


def starts_of(agreement: Agreement) -> tuple[list[int], bool]:
    """Where the annex's headings are, and whether they are titles.

    An annex may be the whole file, or sit inside a larger document. It is
    found by its own lines: each title, "Credit Support Annex", that comes
    before its elections, or failing that the line that opens the elections,
    "Paragraph 13. Elections and Variables", or Paragraph 11 in an English
    law annex. With neither, the passage that
    holds the title on a line of its own, and failing that the top. A full
    form can carry its title twice: once at its head and once more before the
    elections."""
    passages = agreement.passages
    titles = [
        index
        for index, passage in enumerate(passages)
        if len(passage.text) <= TITLE_LENGTH and TITLE.match(passage.text)
    ]
    elections = next(
        (i for i, passage in enumerate(passages) if ELECTIONS.fullmatch(passage.text)),
        None,
    )
    if elections is None:
        if titles:
            return titles[:1], True
        # A filing whose text is not split into lines: the title is a line
        # inside a long passage. The annex starts at that passage. Without
        # this the annex would be taken to start at the top of the file, and
        # a confirmation before it would be read as the annex's heading.
        inside = [
            i for i, passage in enumerate(passages) if TITLE_LINE.search(passage.text)
        ]
        return (inside[:1], True) if inside else ([0], False)
    near = range(max(0, elections - TITLE_TO_ELECTIONS), elections + 1)
    before = [t for t in titles if t in near]
    if before:
        return before, True
    # A plain text filing can run the title on from the line above it, with
    # no blank line between: the title is then a line inside its passage.
    inside = [i for i in near if TITLE_LINE.search(passages[i].text)]
    return (inside[:1], True) if inside else ([elections], False)


def start_of(agreement: Agreement) -> tuple[int, bool]:
    """Where the annex starts: its first heading."""
    starts, titled = starts_of(agreement)
    return starts[0], titled


def heading_start(agreement: Agreement, start: int) -> int:
    """The first line of the heading that an annex's title sits in.

    A heading's lines may come before its title: "Elections and Variables to
    the Credit Support Annex dated as of ... between", then the names. They
    are short. A long passage before the title is not a line of the heading;
    it is whatever came before the annex, such as a confirmation, and nothing
    in it is the annex's. So the heading reaches back over short lines only,
    and stops at the first long one. Without this, a filing whose text is not
    split into lines gives up its whole first pages as "the heading"."""
    first = start
    for index in range(start - 1, max(-1, start - BEFORE_TITLE - 1), -1):
        if len(agreement.passages[index].text) > HEADING_LINE:
            break
        first = index
    return first


def headings(agreement: Agreement) -> list[Flat]:
    """The headings of the annex: the lines around each, where the form, the
    parties and the dates are named. Headings that run into each other are
    read as one."""
    starts, _ = starts_of(agreement)
    spans: list[list[int]] = []
    for start in starts:
        first, last = heading_start(agreement, start), start + AFTER_TITLE
        if spans and first <= spans[-1][1]:
            spans[-1][1] = last
        else:
            spans.append([first, last])
    return [Flat(agreement, first, last) for first, last in spans]


def body(agreement: Agreement) -> Flat:
    """The annex from its heading on. What comes before it in a larger
    document is not the annex."""
    start, _ = start_of(agreement)
    return Flat(agreement, heading_start(agreement, start))


# Words that follow a party's name in a heading and are not part of it: what
# kind of body it is, or the capacity it acts in. A closed list. A name is
# quoted up to these words, and a report shows them beside the name.
AFTER_A_NAME = re.compile(
    r"""[,;]?\s+(?:
        (?:established|created)\s+(?:as|under|in|pursuant\s+to)\b
      | (?:duly\s+)?(?:organi[sz]ed|incorporated|formed|chartered)\s+(?:and\s+existing\s+)?(?:under|in|as)\b
      | an?\s+(?:[A-Za-z.]+\s+){0,4}?(?:corporation|company|partnership|trust|bank|
            association|society|division|branch|fund)\b
      | not\s+(?:in\s+its\s+|in\s+their\s+)?individual(?:ly)?\b
      | not\s+in\s+its\s+(?:own|personal)\b
      | (?:but\s+)?solely\s+(?:as|in)\b
      | acting\s+(?:in|as|through|solely|by|for|on)\b
      | as\s+(?:trustee|agent|owner\s+trustee|indenture\s+trustee|securities\s+administrator|
            supplemental\s+interest\s+trust\s+trustee|general\s+partner|investment\s+manager)\b
      | by\s+(?=[A-Z])
      | on\s+behalf\s+of\b
      | in\s+its\s+capacity\b
      | with\s+company\s+number\b
    )""",
    re.VERBOSE | re.IGNORECASE,
)
CLOSES_A_NAME = " \t\n\u00a0,;"


def name_end(text: str, start: int, end: int) -> int:
    """Where a name ends inside the words quoted for it: before any words
    that describe the party, and before a comma that only ends the line."""
    described = AFTER_A_NAME.search(text, start, end)
    if described is not None and described.start() > start:
        end = described.start()
    while end > start and text[end - 1] in CLOSES_A_NAME:
        end -= 1
    return end


def after_name(text: str, end: int, limit: int = 160) -> str:
    """The words that describe a party straight after its name, if any."""
    described = AFTER_A_NAME.match(text, end)
    if described is None:
        return ""
    stop = re.compile('[(\u201c"]|\n\n').search(text, described.end())
    words = text[end : stop.start() if stop else len(text)]
    return " ".join(words.strip(CLOSES_A_NAME + ".").split())[:limit].rstrip(" ,;")
