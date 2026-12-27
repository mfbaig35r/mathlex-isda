"""Which form an agreement is on, from its heading.

The kit reads two forms, both under New York law: the 1994 Credit Support
Annex and the 2016 Credit Support Annex for Variation Margin. Anything else is
refused with a reason, because a term read on the wrong form is a wrong
reading.
"""

from __future__ import annotations

import re

from mathlex_isda.find import ANNEX_LENGTH, BEFORE_TITLE, Flat, start_of
from mathlex_isda.find import headings as headings_of
from mathlex_isda.read import Agreement
from mathlex_isda.terms import CSA_1994, CSA_2016_VM

ANNEX = re.compile(r"credit\s+support\s+annex", re.IGNORECASE)
VARIATION_MARGIN = re.compile(
    r"credit\s+support\s+annex\s+for\s+variation\s+margin", re.IGNORECASE
)
NEW_YORK = re.compile(r"new\s+york\s+law", re.IGNORECASE)
# The New York annex creates a security interest and names its parties Pledgor
# and Secured Party. The English one transfers title and names them Transferor
# and Transferee. Used only when the heading does not name the law.
PLEDGE = re.compile(r"\bPledgor\b[\s\S]*\bSecured\s+Party\b")
# An exhibit with no heading still opens its elections in the form's words.
ELECTIONS = re.compile(
    r"Paragraph\s+13\.?\s+Elections\s+and\s+Variables", re.IGNORECASE
)
# The 2016 form marks its terms "(VM)" throughout; an initial margin form "(IM)".
MARGIN_VM = re.compile(r"\(VM\)")
MARGIN_IM = re.compile(r"\(IM\)")
VM_MENTIONS = 3
TITLE_TRANSFER = re.compile(r"\bTransferor\b")
# What the kit does not read, and how to say so. A PDF's text can lose its
# spaces ("CREDITSUPPORT DEED"), so these do not insist on them.
OTHER_FORMS = (
    (r"credit\s*support\s*deed", "a Credit Support Deed"),
    (r"(?:annex|deed)\s+for\s+initial\s+margin|\(IM\)", "an initial margin document"),
    (r"subject\s*to\s*english\s*law", "an English law document"),
    (r"subject\s*to\s*japanese\s*law", "a Japanese law document"),
    (r"collateral\s+transfer\s+agreement", "a collateral transfer agreement"),
    (r"^\W*security\s+agreement", "a security agreement"),
)
READS = (
    "The kit reads the 1994 Credit Support Annex and the 2016 Credit Support "
    "Annex for Variation Margin, both under New York law."
)


class UnknownFormError(Exception):
    """The agreement is not on a form the kit reads, or does not say."""


def detect(agreement: Agreement) -> str:
    """The form the annex's heading names. Where an annex has no title, as
    when an exhibit begins at its elections, the form its own words show."""
    heading = "\n".join(flat.text for flat in headings_of(agreement))
    start, titled = start_of(agreement)
    first = max(0, start - BEFORE_TITLE)
    annex = Flat(agreement, first, first + ANNEX_LENGTH).text
    for pattern, what in OTHER_FORMS:
        if re.search(pattern, heading, re.IGNORECASE | re.MULTILINE):
            raise UnknownFormError(f"this looks like {what}. {READS}")
    if not ANNEX.search(heading) and not ELECTIONS.search(heading):
        raise UnknownFormError(
            f"the heading does not name a Credit Support Annex. {READS} "
            "If this is one of them, say which with --form."
        )
    pledge = PLEDGE.search(annex) and not TITLE_TRANSFER.search(annex)
    if not NEW_YORK.search(heading) and not pledge:
        raise UnknownFormError(
            f"the heading does not say which law the annex is under. {READS} "
            "If this is one of them, say which with --form."
        )
    if titled and ANNEX.search(heading):
        return CSA_2016_VM if VARIATION_MARGIN.search(heading) else CSA_1994
    if MARGIN_IM.search(annex):
        raise UnknownFormError(f"this looks like an initial margin document. {READS}")
    return CSA_2016_VM if len(MARGIN_VM.findall(annex)) >= VM_MENTIONS else CSA_1994
