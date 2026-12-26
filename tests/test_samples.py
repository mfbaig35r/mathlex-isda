"""The public samples: a PDF and its record, through pdftotext and the kernel."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from conftest import REQUIRE_SAMPLES

from mathlex_isda import read, record
from mathlex_isda.check import check
from mathlex_isda.report import Result

FIRST = "legacy-csa-sample-data/01-1994-ny-law-csa/01-1994-ny-law-csa"


def test_one_term_on_the_first_sample(samples: Path):
    if shutil.which("pdftotext") is None:
        if REQUIRE_SAMPLES:
            pytest.fail("pdftotext is required: install poppler")
        pytest.skip("pdftotext is not installed")
    agreement = read.read(samples / f"{FIRST}.pdf")
    outcome = check(agreement, record.read(samples / f"{FIRST}.json"), "csa-1994-ny")
    (finding,) = outcome.findings
    assert (finding.term, finding.record_value) == ("mta.party_a", "100000")
    assert finding.result is Result.MATCH
    assert finding.from_pdf_text
    assert finding.quotes[0].text == "100,000"
    assert agreement.layer is not None
    assert agreement.layer.engine == "pdftotext"
