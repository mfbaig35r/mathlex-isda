"""Wordings met in real filings, each rebuilt on the invented annex. The
filings themselves are never committed (docs/REQUIREMENTS.md, section 6)."""

from __future__ import annotations

import pytest
from conftest import RECORD, annex, annex_text, finding, results, run

from mathlex_isda import forms, read
from mathlex_isda.report import Result
from mathlex_isda.terms import CSA_1994

ALL_MATCH = dict.fromkeys(RECORD, "Match")


def text_agreement(text: str) -> read.Agreement:
    return read.from_bytes(text.encode(), read.TEXT, "annex.txt")


def test_a_statement_that_names_each_party_on_its_own_line():
    text = annex_text().replace(
        "means with respect to Party A: $5,000,000\n\n\u201cThreshold\u201d means with respect to Party B: Infinity",
        "means:\n\nWith respect to Party A, $5,000,000; unless a \u201cSpecified Condition\u201d has "
        "occurred, in which case Party A\u2019s Threshold is zero.\n\nWith respect to Party B, infinity.",
    )
    report = run(text_agreement(text), threshold__party_a__zero_on_event="true")
    assert results(report) == {**ALL_MATCH, "threshold.party_a.zero_on_event": "Match"}
    wrong = run(text_agreement(text), threshold__party_b="0")
    assert finding(wrong, "threshold.party_b").result is Result.MISMATCH


def test_one_statement_for_a_party_meaning_each():
    text = annex_text().replace(
        "means with respect to Party A: $250,000",
        "means, with respect to a party, USD 250,000",
    )
    start = text.index(
        "\u201cMinimum Transfer Amount\u201d means with respect to Party B"
    )
    text = text[:start] + text[text.index("(C) Rounding") :]
    values = {"mta__party_b": "250000", "mta__party_b__zero_on_event": "false"}
    report = run(text_agreement(text), **values)
    assert finding(report, "mta.party_a").result is Result.MATCH
    assert finding(report, "mta.party_b").result is Result.MATCH


def test_a_value_introduced_by_shall_be():
    control = annex(threshold_a="shall be USD 5,000,000")
    assert results(run(control)) == ALL_MATCH


def test_a_forms_pointer_to_the_elections_is_not_a_statement():
    pointer = (
        "\u201cMinimum Transfer Amount\u201d means, with respect to a party, the amount "
        "specified as such for that party in Paragraph 13; if no amount is specified, zero.\n\n"
        "\u201cNotification Time\u201d has the meaning specified in Paragraph 13.\n\n"
    )
    text = annex_text().replace(
        "Paragraph 13. Elections", pointer + "Paragraph 13. Elections"
    )
    assert results(run(text_agreement(text))) == ALL_MATCH


@pytest.mark.parametrize(
    "sentence",
    [
        "The Delivery Amount and the Return Amount shall be rounded up and down respectively "
        "to the nearest integral multiple of USD 10,000.",
        "\u201cRounding\u201d means the Delivery Amount will be rounded up and the Return Amount "
        "will be rounded down to the nearest multiple of USD 10,000.",
        "The Delivery Amount will be rounded up to the nearest integral amount of $10,000. The "
        "Return Amount will be rounded down to the nearest integral amount of $10,000 unless "
        "the exposure is zero.",
        "The Delivery Amount (VM/IA) will be rounded up to the nearest integral multiple of "
        "10,000 units of Base Currency and the Return Amount (VM) will be rounded down to the "
        "nearest integral multiple of 10,000 units of Base Currency.",
    ],
)
def test_rounding_as_filings_word_it(sentence):
    agreement = annex(rounding=sentence)
    assert results(run(agreement)) == ALL_MATCH
    wrong = run(
        agreement,
        rounding__return__amount="50000",
        rounding__delivery__direction="Down",
    )
    assert finding(wrong, "rounding.return.amount").result is Result.MISMATCH
    assert finding(wrong, "rounding.delivery.direction").result is Result.MISMATCH


def test_a_page_number_between_two_halves_of_a_sentence():
    whole = "rounded up and down respectively to the nearest"
    text = annex_text().replace(
        whole, "rounded up and down\n\n2\n\nrespectively to the nearest"
    )
    assert whole not in text
    assert results(run(text_agreement(text))) == ALL_MATCH


def test_a_city_followed_by_its_state():
    agreement = annex(
        notification="1:00 p.m. New York, New York time on a Local Business Day"
    )
    assert results(run(agreement)) == ALL_MATCH


def test_two_times_under_one_label_are_ambiguous():
    agreement = annex(
        notification="\n\n(A) in respect of each intraday date: 9:00 a.m., New York time; and\n\n"
        "(B) in respect of each other date: 1:00 p.m., New York City time."
    )
    found = finding(run(agreement), "notification_time.party_a")
    assert found.result is Result.AMBIGUOUS
    assert [quote.text for quote in found.quotes] == ["9:00 a.m.", "1:00 p.m."]


def test_a_master_agreement_dated_without_as_of():
    text = annex_text().replace(
        "Master Agreement dated as of", "Master Agreement dated"
    )
    assert results(run(text_agreement(text))) == ALL_MATCH


def test_the_form_is_known_by_its_words_when_the_heading_names_no_law():
    text = annex_text().replace(
        "(Agreements Subject to New York Law Only)", "(Bilateral Form)"
    )
    with pytest.raises(forms.UnknownFormError):
        forms.detect(text_agreement(text))
    pledge = text + "\nThe Pledgor grants the Secured Party a security interest.\n"
    assert forms.detect(text_agreement(pledge)) == CSA_1994
    transfer = pledge + "\nThe Transferor transfers to the Transferee.\n"
    with pytest.raises(forms.UnknownFormError):
        forms.detect(text_agreement(transfer))


