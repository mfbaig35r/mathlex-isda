"""Which form an agreement is on, from its heading.

The kit reads four forms. Under New York law: the 1994 Credit Support Annex
and the 2016 Credit Support Annex for Variation Margin. Under English law:
the 1995 Credit Support Annex (Transfer) and the 2016 Credit Support Annex for
Variation Margin (Title Transfer). Anything else is refused with a reason,
because a term read on the wrong form is a wrong reading.
"""

from __future__ import annotations

import re

from mathlex_isda.find import ANNEX_LENGTH, BEFORE_TITLE, Flat, start_of
from mathlex_isda.find import ELECTIONS as OPENS
from mathlex_isda.find import headings as headings_of
from mathlex_isda.read import Agreement
from mathlex_isda.terms import CSA_1994, CSA_1995_EN, CSA_2016_VM, CSA_2016_VM_EN

ANNEX = re.compile(r"credit\s+support\s+annex", re.IGNORECASE)
VARIATION_MARGIN = re.compile(
    r"credit\s+support\s+annex\s+for\s+variation\s+margin", re.IGNORECASE
)
NEW_YORK = re.compile(r"new\s+york\s+law", re.IGNORECASE)
# The form's own heading: "(ISDA Agreements Subject to English Law)". Not any
# mention of English law, which a Master Agreement's printed text makes in
# passing: "if this Agreement is expressed to be governed by English law".
# A PDF's text can lose its spaces: "SubjecttoEnglishLaw".
ENGLISH = re.compile(r"subject\s*to\s*english\s*law", re.IGNORECASE)
# The New York annex creates a security interest and names its parties Pledgor
# and Secured Party. The English one transfers title and names them Transferor
# and Transferee. Used only when the heading does not name the law, and only
# to recognise a New York annex: a title transfer annex that does not name
# its law may be under English, Irish or French law, and is refused.
PLEDGE = re.compile(r"\bPledgor\b[\s\S]*\bSecured\s+Party\b")
# An exhibit with no heading still opens its elections in the form's words.
ELECTIONS = re.compile(
    r"Paragraph\s+1[13]\.?\s+Elections\s+and\s+Variables", re.IGNORECASE
)
# The 2016 form marks its terms "(VM)" throughout; an initial margin form "(IM)".
MARGIN_VM = re.compile(r"\(VM\)")
MARGIN_IM = re.compile(r"\(IM\)")
VM_MENTIONS = 3
# A filing around a New York annex may say "Transferor" in passing, in a
# novation confirmation or a form of transfer certificate. The annex is a
# pledge when it speaks of the Pledgor more often than of any Transferor.
PLEDGOR = re.compile(r"\bPledgor\b")
TITLE_TRANSFER = re.compile(r"\bTransferor\b")
# What the kit does not read, and how to say so. A PDF's text can lose its
# spaces ("CREDITSUPPORT DEED"), so these do not insist on them.
OTHER_FORMS = (
    (r"credit\s*support\s*deed", "a Credit Support Deed"),
    (r"(?:annex|deed)\s+for\s+initial\s+margin|\(IM\)", "an initial margin document"),
    (r"subject\s*to\s*irish\s*law", "an Irish law document"),
    (r"subject\s*to\s*french\s*law", "a French law document"),
    (r"subject\s*to\s*japanese\s*law", "a Japanese law document"),
    (r"collateral\s+transfer\s+agreement", "a collateral transfer agreement"),
    (r"^\W*security\s+agreement", "a security agreement"),
)
# Two footnotes printed on the 1995 English form name other documents and
# another law. A person wanting a security interest "should consider using
# the ISDA Credit Support Deed (English law) or the ISDA Credit Support Annex
# (New York law)"; and a person may want "English law for the Credit Support
# Annex and New York law for the rest of the ISDA Master Agreement". Those
# words are the form's, and say nothing of what the annex is, so they are
# left out of the heading before it is read for its form.
FORM_FOOTNOTE = re.compile(
    r"should\s+consider\s+using\s+the\s+ISDA\s+Credit\s*Support\s+Deed\s*"
    r"\(English\s+law\)\s+or\s+the\s+ISDA\s+Credit\s*Support\s+Annex\s*"
    r"\(New\s+York\s+law\)"
    r"|English\s+law\s+for\s+the\s+Credit\s*Support\s+Annex\s+and\s+"
    r"New\s+York\s+law\s+for\s+the\s+rest\s+of\s+the\s+ISDA\s+Master\s+Agreement",
    re.IGNORECASE,
)
DEEMED = re.compile(
    r"deemed\s+to\s+have\s+entered\s+into\s+an?\s+(?:(?:19|20)\d\d\s+)?"
    r"(?:ISDA\s+)?credit\s+support\s+annex",
    re.IGNORECASE,
)
READS = (
    "The kit reads the 1994 Credit Support Annex and the 2016 Credit Support "
    "Annex for Variation Margin under New York law, and the 1995 Credit Support "
    "Annex and the 2016 Credit Support Annex for Variation Margin under English law."
)
# The form for each law: the annex, and the annex for variation margin.
BY_LAW = {False: (CSA_1994, CSA_2016_VM), True: (CSA_1995_EN, CSA_2016_VM_EN)}


class UnknownFormError(Exception):
    """The agreement is not on a form the kit reads, or does not say."""


def detect(agreement: Agreement) -> str:
    """The form the annex's heading names. Where an annex has no title, as
    when an exhibit begins at its elections, the form its own words show."""
    heading = FORM_FOOTNOTE.sub(
        "", "\n".join(flat.text for flat in headings_of(agreement))
    )
    start, titled = start_of(agreement)
    first = max(0, start - BEFORE_TITLE)
    annex = Flat(agreement, first, first + ANNEX_LENGTH).text
    for pattern, what in OTHER_FORMS:
        if re.search(pattern, heading, re.IGNORECASE | re.MULTILINE):
            raise UnknownFormError(f"this looks like {what}. {READS}")
    # A confirmation may say its parties "shall be deemed to have entered
    # into a 1995 Credit Support Annex" and set none out. Where the exhibit
    # has neither an annex's title nor the line that opens its elections,
    # those words are a mention and not a heading.
    opened = titled or any(OPENS.fullmatch(p.text) for p in agreement.passages)
    if not opened and DEEMED.search(heading):
        raise UnknownFormError(
            "this refers to a Credit Support Annex without setting one out. "
            f"{READS} If this is one of them, say which with --form."
        )
    if not ANNEX.search(heading) and not ELECTIONS.search(heading):
        raise UnknownFormError(
            f"the heading does not name a Credit Support Annex. {READS} "
            "If this is one of them, say which with --form."
        )
    new_york, english = NEW_YORK.search(heading), ENGLISH.search(heading)
    if new_york and english:
        raise UnknownFormError(
            f"the heading names both New York law and English law. {READS} "
            "If this is one of them, say which with --form."
        )
    pledge = PLEDGE.search(annex) and len(PLEDGOR.findall(annex)) > len(
        TITLE_TRANSFER.findall(annex)
    )
    if not new_york and not english and not pledge:
        raise UnknownFormError(
            f"the heading does not say which law the annex is under. {READS} "
            "If this is one of them, say which with --form."
        )
    plain, variation_margin = BY_LAW[english is not None]
    if titled and ANNEX.search(heading):
        return variation_margin if VARIATION_MARGIN.search(heading) else plain
    if MARGIN_IM.search(annex):
        raise UnknownFormError(f"this looks like an initial margin document. {READS}")
    marked_vm = len(MARGIN_VM.findall(annex)) >= VM_MENTIONS
    return variation_margin if marked_vm else plain
