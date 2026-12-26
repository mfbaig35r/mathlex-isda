"""Which form an agreement is on, from its heading.

The kit reads two forms, both under New York law: the 1994 Credit Support
Annex and the 2016 Credit Support Annex for Variation Margin. Anything else is
refused with a reason, because a term read on the wrong form is a wrong
reading.
"""

from __future__ import annotations

import re

from mathlex_isda.find import Flat
from mathlex_isda.find.patterns import HEADING_PASSAGES
from mathlex_isda.read import Agreement
from mathlex_isda.terms import CSA_1994, CSA_2016_VM

ANNEX = re.compile(r"credit\s+support\s+annex", re.IGNORECASE)
VARIATION_MARGIN = re.compile(
    r"credit\s+support\s+annex\s+for\s+variation\s+margin", re.IGNORECASE
)
NEW_YORK = re.compile(r"new\s+york\s+law", re.IGNORECASE)
# What the kit does not read, and how to say so.
OTHER_FORMS = (
    (r"credit\s+support\s+deed", "a Credit Support Deed"),
    (r"initial\s+margin|\(IM\)", "an initial margin document"),
    (r"english\s+law", "an English law document"),
    (r"japanese\s+law", "a Japanese law document"),
    (r"collateral\s+transfer\s+agreement", "a collateral transfer agreement"),
    (r"security\s+agreement", "a security agreement"),
)
READS = (
    "The kit reads the 1994 Credit Support Annex and the 2016 Credit Support "
    "Annex for Variation Margin, both under New York law."
)


class UnknownFormError(Exception):
    """The agreement is not on a form the kit reads, or does not say."""


def detect(agreement: Agreement) -> str:
    """The form the agreement's heading names."""
    heading = Flat(agreement, HEADING_PASSAGES).text
    for pattern, what in OTHER_FORMS:
        if re.search(pattern, heading, re.IGNORECASE):
            raise UnknownFormError(f"this looks like {what}. {READS}")
    if not ANNEX.search(heading):
        raise UnknownFormError(
            f"the heading does not name a Credit Support Annex. {READS} "
            "If this is one of them, say which with --form."
        )
    if not NEW_YORK.search(heading):
        raise UnknownFormError(
            f"the heading does not say which law the annex is under. {READS} "
            "If this is one of them, say which with --form."
        )
    return CSA_2016_VM if VARIATION_MARGIN.search(heading) else CSA_1994
