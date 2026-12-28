"""The results a check can report, on an invented annex."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import RECORD, annex, finding, planted, results, run

from mathlex_isda import check as checking
from mathlex_isda import read
from mathlex_isda.check import UnexpectedVerdictError, check
from mathlex_isda.record import Record
from mathlex_isda.report import Result
from mathlex_isda.terms import CSA_1994, CSA_2016_VM

SAME_AGAIN = (
    "\n\u201cMinimum Transfer Amount\u201d means with respect to Party A: $250,000\n"
)


def test_the_matching_record_matches_on_every_term():
    report = run(annex())
    assert results(report) == dict.fromkeys(RECORD, "Match")
    assert report.all_match
    assert report.problems == ()


@pytest.mark.parametrize(
    ("term", "wrong"),
    [(term, wrong) for term, value in RECORD.items() for wrong in planted(term, value)],
)
def test_a_planted_error_is_a_mismatch_on_that_term_alone(term, wrong):
    report = check(annex(), Record({**RECORD, term: wrong}), CSA_1994)
    expected = {**dict.fromkeys(RECORD, "Match"), term: "Mismatch"}
    assert results(report) == expected


def test_a_mismatch_shows_both_sides():
    found = finding(run(annex(), mta__party_a="300000"), "mta.party_a")
    assert (found.record_value, found.quotes[0].text) == ("300000", "$250,000")
    assert found.quotes[0].location.startswith("body p ")


def test_a_term_the_agreement_does_not_state_is_not_found():
    text = annex().data.decode().replace("Minimum Transfer", "Least Transfer")
    report = run(read.from_bytes(text.encode(), read.TEXT, "annex.txt"))
    assert finding(report, "mta.party_a").result is Result.NOT_FOUND
    assert finding(report, "mta.party_b").result is Result.NOT_FOUND
    assert finding(report, "threshold.party_a").result is Result.MATCH


def twice(second: str) -> read.Agreement:
    again = SAME_AGAIN.replace("$250,000", second)
    return read.from_bytes((annex().data.decode() + again).encode(), read.TEXT, "a.txt")


def test_a_term_stated_twice_matches_when_every_place_agrees_with_the_record():
    found = finding(run(twice("USD 250,000.00")), "mta.party_a")
    assert found.result is Result.MATCH
    assert [quote.text for quote in found.quotes] == ["$250,000", "USD 250,000.00"]


def test_a_term_stated_twice_is_ambiguous_when_the_places_differ():
    found = finding(run(twice("$300,000")), "mta.party_a")
    assert found.result is Result.AMBIGUOUS
    assert len(found.quotes) == 2
    other = finding(run(twice("$300,000"), mta__party_a="300000"), "mta.party_a")
    assert other.result is Result.AMBIGUOUS


def test_a_term_stated_twice_is_never_a_match_for_a_wrong_record():
    for second in ("$250,000", "USD 250,000.00"):
        found = finding(run(twice(second), mta__party_a="250001"), "mta.party_a")
        assert found.result is Result.AMBIGUOUS


def test_a_term_stated_twice_is_ambiguous_when_one_place_cannot_be_read():
    assert finding(run(twice("SEK 250,000")), "mta.party_a").result is Result.AMBIGUOUS


def test_each_further_place_is_kept_as_a_bundle_of_its_own(tmp_path: Path):
    check(twice("$250,000"), Record(RECORD), CSA_1994, keep=tmp_path)
    assert (tmp_path / "verdict.json").exists()
    assert (tmp_path / "place-2" / "verdict.json").exists()


@pytest.mark.parametrize(
    ("slot", "wording", "term", "quoted"),
    [
        ("mta_a", "$250,000.50", "mta.party_a", "$250,000.50"),
        ("mta_a", "$2,50,000", "mta.party_a", "$2,50,000"),
        ("mta_a", "SEK 250,000", "mta.party_a", "SEK 250,000"),
        ("mta_a", "\u20ac250,000", "mta.party_a", "\u20ac250,000"),
        (
            "threshold_a",
            "USD 5 million million",
            "threshold.party_a",
            "USD 5 million million",
        ),
        (
            "threshold_a",
            "USD 5.1234567 million",
            "threshold.party_a",
            "USD 5.1234567 million",
        ),
        (
            "threshold_a",
            "the amount in the table below",
            "threshold.party_a",
            "the amount in the table below",
        ),
        ("mta_a", "Infinity", "mta.party_a", "Infinity"),
        (
            "notification",
            "10 a.m., New York time",
            "notification_time.party_a",
            "10 a.m.",
        ),
        ("notification", "10:00, New York time", "notification_time.party_a", "10:00"),
        (
            "notification",
            "each day either party chooses",
            "notification_time.party_a",
            "each day either party chooses",
        ),
        (
            "notification",
            "1:00 p.m., Springfield time",
            "notification_time.party_a.city",
            "Springfield",
        ),
        ("base_currency", "Swedish Krona", "base_currency", "Swedish Krona"),
        ("law", "Texas Law", "governing_law", "Texas Law"),
    ],
)
def test_wording_no_conversion_reads_is_not_read_and_is_quoted(
    slot, wording, term, quoted
):
    found = finding(run(annex(**{slot: wording})), term)
    assert found.result is Result.NOT_READ
    assert found.quotes[0].text == quoted


def test_words_with_a_space_the_kernel_does_not_fold_are_not_read():
    found = finding(
        run(annex(notification="1:00 p.m., New\u2009York time")),
        "notification_time.party_a.city",
    )
    assert found.result is Result.NOT_READ


@pytest.mark.parametrize(
    ("slot", "wording", "term"),
    [
        ("mta_a", "$ ........................", "mta.party_a"),
        ("mta_a", "$", "mta.party_a"),
        ("threshold_a", "__________", "threshold.party_a"),
        ("master_date", "__________", "master_date"),
    ],
)
def test_a_blank_is_not_stated(slot, wording, term):
    assert finding(run(annex(**{slot: wording})), term).result is Result.NOT_STATED


def test_no_proviso_after_an_amount_is_not_stated_whatever_the_record_says():
    for value in ("true", "false"):
        found = finding(
            run(annex(), mta__party_a__zero_on_event=value), "mta.party_a.zero_on_event"
        )
        assert found.result is Result.NOT_STATED
        assert found.quotes[0].text == ""


def test_a_proviso_belongs_to_the_party_it_follows():
    report = run(annex(), mta__party_b__zero_on_event="false")
    assert finding(report, "mta.party_b.zero_on_event").result is Result.MISMATCH


def test_a_name_that_only_adds_an_ending_is_a_mismatch_with_a_note():
    found = finding(run(annex(), party_b="Quarry Fund"), "party_b")
    assert found.result is Result.MISMATCH
    assert found.note == 'differs: check the name (only the agreement has "LP")'
    other = finding(run(annex(), party_b="Granite Fund LP"), "party_b")
    assert (other.result, other.note) == (Result.MISMATCH, "")


def test_a_term_of_another_form_is_a_problem_and_is_not_checked():
    report = check(annex(), Record(RECORD), CSA_2016_VM)
    assert "threshold.party_a" not in results(report)
    assert (
        "threshold.party_a: not a term of this form; it was not checked"
        in report.problems
    )
    assert not report.all_match


def test_the_same_input_gives_the_same_verdict_bytes(tmp_path: Path):
    for name in ("one", "two"):
        check(annex(), Record(RECORD), CSA_1994, keep=tmp_path / name)
    one, two = ((tmp_path / n / "verdict.json").read_bytes() for n in ("one", "two"))
    assert one == two
    assert (tmp_path / "one" / "bundle.json").exists()


def test_the_verdict_is_a_rehearsal(tmp_path: Path):
    check(annex(), Record(RECORD), CSA_1994, keep=tmp_path)
    verdict = json.loads((tmp_path / "verdict.json").read_bytes())
    assert verdict["rehearsal"] is True
    assert verdict["authority"]["kind"] == "rehearsal"
    assert verdict["documents"][0]["status"] == "final_eligible"


def test_a_kernel_fault_that_is_not_a_mismatch_is_never_a_result():
    certificate = {
        "claim": "mta.party_a",
        "capped_by": [],
        "failures": [{"code": "core.claim.quote", "message": "the quote differs"}],
    }
    document = {"failures": [], "certificates": [certificate]}
    with pytest.raises(UnexpectedVerdictError, match=r"core\.claim\.quote"):
        checking._decided({"failures": [], "documents": [document]})


def test_a_name_that_differs_only_in_capitals_is_a_match_and_says_so():
    report = run(annex(party_a="HARBOR BANK, N.A."))
    found = finding(report, "party_a")
    assert (found.result, found.note) == (Result.MATCH, "capitals differ")
    assert finding(report, "party_b").note == ""
    wrong = finding(run(annex(party_a="HARBOR BANC, N.A.")), "party_a")
    assert (wrong.result, wrong.note) == (Result.MISMATCH, "")
    ending = finding(run(annex(party_a="HARBOR BANK")), "party_a")
    assert (ending.result, ending.note) == (
        Result.MISMATCH,
        'differs: check the name (only the record has "N.A.")',
    )


@pytest.mark.parametrize(
    ("record", "agreement", "said"),
    [
        ("Pier Bank", "Pier Bank, Ltd.", 'only the agreement has "Ltd."'),
        ("Pier Bank Ltd", "Pier Bank Ltd.", "only punctuation or capitals differ"),
        ("Pier Bank", "Pier Banking", "the endings differ"),
    ],
)
def test_how_a_name_differs_is_said_in_its_own_words(record, agreement, said):
    assert checking._name_difference(record, agreement) == said


def test_capitals_still_matter_for_every_other_term():
    report = run(annex(), governing_law="usny", rounding__delivery__direction="up")
    assert finding(report, "governing_law").result is Result.MISMATCH
    assert finding(report, "rounding.delivery.direction").result is Result.MISMATCH
