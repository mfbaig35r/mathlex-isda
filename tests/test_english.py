"""The English law forms: the 1995 annex and the 2016 annex for variation
margin, both title transfer.

Their elections are the same terms as the New York forms, in Paragraph 11.
Two things differ, and both are tested here by keeping the record fixed and
changing one fact in the agreement:

- a bare dollar sign is not read as any currency, because under English law
  it does not say whose dollar it is;
- a deed, an initial margin document and an Irish or French law annex are
  different documents, and stay refused.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import RECORD, ROUNDING, annex_text, finding, results

from mathlex_isda import forms, read
from mathlex_isda.check import check
from mathlex_isda.cli import main
from mathlex_isda.extract import extract
from mathlex_isda.record import Record
from mathlex_isda.report import Report, Result
from mathlex_isda.terms import CSA_1994, CSA_1995_EN, CSA_2016_VM_EN

ENGLISH = {
    "law": "English Law",
    "base_currency": "Euro",
    "threshold_a": "EUR 5,000,000",
    "mta_a": "EUR 250,000",
    "mta_b": "GBP 100,000, provided that if an Event of Default has occurred "
    "with respect to Party B, the Minimum Transfer Amount shall be zero.",
    "rounding": ROUNDING.format(amount="EUR 10,000"),
    "notification": "1:00 p.m., London time, on a Local Business Day",
}
ENGLISH_RECORD = {
    **RECORD,
    "governing_law": "GBEN",
    "base_currency": "EUR",
    "threshold.party_a.currency": "EUR",
    "mta.party_a.currency": "EUR",
    "mta.party_b.currency": "GBP",
    "rounding.delivery.currency": "EUR",
    "rounding.return.currency": "EUR",
    "notification_time.party_a.city": "GBLO",
    "notification_time.party_b.city": "GBLO",
}


def english_text(**wording: str) -> str:
    text = annex_text(**{**ENGLISH, **wording})
    return text.replace(
        "Paragraph 13. Elections and Variables", "Paragraph 11. Elections and Variables"
    )


def english(**wording: str) -> read.Agreement:
    return read.from_bytes(english_text(**wording).encode(), read.TEXT, "annex.txt")


def run(agreement: read.Agreement, **values: str) -> Report:
    changed = {name.replace("__", "."): value for name, value in values.items()}
    return check(agreement, Record({**ENGLISH_RECORD, **changed}), CSA_1995_EN)


def test_the_english_annex_is_recognised_and_matches_its_record():
    assert forms.detect(english()) == CSA_1995_EN
    report = run(english())
    assert results(report) == dict.fromkeys(ENGLISH_RECORD, "Match")
    assert report.all_match


def test_the_variation_margin_annex_is_recognised_and_has_no_threshold():
    text = english_text().replace(
        "CREDIT SUPPORT ANNEX", "2016 CREDIT SUPPORT ANNEX FOR VARIATION MARGIN (VM)"
    )
    agreement = read.from_bytes(text.encode(), read.TEXT, "annex.txt")
    assert forms.detect(agreement) == CSA_2016_VM_EN
    report = check(agreement, Record(ENGLISH_RECORD), CSA_2016_VM_EN)
    assert not any(f.term.startswith("threshold") for f in report.findings)
    assert all(f.result is Result.MATCH for f in report.findings)
    assert sum("not a term of this form" in p for p in report.problems) == 3


@pytest.mark.parametrize("term", ["mta.party_a.currency", "threshold.party_a.currency"])
def test_a_bare_dollar_sign_is_not_read_as_a_currency_under_english_law(term):
    """The record says United States dollars. The agreement says "$", which
    under English law may be another dollar. The kit does not say they match."""
    agreement = english(mta_a="$250,000", threshold_a="$5,000,000")
    found = finding(run(agreement, **{term.replace(".", "__"): "USD"}), term)
    assert found.result is Result.NOT_READ
    assert found.quotes[0].text == "$"
    # The amount itself is still read: it is the same number.
    assert (
        finding(run(agreement), term.removesuffix(".currency")).result is Result.MATCH
    )


def test_the_same_dollar_sign_is_read_under_new_york_law():
    """The control: the same words on the New York form are a Match."""
    text = annex_text(mta_a="$250,000")
    agreement = read.from_bytes(text.encode(), read.TEXT, "annex.txt")
    report = check(agreement, Record(RECORD), CSA_1994)
    assert finding(report, "mta.party_a.currency").result is Result.MATCH


@pytest.mark.parametrize("wording", ["USD 250,000", "US$250,000", "U.S.$250,000"])
def test_dollars_named_in_full_are_read_under_english_law(wording):
    report = run(english(mta_a=wording), mta__party_a__currency="USD")
    assert finding(report, "mta.party_a.currency").result is Result.MATCH


@pytest.mark.parametrize(
    ("wording", "result"),
    [
        ("GBP 250,000", "Mismatch"),
        ("\u00a3250,000", "Mismatch"),
        ("USD 250,000", "Mismatch"),
        ("$250,000", "Not read"),
        ("250,000", "No currency found"),
    ],
)
def test_another_currency_for_the_same_number_is_never_all_clear(wording, result):
    """The record says EUR 250,000. Change only the currency in the agreement."""
    report = run(english(mta_a=wording))
    assert finding(report, "mta.party_a").result is Result.MATCH
    assert finding(report, "mta.party_a.currency").result.value == result
    assert not report.all_match


def test_a_currency_is_quoted_as_a_whole_word():
    report = run(english(mta_a="EURO 250,000"))
    found = finding(report, "mta.party_a.currency")
    assert (found.result, found.quotes[0].text) == (Result.MATCH, "EURO")


def test_an_amount_whose_currency_the_record_leaves_out_is_reported():
    """250,000 matches whether the agreement says euros or dollars. A record
    that states the amount alone has left the currency unchecked."""
    stated = {k: v for k, v in ENGLISH_RECORD.items() if k != "mta.party_a.currency"}
    report = check(english(), Record(stated), CSA_1995_EN)
    assert finding(report, "mta.party_a").result is Result.MATCH
    assert report.problems == (
        "mta.party_a: the agreement writes a currency beside this amount "
        "and the record states none, so the currency was not checked",
    )
    assert not report.all_match


def test_an_amount_with_no_currency_written_raises_no_such_problem():
    stated = {k: v for k, v in ENGLISH_RECORD.items() if k != "mta.party_a.currency"}
    report = check(english(mta_a="250,000"), Record(stated), CSA_1995_EN)
    assert report.problems == ()


@pytest.mark.parametrize(
    ("city", "code"), [("Bangkok", "THBA"), ("Casablanca", "MACA"), ("Madrid", "ESMA")]
)
def test_a_city_from_the_list_is_read_and_another_city_is_a_mismatch(city, code):
    agreement = english(notification=f"1:00 p.m., {city} time, on a Local Business Day")
    term = "notification_time.party_a.city"
    assert finding(run(agreement), term).result is Result.MISMATCH
    assert finding(run(agreement, **{term.replace(".", "__"): code}), term).result is (
        Result.MATCH
    )


def test_a_city_not_on_the_list_is_not_read():
    agreement = english(
        notification="1:00 p.m., Reykjavik time, on a Local Business Day"
    )
    found = finding(run(agreement), "notification_time.party_a.city")
    assert (found.result, found.quotes[0].text) == (Result.NOT_READ, "Reykjavik")


@pytest.mark.parametrize(
    "clause",
    [
        "if no Event of Default has occurred with respect to Party B",
        "unless an Event of Default has occurred with respect to Party B",
        "until an Event of Default has occurred with respect to Party B",
    ],
)
def test_a_condition_turned_round_is_not_read_on_the_english_form_either(clause):
    default = "if an Event of Default has occurred with respect to Party B"
    agreement = english(mta_b=ENGLISH["mta_b"].replace(default, clause))
    assert (
        finding(run(agreement), "mta.party_b.zero_on_event").result is Result.NOT_READ
    )


def test_a_role_given_to_one_party_names_that_party():
    """A one-way annex: "Transferor" is Party B alone, so an amount stated
    for the Transferor is Party B's and not Party A's."""
    one_way = (
        "\n\n(e) all references in this Annex to the \u201cTransferor\u201d will be "
        "to Party B exclusively."
    )
    text = english_text().replace(
        "\u201cMinimum Transfer Amount\u201d means with respect to Party B: GBP",
        "\u201cMinimum Transfer Amount\u201d means with respect to the Transferor: GBP",
    )
    agreement = read.from_bytes((text + one_way).encode(), read.TEXT, "annex.txt")
    report = run(agreement)
    assert finding(report, "mta.party_b").result is Result.MATCH
    assert finding(report, "mta.party_a").quotes[0].text == "EUR 250,000"


def test_an_english_annex_read_as_the_new_york_form_does_not_hide_its_law(
    tmp_path: Path,
):
    """Forcing the wrong form cannot make the governing law match a record
    that says New York."""
    report = check(
        english(), Record({**ENGLISH_RECORD, "governing_law": "USNY"}), CSA_1994
    )
    assert finding(report, "governing_law").result is Result.MISMATCH


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (("CREDIT SUPPORT ANNEX", "CREDIT SUPPORT DEED"), "a Credit Support Deed"),
        (("English Law", "Irish Law"), "an Irish law document"),
        (("English Law", "French Law"), "a French law document"),
        (
            ("CREDIT SUPPORT ANNEX", "CREDIT SUPPORT ANNEX FOR INITIAL MARGIN (IM)"),
            "an initial margin document",
        ),
    ],
)
def test_the_documents_beside_the_english_annex_stay_refused(change, reason):
    text = english_text().replace(*change)
    agreement = read.from_bytes(text.encode(), read.TEXT, "annex.txt")
    with pytest.raises(forms.UnknownFormError, match=reason):
        forms.detect(agreement)


def test_a_draft_from_an_english_annex_leaves_a_bare_dollar_sign_out():
    draft = extract(english(mta_a="$250,000"), CSA_1995_EN)
    assert draft.values["mta.party_a"] == "250000"
    assert draft.left_out["mta.party_a.currency"] == "wording not read"
    assert draft.values["governing_law"] == "GBEN"


def test_the_command_reads_an_english_annex_without_being_told_the_form(
    tmp_path: Path, capsys
):
    (tmp_path / "annex.txt").write_text(english_text(), encoding="utf-8")
    rows = "".join(f'{term},"{value}"\n' for term, value in ENGLISH_RECORD.items())
    (tmp_path / "record.csv").write_text("term,value\n" + rows, encoding="utf-8")
    assert main([str(tmp_path / "annex.txt"), str(tmp_path / "record.csv")]) == 0
    assert capsys.readouterr().out.startswith("Form: csa-1995-en\n")


def test_english_law_named_in_passing_does_not_make_an_english_annex():
    """A Master Agreement's printed text speaks of English law in passing.
    Only the form's own heading says which law the annex is under."""
    text = annex_text().replace(
        "(Agreements Subject to New York Law Only)",
        "if this Agreement is expressed to be governed by English law",
    )
    agreement = read.from_bytes(text.encode(), read.TEXT, "annex.txt")
    with pytest.raises(forms.UnknownFormError, match="which law"):
        forms.detect(agreement)


