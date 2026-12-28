"""Shared pieces for the tests: an invented annex in the kit's own words, the
record that matches it, and the public samples."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from mathlex_isda import read
from mathlex_isda.check import check
from mathlex_isda.record import Record
from mathlex_isda.report import Finding, Report
from mathlex_isda.terms import CSA_1994

# Where scripts/fetch_samples.py puts the samples, unless the gate says otherwise.
FETCHED = Path(__file__).resolve().parents[1] / ".samples" / "common-domain-model"
SAMPLES = (
    Path(os.environ.get("MATHLEX_ISDA_SAMPLES") or FETCHED)
    / "examples/samples/legal-agreements/isda-credit-support-annex-docs"
)
REQUIRE_SAMPLES = os.environ.get("MATHLEX_ISDA_REQUIRE_SAMPLES") == "1"

ANNEX = """CREDIT SUPPORT ANNEX{annex_date} to the Schedule to the

Master Agreement dated as of {master_date}

between {party_a} (\u201cParty A\u201d) and {party_b} (\u201cParty B\u201d)

(Agreements Subject to {law} Only)

Paragraph 13. Elections and Variables

(a) \u201cBase Currency\u201d means {base_currency}

(b) Credit Support Obligations.

(A) \u201cThreshold\u201d means with respect to Party A: {threshold_a}

\u201cThreshold\u201d means with respect to Party B: {threshold_b}

(B) \u201cMinimum Transfer Amount\u201d means with respect to Party A: {mta_a}

\u201cMinimum Transfer Amount\u201d means with respect to Party B: {mta_b}

(C) Rounding. {rounding}

(c) Timing.

(i) \u201cNotification Time\u201d means {notification}

(d) Disputes.

(i) \u201cResolution Time\u201d means {resolution}
"""
ROUNDING = (
    "The Delivery Amount and the Return Amount will be rounded up and down "
    "respectively to the nearest integral multiple of {amount}."
)
WORDING = {
    "annex_date": " dated as of June 12, 2024",
    "master_date": "June 10, 2024",
    "party_a": "Harbor Bank, N.A.",
    "party_b": "Quarry Fund LP",
    "law": "New York Law",
    "base_currency": "United States Dollars",
    "threshold_a": "$5,000,000",
    "threshold_b": "Infinity",
    "mta_a": "$250,000",
    "mta_b": "$100,000, provided that if an Event of Default has occurred "
    "with respect to Party B, the Minimum Transfer Amount shall be zero.",
    "rounding": ROUNDING.format(amount="$10,000"),
    "notification": "1:00 p.m., New York time, on a Local Business Day",
    "resolution": "10:00 a.m., London time, on the next Local Business Day",
}
# The record that matches the annex above, term by term.
RECORD = {
    "party_a": "Harbor Bank, N.A.",
    "party_b": "Quarry Fund LP",
    "annex_date": "2024-06-12",
    "master_date": "2024-06-10",
    "governing_law": "USNY",
    "base_currency": "USD",
    "threshold.party_a": "5000000",
    "threshold.party_b": "infinity",
    "threshold.party_a.currency": "USD",
    "mta.party_a": "250000",
    "mta.party_a.currency": "USD",
    "mta.party_b": "100000",
    "mta.party_b.currency": "USD",
    "mta.party_b.zero_on_event": "true",
    "rounding.delivery.amount": "10000",
    "rounding.delivery.direction": "Up",
    "rounding.delivery.currency": "USD",
    "rounding.return.amount": "10000",
    "rounding.return.direction": "Down",
    "rounding.return.currency": "USD",
    "notification_time.party_a": "13:00",
    "notification_time.party_a.city": "USNY",
    "notification_time.party_b": "13:00",
    "notification_time.party_b.city": "USNY",
    "resolution_time": "10:00",
    "resolution_time.city": "GBLO",
}


def annex_text(**wording: str) -> str:
    return ANNEX.format(**{**WORDING, **wording})


def annex(**wording: str) -> read.Agreement:
    """The invented annex as a plain-text agreement, with any slot reworded."""
    return read.from_bytes(annex_text(**wording).encode(), read.TEXT, "annex.txt")


def run(agreement: read.Agreement, **values: str) -> Report:
    """Check the matching record, with any value changed, against an agreement."""
    changed = {name.replace("__", "."): value for name, value in values.items()}
    return check(agreement, Record({**RECORD, **changed}), CSA_1994)


def finding(report: Report, term: str) -> Finding:
    return next(f for f in report.findings if f.term == term)


def results(report: Report) -> dict[str, str]:
    return {f.term: f.result.value for f in report.findings}


@pytest.fixture
def samples() -> Path:
    """The fetched public samples. Skipped when absent, unless required."""
    if not SAMPLES.is_dir():
        if REQUIRE_SAMPLES:
            pytest.fail("the samples are required: run scripts/fetch_samples.py")
        pytest.skip("samples not fetched: run scripts/fetch_samples.py")
    return SAMPLES


def planted(term_id: str, value: str) -> list[str]:
    """Other values for a term, each differing from the true one in one way.
    A check must report every one of them as a Mismatch."""
    kind = term_id.rsplit(".", maxsplit=1)[-1]
    if term_id in ("party_a", "party_b"):
        return [value + " Holdings", value.strip()[:-1]]
    if term_id.endswith("_date"):
        year, month, day = (int(part) for part in value.split("-"))
        return [
            f"{year + 1}-{month:02}-{day:02}",
            f"{year}-{month % 12 + 1:02}-{day:02}",
            f"{year}-{month:02}-{day % 28 + 1:02}",
        ]
    if term_id == "governing_law":
        return ["GBEN" if value == "USNY" else "USNY", "GBLO"]
    if kind == "city":
        return ["GBLO" if value == "USNY" else "USNY", "GBEN"]
    if term_id == "base_currency" or kind == "currency":
        return ["EUR" if value == "USD" else "USD"]
    if kind == "direction":
        return ["Down" if value == "Up" else "Up"]
    if kind == "zero_on_event":
        return ["false" if value == "true" else "true"]
    if "_time" in term_id:
        hour, minute = (int(part) for part in value.split(":"))
        return [
            f"{(hour + 12) % 24:02}:{minute:02}",
            f"{(hour + 1) % 24:02}:{minute:02}",
            f"{hour:02}:{(minute + 30) % 60:02}",
        ]
    if value.isdigit():
        return [str(int(value) + 1), str(int(value) * 10 + 5), "infinity"][
            : 3 if term_id.startswith("threshold") else 2
        ]
    return ["0", "5000000"]
