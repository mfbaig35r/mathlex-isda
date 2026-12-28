"""Negative controls (docs/REQUIREMENTS.md, section 8): the agreement says the
same thing another way, and the kit must not report a Mismatch. Each control
sits beside a planted error in the same wording, which must still be caught."""

from __future__ import annotations

import pytest
from conftest import RECORD, ROUNDING, annex, annex_text, finding, results, run

from mathlex_isda import read
from mathlex_isda.report import Result

ALL_MATCH = dict.fromkeys(RECORD, "Match")
DEFAULT_TIME = "10:00 a.m., New York time, on a Local Business Day, unless otherwise specified here: {}"
DEFAULT_CURRENCY = "United States Dollars, unless otherwise specified here: {}"


def control(term: str, wrong: str, no_currency: str = "", **wording: str) -> None:
    """The reworded annex still matches, and a wrong record is still caught.
    An amount written with no currency before it leaves its currency term
    No currency found: the agreement says nothing to check the record's against."""
    agreement = annex(**wording)
    unstated = {f"{no_currency}.currency": "No currency found"} if no_currency else {}
    assert results(run(agreement)) == {**ALL_MATCH, **unstated}
    assert (
        finding(run(agreement, **{term.replace(".", "__"): wrong}), term).result
        is Result.MISMATCH
    )


@pytest.mark.parametrize(
    "wording",
    [
        "USD 250,000",
        "$250,000.00",
        "U.S.$250,000",
        "US$ 250,000",
        "250,000",
        "USD250000",
    ],
)
def test_n1_how_an_amount_is_written(wording):
    bare = "mta.party_a" if wording[0].isdigit() else ""
    control("mta.party_a", "250001", no_currency=bare, mta_a=wording)


@pytest.mark.parametrize(
    "wording", ["USD 5 million", "$5.0 million", "5,000 thousand", "USD 0.005 billion"]
)
def test_n2_an_amount_in_words_of_scale(wording):
    bare = "threshold.party_a" if wording[0].isdigit() else ""
    control("threshold.party_a", "6000000", no_currency=bare, threshold_a=wording)


@pytest.mark.parametrize("wording", ["Zero", "USD Zero", "zero", "$0", "Nil"])
def test_n2_zero_in_words(wording):
    agreement = annex(threshold_a=wording)
    assert (
        finding(run(agreement, threshold__party_a="0"), "threshold.party_a").result
        is Result.MATCH
    )
    assert (
        finding(run(agreement, threshold__party_a="1"), "threshold.party_a").result
        is Result.MISMATCH
    )


@pytest.mark.parametrize(
    "wording",
    [
        "June 10, 2024",
        "June 10 2024",
        "June 10th, 2024",
        "10th June 2024",
        "10 June, 2024",
        "10th day of June, 2024",
        "Jun. 10, 2024",
        "JUNE 10, 2024",
    ],
)
def test_n3_how_a_date_is_written(wording):
    for wrong in ("2024-06-11", "2024-07-10", "2023-06-10"):
        control("master_date", wrong, master_date=wording)


@pytest.mark.parametrize(
    "wording", ["1:00 p.m.", "1.00pm", "13:00", "1:00 P.M.", "01:00 pm", "1:00pm."]
)
def test_n4_how_a_time_is_written(wording):
    for wrong in ("01:00", "13:30", "14:00"):
        control(
            "notification_time.party_a", wrong, notification=f"{wording}, New York time"
        )


@pytest.mark.parametrize("wording", ["12 noon", "noon", "12:00 p.m.", "12:00 noon"])
def test_n4_noon(wording):
    agreement = annex(notification=f"{wording}, New York time")
    term = "notification_time.party_a"
    assert (
        finding(run(agreement, notification_time__party_a="12:00"), term).result
        is Result.MATCH
    )
    assert (
        finding(run(agreement, notification_time__party_a="00:00"), term).result
        is Result.MISMATCH
    )


@pytest.mark.parametrize(
    "wording", ["United States Dollars", "U.S. Dollars", "USD", "US Dollars"]
)
def test_n5_how_a_currency_is_named(wording):
    control("base_currency", "EUR", base_currency=wording)


@pytest.mark.parametrize(
    "wording", ["New York time", "New York City time", "NEW YORK time"]
)
def test_n5_how_a_city_is_named(wording):
    control(
        "notification_time.party_a.city", "GBLO", notification=f"1:00 p.m., {wording}"
    )


def html(**wording: str) -> read.Agreement:
    """The invented annex as HTML, one paragraph each, markup left as given."""
    paragraphs = annex_text(**wording).strip().split("\n\n")
    page = (
        "<html><body>" + "".join(f"<p>{p}</p>" for p in paragraphs) + "</body></html>"
    )
    return read.from_bytes(page.encode(), read.HTML, "annex.htm")


@pytest.mark.parametrize(
    "wording",
    [
        {"mta_a": "$250,<b>000</b>"},
        {"mta_a": "<i>$250,000</i>"},
        {"notification": "1:00&nbsp;p.m., New&nbsp;York time"},
        {"notification": "1:00 p.m., New<br>York time"},
        {"notification": "1:00 p.m.,  New   York time"},
        {"party_a": "Harbor&nbsp;Bank,<br>N.A."},
        {"base_currency": "United<br>States&nbsp;&nbsp;Dollars"},
    ],
)
def test_n6_typography_and_markup(wording):
    agreement = html(**wording)
    assert results(run(agreement)) == ALL_MATCH
    assert (
        finding(run(agreement, mta__party_a="250001"), "mta.party_a").result
        is Result.MISMATCH
    )
    wrong_city = run(agreement, notification_time__party_a__city="GBLO")
    assert (
        finding(wrong_city, "notification_time.party_a.city").result is Result.MISMATCH
    )