@pytest.mark.parametrize(
    "wording",
    [
        "\n\n1.   infinity, unless Party A is Downgraded, in which case its "
        "Threshold shall be zero; or\n\n2.   zero.",
        "1. infinity, unless Party A is Downgraded",
        "2.  the amount set out in the Confirmation",
    ],
)
def test_the_number_of_a_list_item_is_not_an_amount(wording):
    """A filing wrote: "Threshold" means, for Party A: 1. infinity, unless
    ... The "1" numbers the item. Read as an amount it is a threshold of 1."""
    found = finding(
        run(english(threshold_a=wording), threshold__party_a="1"), "threshold.party_a"
    )
    assert found.result is Result.NOT_READ
    assert found.quotes[0].text != "1"
    draft = extract(english(threshold_a=wording), CSA_1995_EN)
    assert "threshold.party_a" not in draft.values


@pytest.mark.parametrize(
    ("wording", "value"),
    [
        ("zero unless specified otherwise in the relevant Confirmation", "0"),
        (
            "infinity unless specified otherwise in the relevant Confirmation",
            "infinity",
        ),
        ("EUR 5,000,000 unless Party A is Downgraded", "5000000"),
    ],
)
def test_an_amount_unless_something_is_a_condition_and_not_an_amount(wording, value):
    agreement = english(threshold_a=wording)
    found = finding(run(agreement, threshold__party_a=value), "threshold.party_a")
    assert found.result is Result.NOT_READ
    assert "unless" in found.quotes[0].text


