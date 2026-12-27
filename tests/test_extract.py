"""Drafting a record from an agreement: useful, and never evidence."""

from __future__ import annotations

from pathlib import Path

from conftest import RECORD, annex, annex_text

from mathlex_isda.check import check
from mathlex_isda.cli import extract_main, main
from mathlex_isda.extract import extract
from mathlex_isda.record import from_csv
from mathlex_isda.terms import CSA_1994


def test_a_draft_reads_every_term_the_agreement_states():
    draft = extract(annex(), CSA_1994)
    assert draft.values == RECORD
    assert draft.left_out == {
        "threshold.party_a.zero_on_event": "not stated",
        "mta.party_a.zero_on_event": "not stated",
        "threshold.party_b.zero_on_event": "not stated",
        # "Infinity" has no currency written before it.
        "threshold.party_b.currency": "not stated",
    }
    assert draft.source.startswith("sha256:")


def test_a_draft_reads_other_wordings_into_the_same_values():
    reworded = annex(
        master_date="10th day of June, 2024",
        threshold_a="USD 5 million",
        mta_a="USD 250,000.00",
        notification="13:00, New York City time",
        resolution="10.00am, London time",
        base_currency="U.S. Dollars",
    )
    assert extract(reworded, CSA_1994).values == RECORD


def test_a_draft_leaves_out_what_it_cannot_read_and_says_why():
    draft = extract(
        annex(mta_a="EUR 250,000", threshold_a="........", notification="at dawn"),
        CSA_1994,
    )
    assert draft.left_out["mta.party_a"] == "wording not read"
    assert draft.left_out["threshold.party_a"] == "not stated"
    assert draft.left_out["notification_time.party_a"] == "wording not read"
    assert not {"mta.party_a", "threshold.party_a"} & set(draft.values)


def test_a_check_against_a_draft_is_never_all_match():
    """Rule 5: a record drawn from an agreement proves nothing about it."""
    draft = extract(annex(), CSA_1994)
    stated = from_csv(draft.csv())
    report = check(annex(), stated, CSA_1994)
    assert {f.result.value for f in report.findings} == {"Match"}
    assert not report.all_match
    assert "unreviewed draft" in report.problems[0]
    assert draft.source in report.problems[0]


def test_the_commands_draft_then_refuse_to_call_it_clean(tmp_path: Path, capsys):
    agreement = tmp_path / "annex.txt"
    agreement.write_text(annex_text(), encoding="utf-8")
    assert extract_main([str(agreement)]) == 0
    captured = capsys.readouterr()
    assert captured.out.startswith("term,value\n_status,")
    assert "26 terms drafted, 4 left out" in captured.err
    drafted = tmp_path / "draft.csv"
    drafted.write_text(captured.out, encoding="utf-8")
    assert main([str(agreement), str(drafted)]) == 1
    assert (
        "About the record:\n  - the record is an unreviewed draft"
        in capsys.readouterr().out
    )
