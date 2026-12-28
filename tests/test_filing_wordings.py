"""Wordings met in real filings, each rebuilt on the invented annex. The
filings themselves are never committed (docs/REQUIREMENTS.md, section 6)."""

from __future__ import annotations

import pytest
from conftest import RECORD, annex, annex_text, finding, results, run

from mathlex_isda import find, forms, read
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
    # "10,000 units of Base Currency" writes no currency beside the amount.
    unstated = dict.fromkeys(
        ("rounding.delivery.currency", "rounding.return.currency"), "Not stated"
    )
    assert results(run(agreement)) == {
        **ALL_MATCH,
        **(unstated if "units of Base Currency" in sentence else {}),
    }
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
    assert finding(report, ZERO_A).quotes[0].text == (
        "provided that if an Event of Default exists with respect to a party, the "
        "Minimum Transfer Amount for that party shall be zero"
    )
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


def heading(*lines: str) -> read.Agreement:
    """The invented annex with its line of names replaced by these lines."""
    text = annex_text()
    start = text.index("between Harbor Bank")
    end = text.index("(Agreements Subject to")
    return text_agreement(text[:start] + "\n\n".join(lines) + "\n\n" + text[end:])


A, B = "Harbor Bank, N.A.", "Quarry Fund LP"
ROLE_A, ROLE_B = "(\u201cParty A\u201d)", "(\u201cParty B\u201d)"


@pytest.mark.parametrize(
    "lines",
    [
        ["between", A, ROLE_A + ",", "and", B, ROLE_B],
        ["dated as of June 10, 2024 between", A, ROLE_A, "and", B, ROLE_B],
        ["between", A, "and", B, ROLE_A, ROLE_B],
        ["between", A, B, "(formerly: Stone Fund LP)", "Party A", "Party B"],
        ["between", A.upper(), ROLE_A, B.upper(), ROLE_B],
    ],
)
def test_names_and_roles_on_lines_of_their_own(lines):
    report = run(heading(*lines))
    assert finding(report, "party_a").result is Result.MATCH
    assert finding(report, "party_b").result is Result.MATCH
    wrong = run(heading(*lines), party_a="Harbor Bank", party_b="Quarry Fund LLP")
    assert finding(wrong, "party_a").result is Result.MISMATCH
    assert finding(wrong, "party_b").result is Result.MISMATCH


def test_a_name_that_runs_over_two_lines_is_not_read():
    report = run(heading("between", "HARBOR BANK,", "N.A.", ROLE_A, B, ROLE_B))
    assert finding(report, "party_a").result is Result.NOT_FOUND
    assert finding(report, "party_b").result is Result.MATCH


@pytest.mark.parametrize(
    "lines",
    [
        [A, "between", B, "............ and ............", ROLE_A, ROLE_B],
        ["between", A, "and", B, ROLE_B, ROLE_A],
        ["between", A, "and", ROLE_A, ROLE_B],
    ],
)
def test_a_heading_laid_out_another_way_is_not_guessed_at(lines):
    report = run(heading(*lines))
    assert finding(report, "party_a").result is Result.NOT_FOUND
    assert finding(report, "party_b").result is Result.NOT_FOUND


RULED = "_" * 40
CAPACITY = (
    ", not in its individual capacity but solely as Trustee on behalf of the "
    "Supplemental Interest Trust relating to the Example Mortgage Loan Trust, "
    "Mortgage Pass-Through Certificates, Series 2007-1, created under the Pooling "
    "and Servicing Agreement dated as of June 1, 2007"
)


