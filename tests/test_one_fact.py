"""Change one fact that matters, and the result must change.

The other tests change the record and expect a Mismatch, or reword the
agreement harmlessly and expect no change. These keep the record fixed and
change one legally meaningful fact in the agreement: the party, the currency,
the trigger, the amount a clause is about. A Match after such a change would
mean the kit's evidence did not support what it reported.

Several of these were found by trying to make the kit agree when it should
not. Each first appeared as a false Match.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import RECORD, WORDING, annex, annex_text, finding, results, run
from test_record import cdm

from mathlex_isda import read, record
from mathlex_isda.check import check
from mathlex_isda.cli import main
from mathlex_isda.record import Record
from mathlex_isda.report import Report, Result
from mathlex_isda.terms import CSA_1994

PROVISO = WORDING["mta_b"]
ZERO_B = "mta.party_b.zero_on_event"
DEFAULT = "if an Event of Default has occurred with respect to Party B"


def changed(old: str, new: str) -> read.Agreement:
    assert old in PROVISO
    return annex(mta_b=PROVISO.replace(old, new))


def test_the_unchanged_annex_matches_so_each_change_below_is_the_cause():
    assert results(run(annex())) == dict.fromkeys(RECORD, "Match")


@pytest.mark.parametrize(
    "trigger",
    [
        "on the first anniversary of this Annex",
        "if Party B so elects by notice",
        "after the Termination Date",
    ],
)
def test_an_amount_that_falls_to_zero_for_another_reason_is_not_a_default_proviso(
    trigger,
):
    found = finding(run(changed(DEFAULT, trigger)), ZERO_B)
    assert found.result is Result.NOT_READ
    assert trigger in found.quotes[0].text


@pytest.mark.parametrize(
    "trigger",
    [
        "if a Potential Event of Default has occurred with respect to Party B",
        "if Party B is a Defaulting Party",
        "if a Ratings Event has occurred and is continuing",
        "while a Specified Condition exists with respect to Party B",
    ],
)
def test_a_default_proviso_worded_another_way_still_matches(trigger):
    found = finding(run(changed(DEFAULT, trigger)), ZERO_B)
    assert found.result is Result.MATCH
    assert found.quotes[0].text.endswith("the Minimum Transfer Amount shall be zero")


@pytest.mark.parametrize("other", ["Threshold", "Independent Amount", "Return Amount"])
def test_a_proviso_about_another_amount_is_not_about_this_one(other):
    found = finding(
        run(changed("the Minimum Transfer Amount shall", f"the {other} shall")), ZERO_B
    )
    assert found.result is Result.NOT_READ
    assert f"the {other} shall be zero" in found.quotes[0].text


def test_a_proviso_that_names_this_amount_last_is_about_it():
    clause = "the Threshold and the Minimum Transfer Amount shall"
    found = finding(run(changed("the Minimum Transfer Amount shall", clause)), ZERO_B)
    assert found.result is Result.MATCH
    implied = finding(
        run(changed("the Minimum Transfer Amount shall", "it shall")), ZERO_B
    )
    assert implied.result is Result.MATCH


def test_a_proviso_that_names_only_the_other_party_is_not_this_partys():
    found = finding(
        run(changed("with respect to Party B", "with respect to Party A")), ZERO_B
    )
    assert found.result is Result.NO_CLAUSE
    assert found.quotes[0].text == ""


def test_a_role_is_named_only_as_a_whole_word():
    """ "A Defaulting Party at the time" does not name Party A."""
    clause = "if such party is a Defaulting Party at the time"
    assert finding(run(changed(DEFAULT, clause)), ZERO_B).result is Result.MATCH


@pytest.mark.parametrize(
    ("wording", "amount", "currency"),
    [
        ("EUR 250,000", "Match", "Mismatch"),
        ("EURO 250,000", "Match", "Mismatch"),
        ("GBP 250,000", "Match", "Mismatch"),
        ("\u00a3250,000", "Match", "Mismatch"),
        ("SEK 250,000", "Not read", "No currency found"),
        ("\u20ac250,000", "Not read", "Not read"),
        ("250,000", "Match", "No currency found"),
    ],
)
def test_the_same_number_in_another_currency_is_never_all_clear(
    wording, amount, currency
):
    report = run(annex(mta_a=wording))
    assert finding(report, "mta.party_a").result.value == amount
    assert finding(report, "mta.party_a.currency").result.value == currency
    assert not report.all_match


def test_a_record_in_another_currency_is_a_mismatch_the_kernel_decides():
    """The record keeps its currency, so two records that differ only in it
    are different documents to the kernel."""
    dollars = record.from_cdm(cdm())
    data = cdm()
    elected = data["agreementTerms"]["agreement"]["creditSupportAgreementElections"][
        "creditSupportObligations"
    ]["minimumTransferAmount"]["partyElection"]
    elected[0]["fixedAmount"]["amount"]["unit"]["currency"]["@data"] = "EUR"
    euros = record.from_cdm(data)
    assert (
        dollars.values["mta.party_a.currency"],
        euros.values["mta.party_a.currency"],
    ) == (
        "USD",
        "EUR",
    )
    one, other = (check(annex(), stated, CSA_1994) for stated in (dollars, euros))
    assert finding(one, "mta.party_a.currency").result is Result.MATCH
    assert finding(other, "mta.party_a.currency").result is Result.MISMATCH
    assert finding(other, "mta.party_a").result is Result.MATCH
    assert one.bundle != other.bundle


def test_an_amount_of_nothing_has_no_currency_to_check():
    data = cdm()
    elected = data["agreementTerms"]["agreement"]["creditSupportAgreementElections"][
        "creditSupportObligations"
    ]["minimumTransferAmount"]["partyElection"]
    elected[0]["fixedAmount"]["amount"] = {
        "value": 0,
        "unit": {"currency": {"@data": "NA"}},
    }
    stated = record.from_cdm(data)
    assert stated.values["mta.party_a"] == "0"
    assert "mta.party_a.currency" not in stated.values
    assert stated.problems == ()


def test_the_parties_amounts_swapped():
    report = run(annex(threshold_a="Infinity", threshold_b="$5,000,000"))
    assert finding(report, "threshold.party_a").result is Result.MISMATCH
    assert finding(report, "threshold.party_b").result is Result.MISMATCH


def test_a_thousand_for_a_million():
    assert finding(
        run(annex(threshold_a="USD 5 thousand")), "threshold.party_a"
    ).result is (Result.MISMATCH)


def test_rounding_the_other_way_and_the_other_amounts_figure():
    sentence = WORDING["rounding"].replace("up and down", "down and up")
    report = run(annex(rounding=sentence))
    assert finding(report, "rounding.delivery.direction").result is Result.MISMATCH
    assert finding(report, "rounding.return.direction").result is Result.MISMATCH
    apart = (
        "The Delivery Amount will be rounded up to the nearest integral multiple of $10,000. "
        "The Return Amount will be rounded down to the nearest integral multiple of $50,000."
    )
    report = run(annex(rounding=apart))
    assert finding(report, "rounding.delivery.amount").result is Result.MATCH
    assert finding(report, "rounding.return.amount").result is Result.MISMATCH


def test_the_two_dates_changed_over():
    report = run(
        annex(annex_date=" dated as of June 10, 2024", master_date="June 12, 2024")
    )
    assert finding(report, "annex_date").result is Result.MISMATCH
    assert finding(report, "master_date").result is Result.MISMATCH


def test_morning_for_afternoon_and_another_city():
    report = run(annex(notification="1:00 a.m., London time, on a Local Business Day"))
    assert finding(report, "notification_time.party_a").result is Result.MISMATCH
    assert finding(report, "notification_time.party_a.city").result is Result.MISMATCH


def test_another_party_altogether():
    report = run(annex(party_b="Granite Fund LP"))
    assert finding(report, "party_b").result is Result.MISMATCH
    assert finding(report, "party_a").result is Result.MATCH


# --------------------------------------------------------------------------
# A check of nothing, and which files were checked
# --------------------------------------------------------------------------


def test_a_check_of_no_terms_is_never_a_success():
    empty = check(annex(), Record({}), CSA_1994)
    assert empty.findings == ()
    assert not empty.all_match
    assert not Report(CSA_1994, ()).all_match


def test_a_record_with_no_term_cannot_be_checked(tmp_path: Path, capsys):
    agreement, stated = tmp_path / "annex.txt", tmp_path / "record.csv"
    agreement.write_text(annex_text(), encoding="utf-8")
    stated.write_text("term,value\n", encoding="utf-8")
    assert main([str(agreement), str(stated)]) == 2
    assert "states no term the kit checks" in capsys.readouterr().err
    stated.write_text("term,value\nthreshold.party_a,5000000\n", encoding="utf-8")
    assert main([str(agreement), str(stated), "--form", "csa-2016-vm-ny"]) == 2


def test_a_report_names_the_files_it_checked(tmp_path: Path, capsys):
    """Two record files with the same terms are still two files."""
    agreement = tmp_path / "annex.txt"
    agreement.write_text(annex_text(), encoding="utf-8")
    rows = [f'{term},"{value}"' for term, value in RECORD.items()]
    one, other = tmp_path / "one.csv", tmp_path / "other.csv"
    one.write_text("\n".join(["term,value", *rows]) + "\n", encoding="utf-8")
    other.write_text(
        "\n".join(["term,value", *reversed(rows)]) + "\n", encoding="utf-8"
    )
    reports = []
    for stated in (one, other):
        assert main([str(agreement), str(stated), "--json"]) == 0
        reports.append(json.loads(capsys.readouterr().out))
    assert reports[0]["agreement"] == reports[1]["agreement"]
    assert reports[0]["agreement"].startswith("sha256:")
    assert reports[0]["record"] != reports[1]["record"]
    assert main([str(agreement), str(one)]) == 0
    text = capsys.readouterr().out
    assert f"Agreement: {reports[0]['agreement']}" in text
    assert f"Record: {reports[0]['record']}" in text


# --------------------------------------------------------------------------
# Notes that help a person rank what they are shown
# --------------------------------------------------------------------------


def test_a_mismatch_checked_in_parts_says_which_parts_differ():
    """One wrong value twelve hours off, one more than a year off: both are a
    Mismatch, and each says where the difference is."""
    report = run(annex(), notification_time__party_a="01:00", annex_date="2025-07-12")
    time = finding(report, "notification_time.party_a")
    assert (time.result, time.note) == (Result.MISMATCH, "differs in: a.m. or p.m.")
    date = finding(report, "annex_date")
    assert (date.result, date.note) == (Result.MISMATCH, "differs in: year, month")
    # A term checked as one value has no parts to name.
    assert finding(run(annex(), mta__party_a="1"), "mta.party_a").note == ""


def test_the_three_kinds_of_silence_are_three_results():
    report = run(
        annex(mta_a="$ ............", threshold_a="5,000,000"),
        mta__party_a__zero_on_event="false",
    )
    blank = finding(report, "mta.party_a")
    assert (blank.result, blank.note) == (Result.BLANK, "")
    clause = finding(report, "mta.party_a.zero_on_event")
    assert (clause.result, clause.note) == (
        Result.NO_CLAUSE,
        "the record says there is none",
    )
    claimed = finding(
        run(annex(), mta__party_a__zero_on_event="true"), "mta.party_a.zero_on_event"
    )
    assert (claimed.result, claimed.note) == (
        Result.NO_CLAUSE,
        "the record says there is one",
    )
    currency = finding(report, "threshold.party_a.currency")
    assert (currency.result, currency.note) == (Result.NO_CURRENCY, "")


@pytest.mark.parametrize("wording", ["$ ............", "$", "__________", "......"])
def test_the_currency_of_a_blank_amount_is_blank_too(wording):
    """With or without a sign printed before it, no amount was filled in."""
    report = run(annex(mta_a=wording))
    assert finding(report, "mta.party_a").result is Result.BLANK
    printed = finding(report, "mta.party_a.currency")
    assert (printed.result, printed.note) == (
        Result.BLANK,
        "the amount it belongs to is blank",
    )


def test_a_report_names_the_terms_the_record_does_not_state(tmp_path: Path, capsys):
    report = run(annex())
    assert "threshold.party_b.currency" in report.not_in_record
    assert not set(report.not_in_record) & set(RECORD)
    agreement, stated = tmp_path / "annex.txt", tmp_path / "record.csv"
    agreement.write_text(annex_text(), encoding="utf-8")
    stated.write_text("term,value\nbase_currency,USD\n", encoding="utf-8")
    assert main([str(agreement), str(stated)]) == 0
    text = capsys.readouterr().out
    (line,) = [row for row in text.splitlines() if row.startswith("Not checked")]
    assert line.startswith("Not checked, because the record does not state them: ")
    assert "annex_date, master_date, governing_law" in line
    assert "base_currency" not in line
    assert main([str(agreement), str(stated), "--json"]) == 0
    assert "party_a" in json.loads(capsys.readouterr().out)["not_in_record"]


# --------------------------------------------------------------------------
# A condition turned round
# --------------------------------------------------------------------------
#
# Found by a reviewer after 0.2.4: with the record fixed at "zero on an event:
# true", every wording below matched, because the reading asked only whether a
# trigger was named somewhere in the clause. The kernel is shown the words
# "shall be zero" and nothing of the condition, so the reading of the
# condition is the kit's alone, and it has to be exact.

ON_DEFAULT = "if an Event of Default has occurred with respect to Party B"
TURNED_ROUND = [
    "if no Event of Default has occurred with respect to Party B",
    "if an Event of Default has not occurred with respect to Party B",
    "unless an Event of Default has occurred with respect to Party B",
    "for so long as no Event of Default has occurred with respect to Party B",
    "other than if an Event of Default has occurred with respect to Party B",
    "except where an Event of Default has occurred with respect to Party B",
    "save if an Event of Default has occurred with respect to Party B",
    "until an Event of Default occurs with respect to Party B",
    "prior to an Event of Default occurring with respect to Party B",
    "if Party B is not a Defaulting Party",
    "if neither an Event of Default nor a Termination Event has occurred",
    "if an Event of Default has occurred and it has not been waived",
    "whether or not an Event of Default has occurred with respect to Party B",
    "if Party B fails to become a Defaulting Party",
    "if an Event of Default ceases to exist with respect to Party B",
    "absent an Event of Default with respect to Party B",
    "without an Event of Default having occurred, if it is a Local Business Day",
]


@pytest.mark.parametrize("condition", TURNED_ROUND)
def test_a_condition_turned_round_is_not_read_as_the_condition(condition):
    report = run(changed(ON_DEFAULT, condition))
    found = finding(report, ZERO_B)
    assert found.result is Result.NOT_READ, found
    # The clause is shown whole, so a person can read what it does say.
    assert condition.split(",")[0] in found.quotes[0].text
    assert not report.all_match
    # And no record is told it matches: not "true", and not "false" either.
    other = finding(
        run(changed(ON_DEFAULT, condition), **{"mta__party_b__zero_on_event": "false"}),
        ZERO_B,
    )
    assert other.result is Result.NOT_READ


@pytest.mark.parametrize(
    "statement",
    [
        "provided that the Minimum Transfer Amount shall be zero unless an Event of "
        "Default exists with respect to Party B.",
        "provided that the Minimum Transfer Amount shall be zero until an Event of "
        "Default occurs with respect to Party B.",
        "provided that the Minimum Transfer Amount shall be zero if no Event of "
        "Default exists with respect to Party B.",
        "provided that the Minimum Transfer Amount shall be zero except if an Event "
        "of Default exists with respect to Party B.",
    ],
)
def test_zero_first_and_then_a_condition_turned_round_is_not_read(statement):
    found = finding(run(annex(mta_b=f"$100,000; {statement}")), ZERO_B)
    assert found.result is Result.NOT_READ, found


@pytest.mark.parametrize(
    "condition",
    [
        ON_DEFAULT,
        "if an Event of Default has occurred and is continuing with respect to Party B",
        "where there has occurred and is continuing an Event of Default or Termination "
        "Event with respect to Party B",
        "at any time Party B is a Defaulting Party",
        "for so long as an Event of Default is continuing with respect to Party B",
        "upon the occurrence of an Additional Termination Event with respect to Party B",
        # An exception that is itself the fall to zero.
        "unless an Event of Default has occurred with respect to Party B, in which case",
    ],
)
def test_the_same_condition_worded_another_way_still_matches(condition):
    found = finding(run(changed(ON_DEFAULT, condition)), ZERO_B)
    assert found.result is Result.MATCH, found


@pytest.mark.parametrize(
    "statement",
    [
        # A fall in credit standing that an annex states in the negative.
        "zero if Party B does not have a Credit Rating or an Event of Default exists "
        "with respect to Party B.",
        "provided that the Minimum Transfer Amount with respect to Party B shall be zero "
        "for so long as no Relevant Entity has the Required Ratings.",
        "zero if (i) a Collateral Event has occurred and is continuing or (ii) a "
        "Ratings Event has occurred and is continuing.",
    ],
)
def test_a_trigger_stated_in_the_negative_is_still_a_trigger(statement):
    found = finding(run(annex(mta_b=f"$100,000; {statement}")), ZERO_B)
    assert found.result is Result.MATCH, found


def test_a_condition_turned_round_is_not_read_for_a_threshold_either():
    for party, other in (("A", "a"), ("B", "b")):
        amount = "$5,000,000" if party == "A" else "$7,000,000"
        for condition, result in (
            (
                f"if an Event of Default has occurred with respect to Party {party}",
                "Match",
            ),
            (
                f"if no Event of Default has occurred with respect to Party {party}",
                "Not read",
            ),
            (
                f"unless an Event of Default has occurred with respect to Party {party}",
                "Not read",
            ),
        ):
            words = f"{amount}; provided that {condition}, the Threshold shall be zero."
            term = f"threshold.party_{other}.zero_on_event"
            report = run(
                annex(**{f"threshold_{other}": words}),
                **{
                    f"threshold__party_{other}": amount[1:].replace(",", ""),
                    term.replace(".", "__"): "true",
                },
            )
            assert finding(report, term).result.value == result, (party, condition)


def test_complete_makes_a_record_that_leaves_terms_out_not_done(tmp_path: Path, capsys):
    """One correct term is a Match, and exit 0. Asked for a complete record,
    it is not done: 20 and more terms were never checked."""
    agreement, stated = tmp_path / "annex.txt", tmp_path / "annex.csv"
    agreement.write_text(annex_text(), encoding="utf-8")
    stated.write_text('term,value\nparty_a,"Harbor Bank, N.A."\n', encoding="utf-8")
    assert main([str(agreement), str(stated)]) == 0
    assert "1 term checked: 1 Match." in capsys.readouterr().out
    assert main([str(agreement), str(stated), "--complete"]) == 1
    assert (
        "Not checked, because the record does not state them" in capsys.readouterr().out
    )
    assert main(["--batch", str(tmp_path)]) == 0
    capsys.readouterr()
    assert main(["--batch", str(tmp_path), "--complete"]) == 1
    out = capsys.readouterr().out
    assert "not in the record" in out
    assert "1 pairs: 0 all match, 1 to review, 0 could not run." in out