def test_an_amount_of_nothing_has_no_currency_to_leave_out():
    stated = {k: v for k, v in ENGLISH_RECORD.items() if k != "mta.party_a.currency"}
    report = check(
        english(mta_a="EUR Zero"), Record({**stated, "mta.party_a": "0"}), CSA_1995_EN
    )
    assert finding(report, "mta.party_a").result is Result.MATCH
    assert report.problems == ()


# --------------------------------------------------------------------------
# What the seventh held-out test showed. The kit refused every English law
# annex in it. Each fault is tested here on invented text.
# --------------------------------------------------------------------------

# The two footnotes printed on the 1995 English form, in their own words.
FOOTNOTES = (
    "\n1 This document is not intended to create a charge or other security "
    "interest over the assets transferred under its terms. Persons intending "
    "to establish a collateral arrangement based on the creation of a charge "
    "or other security interest should consider using the ISDA Credit Support "
    "Deed (English law) or the ISDA Credit Support Annex (New York law), as "
    "appropriate.\n"
    "\n2 This Credit Support Annex has been prepared for use with ISDA Master "
    "Agreements subject to English law. Users should consult their legal "
    "advisers if they wish to have the Credit Support Annex made subject to a "
    "governing law other than English law or to have the Credit Support Annex "
    "subject to a different governing law than that governing the rest of the "
    "ISDA Master Agreement (e.g., English law for the Credit Support Annex and "
    "New York law for the rest of the ISDA Master Agreement).\n"
)
OPENING = "\nParagraph 11. Elections and Variables"


