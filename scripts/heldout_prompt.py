"""Print the prompt for drafting a held-out set's expected values.

    python scripts/heldout_prompt.py heldout-2 | pbcopy

The prompt asks a model that can open the filings to record what each one
says, with a quote for every value, so that a person can check each row. It
carries the term names and the reading rules, and nothing the kit produced.
The model's draft is not the record: a person confirms it before the test.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

RULES = """\
You are helping me record expected values for a test set of ISDA Credit Support Annexes. Read each filing below carefully and record what the agreement itself says. Do not guess. If something is unclear or not stated, leave it out and say so in the notes.

THE FILINGS

{filings}

If you cannot open a link, stop and tell me which. Do not work from memory or from a summary. Work through the filings one at a time and do not let one filing's values influence another's.

STEP 1: THE FORM

For each filing set "form" to one of:
- "csa-1994-ny": the 1994 ISDA Credit Support Annex, New York law (security interest; parties are Pledgor and Secured Party).
- "csa-2016-vm-ny": the 2016 Credit Support Annex for Variation Margin (VM), New York law.
- "other": anything else, such as an English law annex, a Credit Support Deed, an initial margin document, or an exhibit that contains no credit support annex. For "other", record no values and explain in the notes.

An exhibit may be a larger document, such as a pooling agreement or a set of swap documents, with an annex inside it. If it contains a complete annex of one of the two forms, record that annex. If it contains more than one annex, set "form" to "other" and say so in the notes.

STEP 2: THE VALUES

Record only the terms below, only where the annex states them, using exactly these names and formats. Every value is a string.

- "party_a", "party_b": the legal entity's name as the annex's heading gives it, including endings such as "LLC" or "N.A.". Capitals do not matter. If a party acts in a capacity (for example a trust acting for a series, or "not in its individual capacity but solely as trustee"), record only the entity's name and put the capacity in the notes.
- "annex_date": YYYY-MM-DD. Only if the annex itself is separately dated.
- "master_date": YYYY-MM-DD. The date of the Master Agreement.
- "governing_law": "USNY", only if the annex's heading says it is subject to New York law.
- "base_currency": a three-letter code such as "USD". Only if the annex states a Base Currency. A form default counts: "United States Dollars, unless otherwise specified here: Not specified" is "USD".
- "threshold.party_a", "threshold.party_b": 1994 form only. A whole number of dollars such as "5000000", or "0", or "infinity", or "ratings_table" if it depends on a credit rating table, or "other".
- "mta.party_a", "mta.party_b": the Minimum Transfer Amount as a whole number of dollars, such as "250000". "$1.00" is "1". "Zero" is "0".
- "threshold.party_a.zero_on_event", "threshold.party_b.zero_on_event", "mta.party_a.zero_on_event", "mta.party_b.zero_on_event": "true" where the annex expressly says the amount becomes zero for that party on an Event of Default or similar event. Leave the term out where there is no such wording. Never write "false".
- "rounding.delivery.amount", "rounding.return.amount": whole number of dollars.
- "rounding.delivery.direction", "rounding.return.direction": "Up" or "Down".
- "notification_time.party_a", "notification_time.party_b": 24-hour HH:MM, such as "13:00" for 1:00 p.m. If one time is stated for both parties, record it for both.
- "notification_time.party_a.city", "notification_time.party_b.city": the city of that time as a code: New York "USNY", London "GBLO", Chicago "USCH", Tokyo "JPTO", Paris "FRPA", Frankfurt "DEFR", Zurich "CHZU", Hong Kong "HKHK", Singapore "SGSI", Sydney "AUSY", Toronto "CATO".
- "resolution_time": 24-hour HH:MM.
- "resolution_time.city": a city code as above.

READING RULES

1. Dates. On the 1994 form the heading usually reads "Credit Support Annex to the Schedule to the ISDA Master Agreement dated as of [date]". That date belongs to the Master Agreement: record it as "master_date" and record no "annex_date". Record "annex_date" only when the annex carries a date of its own, for example "Credit Support Annex dated as of [date] to the Schedule to..." or a separately dated elections heading.
2. Zero on an event. A proviso about "a party ... that party" (for example "if an Event of Default exists with respect to a party, the Minimum Transfer Amount for that party shall be zero") is "true" for BOTH parties. A proviso about "such party" that follows one party's amount, or one that names a party, is "true" for that party only.
3. Roles. If amounts are stated for "Secured Party" and "Pledgor", or for "Bank" and "Counterparty", work out which is Party A and which is Party B from what the annex says, record the values under party_a and party_b, and quote the wording that links them in the notes. If the annex does not say, leave those terms out and say so.
4. Form defaults. Where the printed form gives a default "unless otherwise specified here" and nothing is specified, the default is the value. Where something is specified, that is the value.
5. More than one value. If a term has two values that apply in different circumstances (for example two notification times for two kinds of valuation, or an amount that changes with a rating), leave the term out and describe both in the notes. A ratings-based threshold is the one exception: record it as "ratings_table".
6. Amounts not in whole US dollars. If an amount is in another currency or has cents other than ".00", leave the term out and give the exact wording in the notes.
7. Text incorporated by reference. If the filing incorporates Paragraphs 1 to 12 by reference and only sets out Paragraph 13, record what Paragraph 13 states.
8. Never infer a value from market practice, from another filing, or from what is typical. Only from the words of this filing.

