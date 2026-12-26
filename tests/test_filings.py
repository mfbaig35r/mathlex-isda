"""The development filings against fixtures/edgar-dev.json.

The filings are fetched by scripts/fetch_edgar.py and are never committed, so
these tests are skipped where they are absent. Everything not listed in
EXPECTED is a Match. Each listed result is a known miss of the kit, or a real
difference, with its reason.

Read the fixture's status before relying on these: the expected values count
as test evidence only once a person has confirmed them.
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
    # Amounts are stated for "Secured Party" and "Pledgor"; a paragraph of
    # prose says which party is which, and the kit does not follow it.
    "wells-hawaii-2025": dict.fromkeys(
        (
            "threshold.party_a",
            "threshold.party_b",
            "mta.party_a",
            "mta.party_b",
            "mta.party_a.zero_on_event",
            "mta.party_b.zero_on_event",
        ),
        "Not found",
    ),
    # Names and date sit in a fill-in layout. The proviso covers "a party" and
    # follows Party B's amount, so the kit ties it to Party B only.
    "wells-montana-2023": {
        **NAMES_NOT_FOUND,
        "master_date": "Not found",
        "mta.party_a.zero_on_event": "Not stated",
    },
    # Two notification times, by kind of valuation. Base currency is in
    # Paragraph 13(m). The proviso is tied to Party B as above.
    "falconx-pineapple-2025": {
        "base_currency": "Not found",
        "mta.party_a.zero_on_event": "Not stated",
        "notification_time.party_a": "Ambiguous",
        "notification_time.party_a.city": "Ambiguous",
        "notification_time.party_b": "Ambiguous",
        "notification_time.party_b.city": "Ambiguous",
    },
    # Party A's name runs over two lines. The annex's own date is in the
    # heading of the elections, not the first heading.
    "hsbc-accredited-2006": {**NAMES_NOT_FOUND, "annex_date": "Not found"},
    # The names are followed by "Party A" and "Party B" without brackets.
    "edf-summer-2018": NAMES_NOT_FOUND,
    "jpm-winton-2017": {},
    # The annex sits inside an amendment agreement, and the parties are
    # "Bank" and "Counterparty".
    "merrill-gold-2017": {
        **NAMES_NOT_FOUND,
        "annex_date": "Not found",
        "master_date": "Not found",
        "mta.party_a": "Not found",
        "mta.party_b": "Not found",
    },
    # A real difference: the filing names Party B with its capacity, "on
    # behalf of each of its series ... severally but not jointly".
    "cfsecured-corgi-2025": {"party_b": "Mismatch"},
}
FORM_NOT_DETECTED = {"merrill-gold-2017"}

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
    try:
        return agreement, forms.detect(agreement)
    except forms.UnknownFormError:
        return agreement, ANNEXES[name]["form"]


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
    agreement = read.read(FILINGS / f"{name}.htm")
    if name in FORM_NOT_DETECTED:
        with pytest.raises(forms.UnknownFormError):
            forms.detect(agreement)
    else:
        assert forms.detect(agreement) == ANNEXES[name]["form"]


@pytest.mark.parametrize("name", ANNEXES)
def test_each_filing_against_its_expected_values(name):
    report = baseline(name)
    assert results(report) == expected(name)
    assert report.problems == ()


def test_no_value_is_read_wrongly():
    """The one Mismatch is a real difference. Every other miss is a miss."""
    wrong = [
        (name, finding.term)
        for name in ANNEXES
        for finding in baseline(name).findings
        if finding.result.value == "Mismatch"
    ]
    assert wrong == [("cfsecured-corgi-2025", "party_b")]


@pytest.mark.parametrize("name", ANNEXES)
def test_a_planted_error_is_caught_on_every_term_that_matched(name):
    agreement, form = loaded(name)
    values = stated(name).values
    matched = [f.term for f in baseline(name).findings if f.result.value == "Match"]
    assert matched
    for term in matched:
        wrong = planted(term, values[term])[0]
        report = check(agreement, Record({**values, term: wrong}), form)
        assert results(report) == {**expected(name), term: "Mismatch"}, (term, wrong)
