"""The term list: each term's name, its kind, and how the agreement's words
become the record's value.

A conversion is a derivation in the kernel's language. It runs inside the
kernel on the words quoted from the agreement, so the kit never decides what a
quote means.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

type Json = dict[str, Json] | list[Json] | str | int | bool | None

QUOTE: Json = {"quote": True}
AMOUNT = "finance.isda.amount"

FORMS = ("csa-1994-ny", "csa-2016-vm-ny")

# The wordings core.integer reads as a whole amount: digits, grouped in threes
# or not at all, with no cents or zero cents.
WHOLE_AMOUNT = re.compile(r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.0+)?")


def operation(name: str, *arguments: Json, **options: Json) -> Json:
    """One call of a kernel operation, such as ``core.integer``."""
    call: dict[str, Json] = {"op": f"core.{name}", "args": list(arguments)}
    if options:
        call["opts"] = options
    return call


@dataclass(frozen=True)
class Term:
    """One term the kit checks."""

    id: str
    kind: str
    conversion: Json | None

    def value(self, shown: str) -> Json:
        """The record's value as a claim carries it."""
        return int(shown) if self.kind == AMOUNT else shown

    def reads(self, quote: str) -> bool:
        """Whether the conversion covers this wording. Where it does not, the
        kit writes no claim and reports Not read (section 3, rule 7)."""
        return self.kind != AMOUNT or WHOLE_AMOUNT.fullmatch(quote) is not None


# Whole amounts go through core.integer: it reads "100,000" and "100,000.00" as
# 100000. core.number would keep the decimals and fail against a whole record
# value (docs/REQUIREMENTS.md, section 8).
TERMS: dict[str, Term] = {
    term.id: term
    for term in (Term("mta.party_a", AMOUNT, operation("integer", QUOTE)),)
}