@pytest.mark.parametrize(
    "lines",
    [
        # Two columns, with a ruled line above each role.
        ["between", A, "and", B, RULED, ROLE_A, RULED, ROLE_B],
        # The capacity a trustee acts in, on the name's own long line.
        ["between", A, "and", B + CAPACITY, ROLE_A, ROLE_B],
        ["between", A, ROLE_A, "and", B + CAPACITY, ROLE_B],
        # A name and its role on one line each.
        [f"{A} {ROLE_A}", f"{B} {ROLE_B}"],
        [f"between {A} {ROLE_A},", "and", f"{B}, a Delaware statutory trust {ROLE_B}"],
        # Words that describe the party, on the lines after its name.
        [
            "between",
            A + ",",
            "an unlimited company incorporated",
            "under the laws of England and Wales",
            ROLE_A,
            "and",
            B,
            ROLE_B,
        ],
        [
            "between",
            A,
            "and",
            B + ", not in its",
            "individual capacity, but solely as Trustee",
            "of the Example Trust",
            ROLE_A,
            ROLE_B,
        ],
        # The role's label adds the other role the party has.
        [
            "between",
            A,
            "and",
            B,
            ROLE_A,
            "(\u201cParty B\u201d or \u201cSecured Party\u201d)",
        ],
        # "between" with the line's break still on it.
        ["between ", A, "and", B, ROLE_A, ROLE_B],
        # The role in the same sentence as the first name, the second over lines.
        [
            f"between {A} {ROLE_A},",
            "and",
            B + ",",
            "a New York common law trust",
            ROLE_B,
        ],
    ],
)
def test_layouts_that_filings_use_for_the_parties(lines):
    report = run(heading(*lines))
    for term, name in (("party_a", A), ("party_b", B)):
        found = finding(report, term)
        assert found.result is Result.MATCH, (term, found)
        assert found.quotes[0].text == name
    wrong = run(heading(*lines), party_a="Harbor Bank", party_b="Quarry Fund LLP")
    assert finding(wrong, "party_a").result is Result.MISMATCH
    assert finding(wrong, "party_b").result is Result.MISMATCH


def test_what_a_long_line_adds_after_a_name_is_shown_and_not_quoted():
    found = finding(
        run(heading("between", A, "and", B + CAPACITY, ROLE_A, ROLE_B)), "party_b"
    )
    assert found.quotes[0].text == B
    assert found.note.startswith("the agreement adds: not in its individual capacity")


@pytest.mark.parametrize(
    ("lines", "unread"),
    [
        # A name that itself runs over two lines: half a name is a wrong name.
        (
            [
                "between",
                A,
                "and",
                "QUARRY FUND,",
                "SERIES 2007-1",
                RULED,
                ROLE_A,
                RULED,
                ROLE_B,
            ],
            "party_b",
        ),
        (["between", "HARBOR", "BANK, N.A.", B, "and", ROLE_A, ROLE_B], "party_a"),
        # A blank for a name to be filled in.
        (
            [
                "between",
                "[HEDGE COUNTERPARTY], a [_______] " + ROLE_A,
                "and",
                f"{B} {ROLE_B}",
            ],
            "party_a",
        ),
        (
            ["between", "[Harbor Bank Trust 20[ ]-[ ]]", ROLE_A, "and", B, ROLE_B],
            "party_a",
        ),
        # Words about a party by its role.
        (
            [
                "between",
                A,
                ROLE_A,
                "and",
                "Each Party B specified on Appendix A to this Agreement, severally and not jointly",
                ROLE_B,
            ],
            "party_b",
        ),
    ],
)
def test_words_that_are_not_a_name_are_not_read_as_one(lines, unread):
    report = run(heading(*lines))
    assert finding(report, unread).result is Result.NOT_FOUND


def test_one_name_that_is_not_shown_does_not_spoil_the_other():
    """Words the kit does not know after Party A's name leave that name unread.
    Party B's still stands between "and" and the roles."""
    report = run(heading("between", A, "of the first part", "and", B, ROLE_A, ROLE_B))
    assert finding(report, "party_a").result is Result.NOT_FOUND
    assert finding(report, "party_b").result is Result.MATCH


