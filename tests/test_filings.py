"""The development filings against fixtures/edgar-dev.json.

The filings are fetched by scripts/fetch_edgar.py and are never committed, so
these tests are skipped where they are absent. Everything not listed in
EXPECTED is a Match. Each listed result is a known miss of the kit, or a real
difference, with its reason.

The fixture's status line says who checked the expected values, and when.
"""

from __future__ import annotations

import hashlib
import json
import os
from functools import cache
from pathlib import Path

import pytest
from conftest import planted, results

from mathlex_isda import forms, read
from mathlex_isda.check import check
from mathlex_isda.record import Record, from_csv
from mathlex_isda.report import Report

ROOT = Path(__file__).resolve().parents[1]
FILINGS = Path(os.environ.get("MATHLEX_ISDA_FILINGS") or ROOT / ".samples" / "edgar")
FIXTURE = json.loads((ROOT / "fixtures" / "edgar-dev.json").read_text(encoding="utf-8"))
ANNEXES = {annex["id"]: annex for annex in FIXTURE["annexes"]}

NAMES_NOT_FOUND = {"party_a": "Not found", "party_b": "Not found"}
EXPECTED: dict[str, dict[str, str]] = {
    "wells-hawaii-2025": {},
    # Names and date sit in a fill-in layout.
    "wells-montana-2023": {**NAMES_NOT_FOUND, "master_date": "Not found"},
    # Two notification times, by kind of valuation: the places differ. Base
    # currency is in Paragraph 13(m).
    "falconx-pineapple-2025": {
        "base_currency": "Not found",
        "notification_time.party_a": "Ambiguous",
        "notification_time.party_b": "Ambiguous",
    },
    # Party A's name runs over two lines. The annex's own date is in the
    # heading of the elections, not the first heading.
    "hsbc-accredited-2006": {"party_a": "Not found", "annex_date": "Not found"},
    "edf-summer-2018": {},
    "jpm-winton-2017": {},
    # The parties are "Bank" and "Counterparty", and nothing in the annex's
    # heading says which is Party A.
    "merrill-gold-2017": {
        **NAMES_NOT_FOUND,
        "mta.party_a": "Not found",
        "mta.party_b": "Not found",
    },
    # A real difference: the filing names Party B with its capacity, "on
    # behalf of each of its series ... severally but not jointly".
    "cfsecured-corgi-2025": {"party_b": "Mismatch"},
    # The threshold depends on a ratings table; the words are quoted.
    "wachovia-2004": {"threshold.party_a": "Not read"},
    # A real difference: Party B is named with its capacity as trustee.
    "swissre-2007": {"party_b": "Mismatch"},
    # The exhibit begins at Paragraph 13. Party A's threshold is "not
    # applicable", recorded as other.
    "paragraph13-2010": {"threshold.party_a": "Not read"},
    "vm-annex-2017-a": {},
    "vm-annex-2017-b": {},
}

pytestmark = pytest.mark.skipif(
    not all((FILINGS / f"{name}.htm").exists() for name in ANNEXES),
    reason="filings not fetched: run scripts/fetch_edgar.py",
)


def stated(name: str) -> Record:
    rows = (f'{term},"{value}"' for term, value in ANNEXES[name]["values"].items())
    return from_csv("\n".join(["term,value", *rows]) + "\n")


@cache
def loaded(name: str) -> tuple[read.Agreement, str]:
    agreement = read.read(FILINGS / f"{name}.htm")
    return agreement, forms.detect(agreement)


@cache
def baseline(name: str) -> Report:
    return check(loaded(name)[0], stated(name), loaded(name)[1])


def expected(name: str) -> dict[str, str]:
    return {**dict.fromkeys(ANNEXES[name]["values"], "Match"), **EXPECTED[name]}


def test_the_fixture_covers_every_filing_once():
    assert set(EXPECTED) == set(ANNEXES)
    assert all(not stated(name).problems for name in ANNEXES)


@pytest.mark.parametrize("name", ANNEXES)
def test_the_file_is_the_one_the_fixture_was_read_from(name):
    digest = hashlib.sha256((FILINGS / f"{name}.htm").read_bytes()).hexdigest()
    assert f"sha256:{digest}" == ANNEXES[name]["sha256"]


@pytest.mark.parametrize("name", ANNEXES)
def test_the_form_is_detected(name):
    """Including the annex that sits inside an amendment agreement."""
    assert loaded(name)[1] == ANNEXES[name]["form"]


@pytest.mark.parametrize("name", ANNEXES)
def test_each_filing_against_its_expected_values(name):
    report = baseline(name)
    assert results(report) == expected(name)
    assert report.problems == ()


def test_no_value_is_read_wrongly():
    """Each Mismatch is a real difference: a party named with its capacity.
    Every other miss is a miss."""
    wrong = [
        (name, finding.term)
        for name in ANNEXES
        for finding in baseline(name).findings
        if finding.result.value == "Mismatch"
    ]
    assert wrong == [("cfsecured-corgi-2025", "party_b"), ("swissre-2007", "party_b")]


@pytest.mark.parametrize("name", ANNEXES)
def test_a_planted_error_is_caught_on_every_term_that_matched(name):
    agreement, form = loaded(name)
    values = stated(name).values
    places = {f.term: f.quotes for f in baseline(name).findings}
    matched = [f.term for f in baseline(name).findings if f.result.value == "Match"]
    assert matched
    for term in matched:
        wrong = planted(term, values[term])[0]
        report = check(agreement, Record({**values, term: wrong}), form)
        # A term stated in several places is ambiguous once they cannot all
        # agree with the record; stated once, it is a mismatch.
        caught = "Ambiguous" if len(places[term]) > 1 else "Mismatch"
        assert results(report) == {**expected(name), term: caught}, (term, wrong)