def footnoted(text: str | None = None) -> read.Agreement:
    """The annex with the form's footnotes under its heading."""
    text = (text or english_text()).replace(OPENING, FOOTNOTES + OPENING)
    return read.from_bytes(text.encode(), read.TEXT, "annex.txt")


def test_the_forms_own_footnotes_do_not_make_it_a_deed_or_a_new_york_annex():
    """The printed form names the deed and New York law in its footnotes.
    Seven of eight annexes in the seventh test were refused for it."""
    agreement = footnoted()
    assert forms.detect(agreement) == CSA_1995_EN
    assert finding(run(agreement), "governing_law").result is Result.MATCH


def test_a_deed_with_the_same_footnote_is_still_refused():
    """Refused, whatever the reason given: with long footnotes between its
    title and its elections, the kit may not get as far as the title."""
    text = english_text().replace("CREDIT SUPPORT ANNEX", "CREDIT SUPPORT DEED")
    with pytest.raises(forms.UnknownFormError):
        forms.detect(footnoted(text))


@pytest.mark.parametrize(
    "mention",
    [
        "This Annex replaces the Credit Support Deed between the parties.",
        "The ISDA Credit Support Deed (English law) also applies.",
    ],
)
def test_a_deed_named_outside_the_footnotes_words_is_still_refused(mention):
    text = english_text().replace(OPENING, f"\n{mention}\n{OPENING}")
    agreement = read.from_bytes(text.encode(), read.TEXT, "annex.txt")
    with pytest.raises(forms.UnknownFormError, match="a Credit Support Deed"):
        forms.detect(agreement)