def test_brackets_that_are_not_the_role_and_words_that_open_the_role():
    line = (
        f"between {A} (hereinafter referred to as \u201cParty A\u201d or \u201cPledgor\u201d) and "
        f"{B}, not in its individual capacity but solely as trustee (the \u201cTrustee\u201d) "
        "(hereinafter referred to as \u201cParty B\u201d or \u201cSecured Party\u201d)."
    )
    text = annex_text().replace(
        "with respect to Party A: $5,000,000", "for Pledgor: $5,000,000"
    )
    start, end = text.index("between Harbor Bank"), text.index("(Agreements Subject to")
    report = run(text_agreement(text[:start] + line + "\n\n" + text[end:]))
    assert finding(report, "party_a").result is Result.MATCH
    capacity = finding(report, "party_b")
    assert capacity.result is Result.MATCH
    assert capacity.quotes[0].text == B
    assert capacity.note == (
        "the agreement adds: not in its individual capacity but solely as trustee"
    )
    assert finding(report, "threshold.party_a").result is Result.MATCH


def test_words_between_a_partys_name_and_its_value():
    for filler in (
        "and any Valuation Date",
        "on any date of determination",
        "at any time",
    ):
        agreement = text_agreement(
            annex_text().replace(
                "means with respect to Party B: Infinity",
                f"means, with respect to Party B {filler}, infinity.",
            )
        )
        assert results(run(agreement)) == ALL_MATCH


def test_an_amount_with_a_condition_is_quoted_as_words_and_sets_the_flag():
    agreement = annex(
        threshold_a="zero if a Ratings Event has occurred and is continuing; otherwise, infinity."
    )
    for value in ("0", "infinity"):
        report = run(
            agreement,
            threshold__party_a=value,
            threshold__party_a__zero_on_event="true",
        )
        amount = finding(report, "threshold.party_a")
        assert (amount.result, amount.quotes[0].text) == (
            Result.NOT_READ,
            "zero if a Ratings Event has occurred and is continuing",
        )
        assert finding(report, "threshold.party_a.zero_on_event").result is Result.MATCH


def test_both_amounts_rounded_the_same_way():
    agreement = annex(
        rounding="The Delivery Amount and the Return Amount will be rounded down to the "
        "nearest integral multiple of $10,000."
    )
    report = run(agreement, rounding__delivery__direction="Down")
    assert results(report) == ALL_MATCH
    assert (
        finding(run(agreement), "rounding.delivery.direction").result is Result.MISMATCH
    )


def body_only(text: str) -> read.Agreement:
    return text_agreement(
        "EXECUTION COPY\n\n" + text[text.index("Paragraph 13. Elections") :]
    )


def test_an_exhibit_that_begins_at_its_elections_is_known_by_its_words():
    pledge = "\n(e) The Pledgor grants the Secured Party a security interest.\n"
    assert forms.detect(body_only(annex_text() + pledge)) == CSA_1994
    with pytest.raises(forms.UnknownFormError, match="which law"):
        forms.detect(body_only(annex_text()))
    variation = (
        pledge
        + "\n(f) Delivery Amount (VM), Return Amount (VM) and Posted Collateral (VM).\n"
    )
    assert forms.detect(body_only(annex_text() + variation)) == "csa-2016-vm-ny"
    initial = pledge + "\n(f) Delivery Amount (IM) and Posted Collateral (IM).\n"
    with pytest.raises(forms.UnknownFormError, match="initial margin"):
        forms.detect(body_only(annex_text() + initial))
    title_transfer = pledge + "\n(f) The Transferor transfers to the Transferee.\n"
    with pytest.raises(forms.UnknownFormError):
        forms.detect(body_only(annex_text() + title_transfer))


def inside(cover_lines: int, annex: str) -> read.Agreement:
    cover = "\n\n".join(
        f"Clause {n} of a pooling agreement." for n in range(1, cover_lines)
    )
    return text_agreement(cover + "\n\nEXHIBIT H\n\n" + annex)


PLEDGE = "\n(n) The Pledgor grants the Secured Party a security interest.\n"


def test_an_annex_inside_a_larger_document_is_found_by_its_own_lines():
    agreement = inside(300, annex_text() + PLEDGE)
    assert forms.detect(agreement) == CSA_1994
    assert results(run(agreement)) == ALL_MATCH


