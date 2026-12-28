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
