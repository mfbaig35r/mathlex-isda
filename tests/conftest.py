"""Shared pieces for the tests: an invented annex in the kit's own words."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from mathlex_isda import read

# Where scripts/fetch_samples.py puts the samples, unless the gate says otherwise.
FETCHED = Path(__file__).resolve().parents[1] / ".samples" / "common-domain-model"
SAMPLES = (
    Path(os.environ.get("MATHLEX_ISDA_SAMPLES") or FETCHED)
    / "examples/samples/legal-agreements/isda-credit-support-annex-docs"
)
REQUIRE_SAMPLES = os.environ.get("MATHLEX_ISDA_REQUIRE_SAMPLES") == "1"

ANNEX = """Paragraph 13. Elections and Variables

(b) Credit Support Obligations.

(C) \u201cMinimum Transfer Amount\u201d means with respect to Party A: {party_a}

\u201cMinimum Transfer Amount\u201d means with respect to Party B: $250,000
"""


def annex(party_a: str = "$100,000", extra: str = "") -> read.Agreement:
    """The invented annex as a plain-text agreement."""
    text = ANNEX.format(party_a=party_a) + extra
    return read.from_bytes(text.encode(), read.TEXT, "annex.txt")


def cdm(amount: object = 100000, role: str = "Party1") -> dict:
    """A CDM record stating one minimum transfer amount."""
    election = {"party": role, "fixedAmount": {"amount": {"value": amount}}}
    other = {"party": "Party2" if role == "Party1" else "Party1"}
    other["fixedAmount"] = {"amount": {"value": 999}}
    obligations = {"minimumTransferAmount": {"partyElection": [other, election]}}
    elections = {"creditSupportObligations": obligations}
    return {
        "agreementTerms": {"agreement": {"creditSupportAgreementElections": elections}}
    }


@pytest.fixture
def samples() -> Path:
    """The fetched public samples. Skipped when absent, unless required."""
    if not SAMPLES.is_dir():
        if REQUIRE_SAMPLES:
            pytest.fail("the samples are required: run scripts/fetch_samples.py")
        pytest.skip("samples not fetched: run scripts/fetch_samples.py")
    return SAMPLES
