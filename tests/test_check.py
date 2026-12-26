"""One term end to end: every result the kit can report for it."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import annex

from mathlex_isda import check as checking
from mathlex_isda.check import UnexpectedVerdictError, check
from mathlex_isda.report import Result

FORM = "csa-1994-ny"
TERM = "mta.party_a"
SAME = "\n\u201cMinimum Transfer Amount\u201d means with respect to Party A: $100,000\n"


def result(agreement, value: str = "100000") -> Result:
    (finding,) = check(agreement, {TERM: value}, FORM).findings
    return finding.result


def test_a_record_that_agrees_is_a_match():
    (finding,) = check(annex(), {TERM: "100000"}, FORM).findings
    assert finding.result is Result.MATCH
    assert finding.quotes[0].text == "100,000"
    assert not finding.from_pdf_text


def test_a_record_that_differs_is_a_mismatch():
    assert result(annex(), "250000") is Result.MISMATCH


@pytest.mark.parametrize(
    "wording", ["$100,000", "$100,000.00", "USD 100,000", "100000", "U.S.$100,000"]
)
def test_the_same_amount_written_another_way_still_matches(wording):
    assert result(annex(wording)) is Result.MATCH


@pytest.mark.parametrize(
    "wording", ["$10,000", "$1,000,000", "$100,001", "USD 100,000,000"]
)
def test_another_amount_is_a_mismatch(wording):
    assert result(annex(wording)) is Result.MISMATCH


def test_a_term_the_agreement_does_not_state_is_not_found():
    assert result(annex("Infinity")) is Result.NOT_FOUND


def test_an_amount_with_a_scale_word_is_not_guessed_at():
    assert result(annex("USD 3 million"), "3000000") is Result.NOT_FOUND
    assert result(annex("USD 3 million"), "3") is Result.NOT_FOUND


def test_a_term_stated_twice_is_ambiguous_even_when_both_agree():
    (finding,) = check(annex(extra=SAME), {TERM: "100000"}, FORM).findings
    assert finding.result is Result.AMBIGUOUS
    assert len(finding.quotes) == 2


@pytest.mark.parametrize("wording", ["$100,000.50", "$1,00,000"])
def test_wording_the_conversion_does_not_read_is_not_read(wording):
    (finding,) = check(annex(wording), {TERM: "100000"}, FORM).findings
    assert finding.result is Result.NOT_READ
    assert finding.quotes[0].text == wording.removeprefix("$")


def test_the_same_input_gives_the_same_verdict_bytes(tmp_path: Path):
    for name in ("one", "two"):
        check(annex(), {TERM: "100000"}, FORM, keep=tmp_path / name)
    one, two = ((tmp_path / n / "verdict.json").read_bytes() for n in ("one", "two"))
    assert one == two
    assert (tmp_path / "one" / "bundle.json").exists()


def test_the_verdict_is_a_rehearsal(tmp_path: Path):
    check(annex(), {TERM: "100000"}, FORM, keep=tmp_path)
    verdict = json.loads((tmp_path / "verdict.json").read_bytes())
    assert verdict["rehearsal"] is True
    assert verdict["authority"]["kind"] == "rehearsal"


def test_a_kernel_fault_that_is_not_a_mismatch_is_never_a_result():
    certificate = {
        "claim": TERM,
        "capped_by": [],
        "failures": [{"code": "core.claim.quote", "message": "the quote differs"}],
    }
    document = {"failures": [], "certificates": [certificate]}
    with pytest.raises(UnexpectedVerdictError, match=r"core\.claim\.quote"):
        checking._decided({"failures": [], "documents": [document]})
