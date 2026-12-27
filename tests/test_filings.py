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
NO_AMOUNTS = {
    "threshold.party_a": "Not found",
    "threshold.party_b": "Not found",
    "mta.party_a": "Not found",
    "mta.party_b": "Not found",
}
EXPECTED: dict[str, dict[str, str]] = {
    "wells-hawaii-2025": {},
    "wells-montana-2023": {},
    # Two notification times, by kind of valuation: the places differ. Base
    # currency is in Paragraph 13(m).
    "falconx-pineapple-2025": {
        "base_currency": "Not found",
        "notification_time.party_a": "Ambiguous",
        "notification_time.party_b": "Ambiguous",
    },
    "hsbc-accredited-2006": {},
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
    # Party A's threshold is "not applicable", recorded as other.
    "paragraph13-2010": {"threshold.party_a": "Not read"},
    "vm-annex-2017-a": {},
    "vm-annex-2017-b": {},
    # An annex inside a pooling agreement. A real difference: Party B is named
    # as trustee. The amounts are also stated a second time, as zero.
    "2005-1340071": {
        "party_b": "Mismatch",
        "threshold.party_a.zero_on_event": "Not stated",
        "mta.party_a": "Ambiguous",
        "mta.party_b": "Ambiguous",
        "mta.party_b.zero_on_event": "Ambiguous",
    },
    "2004-1236071": {
        "threshold.party_a": "Not found",
        "threshold.party_b": "Not found",
    },
    "2005-1339264": {
        "party_b": "Not found",
        "threshold.party_a": "Not found",
        "mta.party_a": "Not read",
        "mta.party_b": "Not read",
        "mta.party_a.zero_on_event": "Not stated",
        "rounding.delivery.amount": "Not found",
        "rounding.delivery.direction": "Not found",
        "rounding.return.amount": "Not found",
        "rounding.return.direction": "Not found",
        "notification_time.party_a": "Not read",
        "notification_time.party_b": "Not read",
        "resolution_time": "Not read",
    },
    # The parties are "JPMorgan" and "Counterparty", with no Party A or B.
    "2004-1282663": {"mta.party_a": "Not found", "mta.party_b": "Not found"},
    "2007-1400900": {**NAMES_NOT_FOUND, "threshold.party_a.zero_on_event": "Ambiguous"},
    # Party B is named as trustee in both headings, so no place matches.
    "2006-1382799": {"party_b": "Ambiguous"},
    "2008-1401467": {
        "annex_date": "Not found",
        "rounding.delivery.amount": "Not stated",
        "rounding.return.amount": "Not stated",
    },
    # Party B's name runs over three lines, above a ruled line.
    "2006-1381109": NAMES_NOT_FOUND,
    "2007-1226006": {
        **NAMES_NOT_FOUND,
        "threshold.party_a.zero_on_event": "Not stated",
        "threshold.party_b": "Not found",
        "notification_time.party_a": "Not read",
        "notification_time.party_b": "Not read",
        "resolution_time": "Not read",
    },
    "2011-1524769": {
        **NAMES_NOT_FOUND,
        "threshold.party_a": "Not read",
        "threshold.party_a.zero_on_event": "Not stated",
    },
    "2010-1059142": {
        "threshold.party_a": "Not found",
        "threshold.party_a.zero_on_event": "Not found",
        "mta.party_a": "Not found",
        "mta.party_a.zero_on_event": "Not found",
        "rounding.delivery.amount": "Not found",
        "rounding.delivery.direction": "Not found",
        "rounding.return.amount": "Not found",
        "rounding.return.direction": "Not found",
    },
    "2013-1202610": {
        "threshold.party_a.zero_on_event": "Not found",
        "mta.party_a.zero_on_event": "Not found",
        "mta.party_b.zero_on_event": "Not found",
    },
    "2022-1767074": NO_AMOUNTS,
    "2017-1227265": {},
    "2026-1819994": {
        "rounding.delivery.direction": "Not found",
        "rounding.return.direction": "Not found",
    },
    # A blank form: the amounts are fill-in lines.
    "2025-1654238": dict.fromkeys(NO_AMOUNTS, "Not stated"),
    "2017-1209709": {},
}
# Exhibits recorded as neither form. The kit must refuse them, with one known
# exception: an exhibit that prints the same 1994 annex twice was recorded as
# "other" by the recording rule for more than one annex, and the kit reads it.
OTHER = {"2014-1549785": None, "2025-72903": None, "2007-1376118": "csa-1994-ny"}
CHECKED = [name for name in ANNEXES if name not in OTHER]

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
    assert set(EXPECTED) | set(OTHER) == set(ANNEXES)
    assert not set(EXPECTED) & set(OTHER)
    assert all(not stated(name).problems for name in CHECKED)
    assert all(ANNEXES[name]["form"] == "other" for name in OTHER)


@pytest.mark.parametrize("name", ANNEXES)
def test_the_file_is_the_one_the_fixture_was_read_from(name):
    digest = hashlib.sha256((FILINGS / f"{name}.htm").read_bytes()).hexdigest()
    assert f"sha256:{digest}" == ANNEXES[name]["sha256"]


@pytest.mark.parametrize("name", CHECKED)
def test_the_form_is_detected(name):
    """Including an annex that sits inside another document."""
    assert loaded(name)[1] == ANNEXES[name]["form"]


@pytest.mark.parametrize("name", OTHER)
def test_an_exhibit_of_another_form_is_refused(name):
    agreement = read.read(FILINGS / f"{name}.htm")
    if OTHER[name] is None:
        with pytest.raises(forms.UnknownFormError):
            forms.detect(agreement)
    else:
        assert forms.detect(agreement) == OTHER[name]


@pytest.mark.parametrize("name", CHECKED)
def test_each_filing_against_its_expected_values(name):
    report = baseline(name)
    assert results(report) == expected(name)
    assert report.problems == ()


def test_no_value_is_read_wrongly():
    """Each Mismatch is a real difference: a party named with its capacity.
    Every other miss is a miss."""
    wrong = [
        (name, finding.term)
        for name in CHECKED
        for finding in baseline(name).findings
        if finding.result.value == "Mismatch"
    ]
    assert wrong == [
        ("cfsecured-corgi-2025", "party_b"),
        ("swissre-2007", "party_b"),
        ("2005-1340071", "party_b"),
    ]
    assert all(
        baseline(name).findings[1].note == "differs: check the name"
        for name, _ in wrong
    )


@pytest.mark.parametrize("name", CHECKED)
def test_a_planted_error_is_caught_on_every_term_that_matched(name):
    """Every matched term is given a wrong value at once: some filings are
    large, and one check of each is enough to show each error is caught. The
    samples and the invented annex plant one error at a time."""
    agreement, form = loaded(name)
    values = stated(name).values
    places = {f.term: f.quotes for f in baseline(name).findings}
    matched = [f.term for f in baseline(name).findings if f.result.value == "Match"]
    assert matched
    wrong = {term: planted(term, values[term])[0] for term in matched}
    report = check(agreement, Record({**values, **wrong}), form)
    # A term stated in several places is ambiguous once they cannot all
    # agree with the record; stated once, it is a mismatch.
    caught = {
        term: "Ambiguous" if len(places[term]) > 1 else "Mismatch" for term in matched
    }
    assert results(report) == {**expected(name), **caught}