def test_a_mention_of_initial_margin_in_the_text_does_not_refuse_the_annex():
    text = annex_text().replace(
        "Paragraph 13. Elections",
        "This Annex does not cover initial margin.\n\nParagraph 13. Elections",
    )
    assert forms.detect(text_agreement(text)) == CSA_1994


SOLE_ROLES = (
    "\u201c(b) Secured Party and Pledgor. Notwithstanding anything in this Annex to the "
    "contrary, (i) all references in this Annex to the \u201cSecured Party\u201d, and all "
    "references in Paragraph 9 to \u201cother party\u201d, will be to Party A exclusively, and "
    "(ii) all references in this Annex to the \u201cPledgor\u201d, and the reference in "
    "Paragraph 11 to \u201ca party\u201d, will be to Party B exclusively.\u201d\n\n"
)


def by_role(text: str) -> str:
    return text.replace("with respect to Party A:", "for Secured Party:").replace(
        "with respect to Party B:", "with respect to Pledgor:"
    )


def test_a_role_given_to_one_party_alone_names_that_party():
    text = by_role(annex_text()).replace(
        "Paragraph 13. Elections", SOLE_ROLES + "Paragraph 13. Elections"
    )
    agreement = text_agreement(text)
    assert results(run(agreement)) == ALL_MATCH
    swapped = run(
        agreement, threshold__party_a="infinity", threshold__party_b="5000000"
    )
    assert finding(swapped, "threshold.party_a").result is Result.MISMATCH
    assert finding(swapped, "threshold.party_b").result is Result.MISMATCH


def test_a_role_is_not_a_name_unless_the_agreement_says_so():
    """In the printed form either party may be the Secured Party."""
    plain = text_agreement(by_role(annex_text()))
    either = (
        "(b) Secured Party and Pledgor. All references in this Annex to the \u201cSecured "
        "Party\u201d will be to either party when acting in that capacity.\n\n"
    )
    stated = text_agreement(
        by_role(annex_text()).replace("Paragraph 13.", either + "Paragraph 13.")
    )
    for agreement in (plain, stated):
        report = run(agreement)
        assert finding(report, "threshold.party_a").result is Result.NOT_FOUND
        # Party B's amount is not located; only its proviso is, and that is
        # not an amount. Either way the term is a miss, never a reading.
        assert finding(report, "mta.party_b").result is Result.NOT_READ


def test_a_role_given_to_both_parties_names_neither():
    both = SOLE_ROLES.replace("Party B exclusively", "Party A exclusively").replace(
        "\u201cPledgor\u201d", "\u201cSecured Party\u201d"
    ) + SOLE_ROLES.replace("Party A exclusively", "Party B exclusively")
    text = by_role(annex_text()).replace(
        "Paragraph 13. Elections", both + "Paragraph 13. Elections"
    )
    assert (
        finding(run(text_agreement(text)), "threshold.party_a").result
        is Result.NOT_FOUND
    )


def test_an_annex_inside_another_document_is_read_from_its_own_title():
    cover = "\n\n".join(
        [
            "Amendment Agreement",
            "Dated: 1 March, 2025",
            "Between: the parties named below.",
        ]
        + [
            f"({n}) The parties agree to clause {n} of this amendment."
            for n in range(1, 40)
        ]
    )
    agreement = text_agreement(cover + "\n\n" + annex_text())
    assert forms.detect(agreement) == CSA_1994
    assert results(run(agreement)) == ALL_MATCH


ANY_PARTY = (
    "$100,000, provided that if an Event of Default exists with respect to a party, the "
    "Minimum Transfer Amount for that party shall be zero."
)
SUCH_PARTY = (
    "$100,000, provided however, that if such party is a Defaulting Party at the time, "
    "the Minimum Transfer Amount shall mean zero with respect to such party."
)
ZERO_A, ZERO_B = "mta.party_a.zero_on_event", "mta.party_b.zero_on_event"


def test_a_proviso_about_a_party_covers_both_parties():
    agreement = annex(mta_b=ANY_PARTY)
    report = run(agreement, mta__party_a__zero_on_event="true")
    assert finding(report, ZERO_A).result is Result.MATCH
    assert finding(report, ZERO_B).result is Result.MATCH
    assert finding(report, ZERO_A).quotes[0].text == "shall be zero"
    wrong = run(agreement, mta__party_a__zero_on_event="false")
    assert finding(wrong, ZERO_A).result is Result.MISMATCH


def test_a_proviso_about_such_party_covers_only_the_party_just_named():
    report = run(annex(mta_b=SUCH_PARTY), mta__party_a__zero_on_event="true")
    assert finding(report, ZERO_A).result is Result.NOT_STATED
    assert finding(report, ZERO_B).result is Result.MATCH


def test_a_proviso_naming_one_party_covers_only_that_party():
    """The invented annex's own proviso names Party B."""
    report = run(annex(), mta__party_a__zero_on_event="true")
    assert finding(report, ZERO_A).result is Result.NOT_STATED


def test_a_proviso_about_a_party_does_not_cross_to_another_term():
    report = run(annex(mta_b=ANY_PARTY), threshold__party_a__zero_on_event="true")
    assert (
        finding(report, "threshold.party_a.zero_on_event").result is Result.NOT_STATED
    )