def test_new_york_law_named_outside_the_footnotes_words_is_still_refused():
    text = english_text().replace(
        OPENING, f"\n(ISDA Agreements Subject to New York Law Only)\n{OPENING}"
    )
    agreement = read.from_bytes(text.encode(), read.TEXT, "annex.txt")
    with pytest.raises(forms.UnknownFormError, match="both New York law and English"):
        forms.detect(agreement)


def test_a_law_the_footnote_speaks_of_in_general_is_not_the_annexs_law():
    """One filing prints "made subject to governing law other than English
    law". "Governing law" is not the name of a law."""
    text = english_text().replace(
        OPENING,
        "\n2 Users may wish to have the Credit Support Annex made subject to "
        f"governing law other than English law.\n{OPENING}",
    )
    agreement = read.from_bytes(text.encode(), read.TEXT, "annex.txt")
    found = finding(run(agreement), "governing_law")
    assert found.result is Result.MATCH
    assert [quote.text for quote in found.quotes] == ["English Law"]


CONFIRMATION = (
    "CONFIRMATION\n\nRe: Share Forward Transaction\n\n"
    "The parties hereto shall be deemed to have entered into a 1995 Credit "
    "Support Annex (Bilateral Form - Transfer) (ISDA Agreements Subject to "
    "English Law) as if they had executed it on the date of this Confirmation."
    "\n\nYours faithfully,\n"
)


def test_a_confirmation_that_refers_to_an_annex_is_not_an_annex():
    agreement = read.from_bytes(CONFIRMATION.encode(), read.TEXT, "confirmation.txt")
    with pytest.raises(forms.UnknownFormError, match="without setting one out"):
        forms.detect(agreement)


def test_the_same_words_before_an_annex_that_is_set_out_do_not_refuse_it():
    text = CONFIRMATION + "\n" + english_text()
    agreement = read.from_bytes(text.encode(), read.TEXT, "annex.txt")
    assert forms.detect(agreement) == CSA_1995_EN


def test_a_title_run_on_from_the_line_above_is_still_the_title():
    """Plain text can set the title under another line with no blank line
    between, so that the title is not a passage of its own."""
    text = english_text().replace(
        "CREDIT SUPPORT ANNEX dated as of June 12, 2024 to the Schedule to the",
        "(ISDA AGREEMENTS SUBJECT TO ENGLISH LAW)\n\n"
        "International Swaps and Derivatives Association, Inc.\n"
        "CREDIT SUPPORT ANNEX\n\nto the Schedule to the",
    )
    agreement = read.from_bytes(text.encode(), read.TEXT, "annex.txt")
    assert forms.detect(agreement) == CSA_1995_EN


WRAPPED = (
    "GBP 50,000, provided that if (1) an Event of Default\n"
    "         has occurred and is continuing in respect of which Party B is\n"
    "         the Defaulting Party, the Minimum Transfer Amount with respect\n"
    "         to Party B shall be zero."
)


def test_a_clause_that_wraps_over_lines_of_plain_text_is_read_whole():
    found = finding(run(english(mta_b=WRAPPED)), "mta.party_b.zero_on_event")
    assert found.result is Result.MATCH


def test_a_wrapped_clause_turned_round_is_still_not_read():
    """Reading over the line break must not read past a negation."""
    wrapped = WRAPPED.replace("if (1) an Event", "if (1) no Event")
    found = finding(run(english(mta_b=wrapped)), "mta.party_b.zero_on_event")
    assert found.result is not Result.MATCH