def test_an_annex_with_no_title_is_found_by_the_line_that_opens_its_elections():
    untitled = (
        annex_text()
        .replace("CREDIT SUPPORT ANNEX", "ANNEX A")
        .replace("(Agreements Subject to New York Law Only)", "(Bilateral Form)")
    )
    agreement = inside(300, untitled + PLEDGE)
    assert forms.detect(agreement) == CSA_1994
    report = run(agreement)
    assert finding(report, "mta.party_a").result is Result.MATCH
    assert finding(report, "party_a").result is Result.MATCH
    with pytest.raises(forms.UnknownFormError, match="which law"):
        forms.detect(inside(300, untitled))


def test_words_before_the_annex_in_a_larger_document_are_not_the_annex():
    stray = (
        "\u201cMinimum Transfer Amount\u201d means with respect to Party A: $999,999"
    )
    cover = "\n\n".join([stray, *(f"Clause {n}." for n in range(1, 60))])
    agreement = text_agreement(cover + "\n\n" + annex_text())
    found = finding(run(agreement), "mta.party_a")
    assert (found.result, len(found.quotes)) == (Result.MATCH, 1)


def test_a_document_with_no_annex_in_it_is_still_refused():
    cover = "\n\n".join(f"Clause {n} of a services agreement." for n in range(1, 40))
    with pytest.raises(forms.UnknownFormError, match="does not name"):
        forms.detect(text_agreement(cover + PLEDGE))


def test_a_title_repeated_before_the_elections_is_a_second_heading():
    second = (
        "CREDIT SUPPORT ANNEX\n\nElections and Variables\n\ndated as of June 12, 2024\n\n"
        "between\n\nHARBOR BANK, N.A.\n\n(\u201cParty A\u201d)\n\nand\n\nQUARRY FUND LP\n\n"
        "(\u201cParty B\u201d)\n\nParagraph 13. Elections and Variables"
    )
    text = annex_text(annex_date="").replace(
        "Paragraph 13. Elections and Variables", second
    )
    report = run(text_agreement(text))
    assert results(report) == ALL_MATCH
    assert len(finding(report, "party_a").quotes) == 2
    assert finding(report, "annex_date").quotes[0].text == "June 12, 2024"
    wrong = run(text_agreement(text), party_a="Harbor Bank")
    assert finding(wrong, "party_a").result is Result.AMBIGUOUS


def test_the_annexs_date_after_the_title_of_its_elections():
    title = (
        "Elections and Variables\n\nto the 1994 ISDA Credit Support Annex\n\ndated as of\n\n"
        "June 12, 2024\n\nbetween"
    )
    text = annex_text(annex_date="").replace("between Harbor", title + " Harbor", 1)
    untitled = text.replace(
        "CREDIT SUPPORT ANNEX to the Schedule to the", "Schedule to the"
    )
    report = run(text_agreement(untitled + PLEDGE))
    assert finding(report, "annex_date").result is Result.MATCH
    assert finding(report, "master_date").result is Result.MATCH


def test_a_ruled_line_is_never_a_name():
    rule = "_" * 40
    report = run(
        heading("between", A, "and", "QUARRY", "FUND LP", rule, ROLE_A, rule, ROLE_B)
    )
    # The ruled lines are left out. Party A's name stands between "between"
    # and "and"; Party B's runs over two lines, so it is not read.
    assert finding(report, "party_a").result is Result.MATCH
    assert finding(report, "party_b").result is Result.NOT_FOUND
    assert "_" not in finding(report, "party_a").quotes[0].text