WHAT TO RETURN

Part 1. One JSON object, in a code block and also as a downloadable file, keyed by the ids above, each with exactly this shape:

  "{first}": {{"form": "...", "values": {{"party_a": "...", "...": "..."}}, "notes": ["..."]}}

Use the notes for: capacities, conditions and exceptions on a value, terms you left out and why, and anything a careful reader would want to know before relying on a value.

Part 2. For each filing, a table with one row per value you recorded: the term, the value, the paragraph it comes from, and a short exact quote of the words that state it (under 25 words). I will check every row against the filing myself, so the quote must be word for word.

Part 3. A short list of anything you were unsure about, most uncertain first.
"""


NAMES_ONLY = """\
You are helping me record the names of the parties to ISDA Credit Support Annexes, for a test. Read each filing below and record what the annex's own heading says. Do not guess. If something is unclear or not stated, leave it out and say so in the notes.

THE FILINGS

{filings}

If you cannot open a link, say which, skip it and continue with the next. I will upload the skipped ones afterwards. Do not work from memory or from a summary.

STEP 1: THE FORM

For each filing set "form" to one of:
- "csa-1994-ny": the 1994 ISDA Credit Support Annex, New York law (security interest; parties are Pledgor and Secured Party).
- "csa-2016-vm-ny": the 2016 Credit Support Annex for Variation Margin (VM), New York law.
- "other": anything else, such as an English law annex, a Credit Support Deed, an initial margin document, or an exhibit that contains no credit support annex. For "other", record no values and explain in the notes.

An exhibit may be a larger document with an annex inside it. If it contains one complete annex of one of the two forms, record that annex. If it contains more than one annex, set "form" to "other" and say so in the notes.

STEP 2: THE TWO NAMES

Record only "party_a" and "party_b": the party the annex calls Party A and the party it calls Party B.

1. Give the legal entity's name exactly as the annex's heading gives it, including endings such as "LLC", "N.A." or "L.P.". Capitals do not matter.
2. The name is the name only. Leave out words that describe the party or say in what capacity it acts, and put those words in the notes, quoted exactly. Examples of words to leave out: ", a Delaware limited liability company"; ", established as a company under the laws of England"; ", not in its individual capacity but solely as trustee for ..."; ", acting through its New York branch"; ", on behalf of each of its series".
3. Keep a comma that is part of the name, as in "Wells Fargo Bank, N.A.". Leave out a comma that only ends the line.
4. If the annex names its parties another way, such as "Bank" and "Counterparty", and does not say which is Party A, leave both names out and say so.
5. If a party is a blank, a placeholder or a line to fill in, leave it out.
6. If the annex has more than one Party A or Party B, leave that one out and give all the names in the notes.
7. Never take a name from another document, from the filer's name, or from a signature block that the heading does not match.

WHAT TO RETURN

Part 1. One JSON object, in a code block and also as a downloadable file, keyed by the ids above, each with exactly this shape:

  "{first}": {{"form": "...", "values": {{"party_a": "...", "party_b": "..."}}, "notes": ["..."]}}

Part 2. For each filing, the whole heading line or lines that name each party, quoted word for word, so that I can see where the name ends and what follows it.

Part 3. A short list of anything you were unsure about, most uncertain first.
"""


# The same rules for a set chosen for the English law forms. Each change is
# a sentence of RULES replaced; a sentence that is not there is an error.
ENGLISH_CHANGES = (
    (
        """- "csa-1994-ny": the 1994 ISDA Credit Support Annex, New York law (security interest; parties are Pledgor and Secured Party).
- "csa-2016-vm-ny": the 2016 Credit Support Annex for Variation Margin (VM), New York law.
- "other": anything else, such as an English law annex, a Credit Support Deed, an initial margin document, or an exhibit that contains no credit support annex. For "other", record no values and explain in the notes.""",
        """- "csa-1995-en": the 1995 ISDA Credit Support Annex (Bilateral Form - Transfer), English law (title transfer; parties are Transferor and Transferee; the elections are in Paragraph 11).
- "csa-2016-vm-en": the 2016 Credit Support Annex for Variation Margin (VM) (Title Transfer), English law.
- "csa-1994-ny": the 1994 ISDA Credit Support Annex, New York law (security interest; parties are Pledgor and Secured Party).
- "csa-2016-vm-ny": the 2016 Credit Support Annex for Variation Margin (VM), New York law.
- "other": anything else, such as a Credit Support Deed, an annex under Irish, French or Japanese law, a title transfer annex that does not say which law it is under, an initial margin document, or an exhibit that contains no credit support annex. For "other", record no values and explain in the notes.