def test_a_clause_in_the_next_paragraph_is_not_this_amounts():
    """A clause is bounded by its passage. One that stands in the paragraph
    after is not borrowed for the amount before it."""
    after = (
        "GBP 100,000\n\nIf an Event of Default has occurred, the Independent "
        "Amount shall be zero."
    )
    found = finding(run(english(mta_b=after)), "mta.party_b.zero_on_event")
    assert found.result is not Result.MATCH


def test_a_line_break_between_a_currency_and_its_number_is_read():
    rounding = ROUNDING.format(amount="EUR\n                 10,000")
    report = run(english(rounding=rounding))
    for term, value in (("amount", Result.MATCH), ("currency", Result.MATCH)):
        assert finding(report, f"rounding.delivery.{term}").result is value
    wrong = run(english(rounding=rounding), rounding__delivery__currency="GBP")
    assert finding(wrong, "rounding.delivery.currency").result is Result.MISMATCH


def both_parties(joined: str, amount: str = "GBP 50,000") -> read.Agreement:
    text = english_text().replace(
        "\u201cMinimum Transfer Amount\u201d means with respect to Party A: "
        "EUR 250,000\n\n",
        "",
    )
    one = "\u201cMinimum Transfer Amount\u201d means with respect to Party B: "
    start = text.index(one)
    end = text.index("(C) Rounding.")
    both = f"\u201cMinimum Transfer Amount\u201d means, with respect to {joined}, "
    text = text[:start] + both + amount + ".\n\n" + text[end:]
    return read.from_bytes(text.encode(), read.TEXT, "annex.txt")


@pytest.mark.parametrize("joined", ["Party A and Party B", "Party A, and Party B"])
def test_one_amount_for_both_parties_is_each_partys(joined):
    values = {
        "mta__party_a": "50000",
        "mta__party_b": "50000",
        "mta__party_a__currency": "GBP",
        "mta__party_b__currency": "GBP",
    }
    report = run(both_parties(joined), **values)
    for term in values:
        assert finding(report, term.replace("__", ".")).result is Result.MATCH
    wrong = run(both_parties(joined), **{**values, "mta__party_a": "60000"})
    assert finding(wrong, "mta.party_a").result is Result.MISMATCH


SIDE_BY_SIDE = (
    "CREDIT SUPPORT ANNEX\n\nto the Schedule to the\n\nISDA MASTER AGREEMENT\n\n"
    "dated as of 10 June 2024\n\nbetween\n\n"
    "    {names}\n"
    '         ("Party A")                    ("Party B")\n\n'
    "(ISDA Agreements Subject to English Law)\n"
)


def side_by_side(names: str) -> read.Agreement:
    text = english_text()
    text = SIDE_BY_SIDE.format(names=names) + text[text.index(OPENING) :]
    return read.from_bytes(text.encode(), read.TEXT, "annex.txt")


def test_two_names_side_by_side_over_their_roles_are_read():
    agreement = side_by_side("HARBOR BANK PLC      and      QUARRY FUNDING LIMITED")
    report = run(agreement, party_a="HARBOR BANK PLC", party_b="QUARRY FUNDING LIMITED")
    assert finding(report, "party_a").result is Result.MATCH
    assert finding(report, "party_b").result is Result.MATCH
    swapped = run(
        agreement, party_a="QUARRY FUNDING LIMITED", party_b="HARBOR BANK PLC"
    )
    assert finding(swapped, "party_a").result is Result.MISMATCH


def test_side_by_side_names_with_a_second_and_are_not_read():
    """With two "and"s the line does not show where the first name ends."""
    agreement = side_by_side("HARBOR AND DOCK BANK PLC   and   QUARRY FUNDING LIMITED")
    report = run(agreement, party_a="HARBOR AND DOCK BANK PLC")
    assert finding(report, "party_a").result is Result.NOT_FOUND