@pytest.mark.parametrize(
    ("after", "added"),
    [
        (
            ",\nestablished as a Limited Liability company under the laws of Delaware",
            "established as a Limited Liability company under the laws of Delaware",
        ),
        (
            ", a Delaware limited liability company",
            "a Delaware limited liability company",
        ),
        (", a national banking association", "a national banking association"),
        (
            ", not individually, but solely as Trustee",
            "not individually, but solely as Trustee",
        ),
        (
            ", by Granite Bank National Association, not in its individual capacity",
            "by Granite Bank National Association, not in its individual capacity",
        ),
        (
            ", on behalf of each of its series, severally but not jointly",
            "on behalf of each of its series, severally but not jointly",
        ),
        (
            ", acting in respect of the Slate Fund",
            "acting in respect of the Slate Fund",
        ),
        (" organized under the laws of England", "organized under the laws of England"),
    ],
)
def test_a_name_ends_before_the_words_that_describe_the_party(after, added):
    for lines in (
        ["between", A + after, ROLE_A, "and", B + after, ROLE_B],
        [f"between {A}{after} {ROLE_A} and {B}{after} {ROLE_B}"],
    ):
        report = run(heading(*lines))
        for term, name in (("party_a", A), ("party_b", B)):
            found = finding(report, term)
            assert (found.result, found.quotes[0].text) == (Result.MATCH, name)
            assert found.note == f"the agreement adds: {added}"
        wrong = run(heading(*lines), party_a="Harbor Bank", party_b="Quarry Fund LLP")
        assert finding(wrong, "party_a").result is Result.MISMATCH
        assert finding(wrong, "party_b").result is Result.MISMATCH


def test_a_comma_inside_a_name_stays_and_one_that_ends_its_line_goes():
    report = run(heading("between", A + ",", ROLE_A, "and", B + ",", ROLE_B))
    for term, name in (("party_a", A), ("party_b", B)):
        found = finding(report, term)
        assert (found.result, found.quotes[0].text, found.note) == (
            Result.MATCH,
            name,
            "",
        )
    assert "," in finding(report, "party_a").quotes[0].text


def test_a_joining_word_on_the_names_own_line_is_not_part_of_the_name():
    report = run(heading("between", A, ROLE_A, f"and {B}", ROLE_B))
    found = finding(report, "party_b")
    assert (found.result, found.quotes[0].text) == (Result.MATCH, B)


def test_words_after_a_name_that_the_kit_does_not_know_stay_in_the_quote():
    """The list of describing words is closed. Others are quoted with the
    name, so the term is a Mismatch for a person to look at, as before."""
    lines = ["between", f"{A}, formerly known as Pier Bank", ROLE_A, "and", B, ROLE_B]
    found = finding(run(heading(*lines)), "party_a")
    assert found.result is Result.MISMATCH
    assert found.note == (
        'differs: check the name (only the agreement has "formerly known as Pier Bank")'
    )
    assert found.quotes[0].text == f"{A}, formerly known as Pier Bank"


# --------------------------------------------------------------------------
# An exhibit whose text is not split into lines
# --------------------------------------------------------------------------

CONFIRMATION = (
    "CONFIRMATION. The purpose of this letter agreement is to confirm the terms of "
    "the transaction entered into between Other Bank N.A (\u201cParty A\u201d) and "
    "Other Fund LP (\u201cParty B\u201d) on the trade date. "
) * 3


def unsplit_exhibit() -> read.Agreement:
    """A confirmation, then the annex, each one long passage: the layout of a
    filing set in fixed-width text. The confirmation names other parties."""
    titled = annex_text().replace(
        "CREDIT SUPPORT ANNEX dated as of June 12, 2024 to the Schedule to the",
        "ANNEX A\n      CREDIT SUPPORT ANNEX\ndated as of June 12, 2024 to the Schedule to the",
    )
    schedule = "Schedule of notional amounts. " * 20
    text = "\n\n".join([CONFIRMATION, schedule, titled.replace("\n\n", "\n")])
    return read.from_bytes(text.encode(), read.TEXT, "exhibit.txt")


def test_a_name_comes_from_the_annex_and_never_from_what_is_before_it():
    """The fifth held-out test's one wrong reading. With no line that is the
    title alone, the kit took the whole file for the annex and read a party's
    name from the confirmation's opening sentence."""
    agreement = unsplit_exhibit()
    assert [len(passage.text) > 300 for passage in agreement.passages] == [True] * 3
    report = run(agreement)
    assert finding(report, "party_a").quotes[0].text == "Harbor Bank, N.A."
    assert finding(report, "party_b").quotes[0].text == "Quarry Fund LP"
    assert results(report) == dict.fromkeys(results(report), "Match")
    # The parties the confirmation names are not the annex's, whatever a
    # record says.
    theirs = run(agreement, party_a="Other Bank N.A", party_b="Other Fund LP")
    assert finding(theirs, "party_a").result is Result.MISMATCH
    assert finding(theirs, "party_b").result is Result.MISMATCH