def test_n6_straight_quotes_for_curly():
    text = annex_text().replace("\u201c", '"').replace("\u201d", '"')
    agreement = read.from_bytes(text.encode(), read.TEXT, "annex.txt")
    assert results(run(agreement)) == ALL_MATCH


def test_n9_paragraphs_relettered_and_moved():
    text = annex_text()
    for old, new in (
        ("(A)", "(iv)"),
        ("(B)", "(v)"),
        ("(C)", "(vi)"),
        ("(c)", "(f)"),
        ("(d)", "(g)"),
    ):
        text = text.replace(old, new)
    head, _, body = text.partition("Paragraph 13. Elections and Variables\n\n")
    moved = "\n\n".join(reversed(body.strip().split("\n\n")))
    agreement = read.from_bytes((head + moved + "\n").encode(), read.TEXT, "annex.txt")
    assert results(run(agreement)) == ALL_MATCH
    assert (
        finding(run(agreement, mta__party_a="250001"), "mta.party_a").result
        is Result.MISMATCH
    )


def test_n10_one_sentence_for_both_parties():
    text = annex_text().replace(
        "with respect to Party A: $250,000",
        "with respect to Party A and Party B: $250,000",
    )
    start = text.index(
        "\u201cMinimum Transfer Amount\u201d means with respect to Party B"
    )
    text = text[:start] + text[text.index("(C) Rounding") :]
    agreement = read.from_bytes(text.encode(), read.TEXT, "annex.txt")
    both = {
        "mta__party_a": "250000",
        "mta__party_b": "250000",
        "mta__party_b__zero_on_event": "false",
    }
    report = run(agreement, **both)
    assert finding(report, "mta.party_a").result is Result.MATCH
    assert finding(report, "mta.party_b").result is Result.MATCH
    wrong = run(agreement, **{**both, "mta__party_b": "100000"})
    assert finding(wrong, "mta.party_b").result is Result.MISMATCH


@pytest.mark.parametrize(
    "nothing", ["Not specified", "None specified", "................", "", "N/A"]
)
def test_n11_a_form_default_stands_when_nothing_is_specified(nothing):
    agreement = annex(
        notification=DEFAULT_TIME.format(nothing),
        base_currency=DEFAULT_CURRENCY.format(nothing),
    )
    times = {
        "notification_time__party_a": "10:00",
        "notification_time__party_b": "10:00",
    }
    assert results(run(agreement, **times)) == ALL_MATCH
    assert (
        finding(run(agreement), "notification_time.party_a").result is Result.MISMATCH
    )
    assert (
        finding(run(agreement, base_currency="EUR"), "base_currency").result
        is Result.MISMATCH
    )


def test_n11_what_is_specified_replaces_the_default():
    agreement = annex(
        notification=DEFAULT_TIME.format("1:00 p.m., London time"),
        base_currency=DEFAULT_CURRENCY.format("Euro"),
    )
    report = run(agreement)
    assert finding(report, "notification_time.party_a").result is Result.MATCH
    assert finding(report, "notification_time.party_a.city").result is Result.MISMATCH
    assert finding(report, "base_currency").result is Result.MISMATCH
    assert (
        finding(run(agreement, base_currency="EUR"), "base_currency").result
        is Result.MATCH
    )


def test_n11_something_specified_that_the_kit_cannot_read_is_not_read():
    agreement = annex(
        notification=DEFAULT_TIME.format("the close of business in Tokyo")
    )
    found = finding(run(agreement), "notification_time.party_a")
    assert found.result is Result.NOT_READ
    assert found.quotes[0].text == "the close of business in Tokyo"


@pytest.mark.parametrize(
    "sentence",
    [
        ROUNDING.format(amount="USD 10,000"),
        "The Delivery Amount and the Return Amount will be rounded up and down to the "
        "nearest integral multiple of $10,000, respectively.",
        "The Delivery Amount will be rounded up to the nearest integral multiple of $10,000. "
        "The Return Amount will be rounded down to the nearest integral multiple of $10,000.",
        "The Delivery Amount (VM) and the Return Amount (VM) will be rounded up and down "
        "respectively to the nearest integral multiple of $10,000",
    ],
)
def test_rounding_in_one_sentence_or_two(sentence):
    control("rounding.return.direction", "Up", rounding=sentence)
    control("rounding.delivery.amount", "50000", rounding=sentence)


def test_n7_parties_called_by_other_names():
    text = (
        annex_text()
        .replace(
            "(\u201cParty A\u201d)", "(\u201cParty A\u201d or the \u201cBank\u201d)"
        )
        .replace(
            "(\u201cParty B\u201d)",
            "(the \u201cCounterparty\u201d or \u201cParty B\u201d)",
        )
        .replace("with respect to Party A:", "with respect to the Bank:")
        .replace("with respect to Party B:", "with respect to Counterparty:")
    )
    agreement = read.from_bytes(text.encode(), read.TEXT, "annex.txt")
    assert results(run(agreement)) == ALL_MATCH
    swapped = run(agreement, mta__party_a="100000", mta__party_b="250000")
    assert finding(swapped, "mta.party_a").result is Result.MISMATCH
    assert finding(swapped, "mta.party_b").result is Result.MISMATCH


def test_n7_a_name_the_heading_does_not_give_is_not_guessed():
    text = annex_text().replace("with respect to Party A:", "with respect to the Bank:")
    agreement = read.from_bytes(text.encode(), read.TEXT, "annex.txt")
    assert finding(run(agreement), "threshold.party_a").result is Result.NOT_FOUND