Choose an English law form only if the annex itself says so, for example "(ISDA Agreements Subject to English Law)" in its heading or a clause saying its printed text is the English law form. Quote those words in the notes. A Master Agreement governed by English law is not enough.""",
    ),
    (
        "If it contains a complete annex of one of the two forms, record that annex.",
        "If it contains a complete annex of one of the four forms, record that annex.",
    ),
    (
        """- "governing_law": "USNY", only if the annex's heading says it is subject to New York law.""",
        """- "governing_law": "GBEN" if the annex's heading says it is subject to English law, or "USNY" if it says New York law. Leave it out if the heading does not say.""",
    ),
    (
        """- "threshold.party_a", "threshold.party_b": 1994 form only. A whole number of dollars such as "5000000", or "0", or "infinity", or "ratings_table" if it depends on a credit rating table, or "other".
- "mta.party_a", "mta.party_b": the Minimum Transfer Amount as a whole number of dollars, such as "250000". "$1.00" is "1". "Zero" is "0".""",
        """- "threshold.party_a", "threshold.party_b": 1994 and 1995 forms only. A whole number such as "5000000", or "0", or "infinity", or "ratings_table" if it depends on a credit rating table, or "other".
- "mta.party_a", "mta.party_b": the Minimum Transfer Amount as a whole number, such as "250000". "1.00" is "1". "Zero" is "0".
- "threshold.party_a.currency", "threshold.party_b.currency", "mta.party_a.currency", "mta.party_b.currency", "rounding.delivery.currency", "rounding.return.currency": the currency written beside that amount, as a three-letter code. Record it only where the amount is more than zero and the annex names the currency there in words or by code: "USD", "US$", "U.S.$" and "United States Dollars" are "USD"; "EUR", "Euro" and the euro sign are "EUR"; "GBP", "Sterling" and the pound sign are "GBP". A dollar sign on its own does not say which dollar: leave the currency out and say so in the notes. Never take the currency from the Base Currency or from anywhere else in the annex.""",
    ),
    (
        """- "rounding.delivery.amount", "rounding.return.amount": whole number of dollars.""",
        """- "rounding.delivery.amount", "rounding.return.amount": a whole number.""",
    ),
    (
        """Sydney "AUSY", Toronto "CATO".""",
        """Sydney "AUSY", Toronto "CATO", Brussels "BEBR", Madrid "ESMA", Athens "GRAT", Bangkok "THBA", Casablanca "MACA". For any other city leave the term out and name the city in the notes.""",
    ),
    (
        """3. Roles. If amounts are stated for "Secured Party" and "Pledgor", or for "Bank" and "Counterparty",""",
        """3. Roles. If amounts are stated for "Transferor" and "Transferee", for "Secured Party" and "Pledgor", or for "Bank" and "Counterparty",""",
    ),
    (
        """6. Amounts not in whole US dollars. If an amount is in another currency or has cents other than ".00", leave the term out and give the exact wording in the notes.
7. Text incorporated by reference. If the filing incorporates Paragraphs 1 to 12 by reference and only sets out Paragraph 13, record what Paragraph 13 states.""",
        """6. Amounts that are not whole. If an amount has cents or pence other than ".00", leave the term out and give the exact wording in the notes. An amount in any currency is recorded as its number; the currency is its own term, above.
7. Text incorporated by reference. If the filing incorporates the printed paragraphs by reference and only sets out the elections (Paragraph 11 in the English forms, Paragraph 13 in the New York ones), record what the elections state.""",
    ),
    (
        """8. Never infer a value from market practice, from another filing, or from what is typical. Only from the words of this filing.""",
        """8. Never infer a value from market practice, from another filing, or from what is typical. Only from the words of this filing.
9. Conditions. If an amount is stated with a condition or an exception, such as "zero unless otherwise specified in the relevant Confirmation" or "infinity, unless Party A is downgraded", leave the term out and give the exact wording in the notes. The zero-on-event terms above are the one exception.""",
    ),
)


def english_rules() -> str:
    rules = RULES
    for old, new in ENGLISH_CHANGES:
        if rules.count(old) != 1:
            raise SystemExit(f"the rules no longer hold this sentence: {old[:60]}")
        rules = rules.replace(old, new)
    return rules


def main() -> int:
    if len(sys.argv) != 2:
        sys.stderr.write("usage: heldout_prompt.py heldout-N\n")
        return 2
    path = ROOT / "fixtures" / f"edgar-{sys.argv[1]}.json"
    fixture = json.loads(path.read_text(encoding="utf-8"))
    annexes = fixture["annexes"]
    # A set that measures names only says so in its fixture.
    prompt = NAMES_ONLY if "measures" in fixture else RULES
    # A set chosen for the English law forms says so in its fixture.
    if fixture.get("law") == "english":
        prompt = english_rules()
    filings = "\n".join(
        f"{number}. {annex['id']}\n   {annex['url']}"
        for number, annex in enumerate(annexes, start=1)
    )
    sys.stdout.write(prompt.format(filings=filings, first=annexes[0]["id"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