def test_a_heading_reaches_back_over_short_lines_only():
    """Lines of a heading may come before its title. A long passage before
    them is not one of those lines."""
    prose = "The parties have entered into the transactions described above. " * 6
    text = annex_text().replace(
        "CREDIT SUPPORT ANNEX dated as of June 12, 2024",
        f"{prose}\n\nExhibit A\n\nCREDIT SUPPORT ANNEX dated as of June 12, 2024",
    )
    agreement = read.from_bytes(text.encode(), read.TEXT, "annex.txt")
    start, _ = find.start_of(agreement)
    first = find.heading_start(agreement, start)
    assert agreement.passages[first].text == "Exhibit A"
    assert results(run(agreement)) == dict.fromkeys(RECORD, "Match")


# Found by the sixth held-out test.

NO_LAW = ("(Agreements Subject to New York Law Only)", "(Bilateral Form)")


def test_a_pledge_annex_is_recognised_though_the_filing_says_transferor_in_passing():
    """A novation confirmation or a form of transfer certificate around the
    annex names a "Transferor". The annex still speaks of the Pledgor."""
    stray = "\n\nNovation Confirmation. Transferor: Harbor Management LLC\n"
    text = annex_text().replace(*NO_LAW) + PLEDGE + PLEDGE + stray
    assert forms.detect(text_agreement(text)) == CSA_1994


def test_an_annex_that_speaks_more_of_the_transferor_is_not_taken_for_a_pledge():
    transfers = "\n\nThe Transferor will transfer Eligible Credit Support.\n" * 3
    text = annex_text().replace(*NO_LAW) + PLEDGE + transfers
    with pytest.raises(forms.UnknownFormError, match="which law"):
        forms.detect(text_agreement(text))


@pytest.mark.parametrize(
    ("rounding", "delivery", "back", "currency"),
    [
        (
            "The Delivery Amount will be rounded up and the Return Amount will be "
            "rounded down to the nearest USD$10,000.",
            "10000",
            "10000",
            "USD",
        ),
        (
            "The Delivery Amount will be rounded up to the nearest USD$10,000 and the "
            "Return Amount will be rounded down to the nearest $1,000.",
            "10000",
            "1000",
            "USD",
        ),
        (
            "The Delivery Amounts will be rounded up and Return Amounts will be "
            "rounded down to the nearest integral multiple of U.S. $10,000.",
            "10000",
            "10000",
            "USD",
        ),
    ],
)
def test_rounding_to_the_nearest_amount_with_no_word_multiple(
    rounding, delivery, back, currency
):
    agreement = annex(rounding=rounding)
    report = run(
        agreement, rounding__delivery__amount=delivery, rounding__return__amount=back
    )
    assert results(report) == ALL_MATCH
    assert finding(report, "rounding.delivery.currency").record_value == currency
    # Change one fact: the record's amount no longer matches.
    wrong = run(agreement, rounding__delivery__amount="20000")
    assert finding(wrong, "rounding.delivery.amount").result is Result.MISMATCH
    turned = run(agreement, rounding__return__direction="Up")
    assert finding(turned, "rounding.return.direction").result is Result.MISMATCH


def test_a_rounding_sentence_with_its_verb_missing_is_not_read():
    """A filing wrote "The Delivery Amount up to the nearest ...". The kit
    does not supply the missing words."""
    agreement = annex(
        rounding="The Delivery Amount up to the nearest integral multiple of $10,000 "
        "and the Return Amount will be rounded down to the nearest integral "
        "multiple of $10,000."
    )
    assert (
        finding(run(agreement), "rounding.delivery.direction").result
        is Result.NOT_FOUND
    )
