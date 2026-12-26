"""The default finder: fixed patterns over the agreement's own words.

Each pattern's one group is the value to quote. For an amount the group stops
at the digits, because that is what the kernel's conversion reads.
"""

from __future__ import annotations

import re

from mathlex_isda.find import Found
from mathlex_isda.read import Agreement

# Digits with grouping commas, not ending on a comma, and cents when shown. A
# scale word after the digits ("3 million") is another wording: no match here.
AMOUNT = r"(\d(?:[\d,]*\d)?(?:\.\d+)?)(?![\d,.]*\d| ?(?i:thousand|million|billion))"
CURRENCY = r"(?:USD ?|U\.S\.\$ ?|\$ ?)?"
QUOTE_MARK = '[\u201d"]'

PATTERNS: dict[str, tuple[re.Pattern[str], ...]] = {
    "mta.party_a": (
        re.compile(
            rf"Minimum Transfer Amount{QUOTE_MARK} means,? with respect to "
            rf"Party A:? ?{CURRENCY}{AMOUNT}"
        ),
    ),
}


class PatternFinder:
    """Finds terms with the patterns above."""

    def find(self, term_id: str, agreement: Agreement) -> list[Found]:
        return [
            Found(index, *match.span(1))
            for index, passage in enumerate(agreement.passages)
            for pattern in PATTERNS.get(term_id, ())
            for match in pattern.finditer(passage.text)
        ]
