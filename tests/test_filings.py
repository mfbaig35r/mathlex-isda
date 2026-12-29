"""The development filings against fixtures/edgar-dev.json.

The filings are fetched by scripts/fetch_edgar.py and are never committed, so
these tests are skipped where they are absent. What the kit makes of each one
is recorded in fixtures/edgar-dev-results.json by scripts/dev_snapshot.py, and
a change in any result fails here until that file is regenerated and its diff
read.

These filings were in view while the kit was built, so this guards against
regressions. It measures nothing: the held-out tests do that.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from functools import cache
from pathlib import Path

import pytest
from conftest import planted, results

from mathlex_isda import forms, read
from mathlex_isda.check import check
from mathlex_isda.record import Record
from mathlex_isda.report import Report

ROOT = Path(__file__).resolve().parents[1]
FILINGS = Path(os.environ.get("MATHLEX_ISDA_FILINGS") or ROOT / ".samples" / "edgar")
FIXTURE = json.loads((ROOT / "fixtures" / "edgar-dev.json").read_text(encoding="utf-8"))
RECORDED = json.loads(
    (ROOT / "fixtures" / "edgar-dev-results.json").read_text(encoding="utf-8")
)
ANNEXES = {annex["id"]: annex for annex in FIXTURE["annexes"]}
# Exhibits the kit checks: it detects the form the fixture records.
CHECKED = [
    name
    for name, annex in ANNEXES.items()
    if annex["values"] and RECORDED[name]["form"] == annex["form"]
]
# Exhibits recorded as neither form that the kit reads as an annex all the
# same. Each holds more than one annex, which the kit cannot yet tell.
SEVERAL_ANNEXES = {
    "2007-1376118",
    "2007-1399477",
    "2007-1403779",
    "2007-1382155",
    "2007-1387482",
    "2007-1399244",
    "2007-1397073",
}
# An exhibit recorded as neither form that the kit reads as an annex: a
# confirmation that changes Paragraph 13 of an annex it holds no copy of.
ELECTIONS_IN_A_CONFIRMATION = {"2018-1619762"}
# Annexes the kit does not recognise: two interim annexes inside a
# confirmation, and a schedule that calls itself a "unilateral CSA schedule".
NOT_RECOGNISED = {"2008-1344632", "2026-1114483", "2007-1390735"}
# Exhibits recorded as neither form that the kit reads as the 1995 English
# annex, and are on that form. Two were recorded before the kit read English
# law; the elections of one choose the law of Ontario, which the kit does not
# see, because it reads the law from the heading. The third is the form
# without its elections, recorded as neither because it is not complete.
ON_THE_ENGLISH_FORM = {"2014-1549785", "2023-1964886", "2006-800344"}
# A file the kit refuses: its HTML is nested too deeply for the reader.
NOT_READ = {"2005-1333140"}


def file_name(annex: dict) -> str:
    """The name an exhibit is kept under: a plain text exhibit stays text."""
    return annex["id"] + (".txt" if annex["url"].lower().endswith(".txt") else ".htm")


pytestmark = pytest.mark.skipif(
    not all((FILINGS / file_name(annex)).exists() for annex in ANNEXES.values()),
    reason="filings not fetched: run scripts/fetch_edgar.py",
)


def script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


dev_snapshot = script("dev_snapshot")


@cache
def loaded(name: str) -> tuple[read.Agreement, str]:
    agreement = read.read(FILINGS / file_name(ANNEXES[name]))
    return agreement, forms.detect(agreement)


@cache
def baseline(name: str) -> Report:
    return check(loaded(name)[0], dev_snapshot.stated(ANNEXES[name]), loaded(name)[1])


def expected(name: str) -> dict[str, str]:
    matched = dict.fromkeys(ANNEXES[name]["values"], "Match")
    return {**matched, **RECORDED[name]["not_matched"]}


def test_the_recorded_results_cover_every_filing():
    assert set(RECORDED) == set(ANNEXES)
    assert all(not dev_snapshot.stated(ANNEXES[name]).problems for name in CHECKED)


@pytest.mark.parametrize("name", ANNEXES)
def test_the_file_is_the_one_the_fixture_was_read_from(name):
    digest = hashlib.sha256(
        (FILINGS / file_name(ANNEXES[name])).read_bytes()
    ).hexdigest()
    assert f"sha256:{digest}" == ANNEXES[name]["sha256"]


@pytest.mark.parametrize("name", ANNEXES)
def test_each_filing_gives_the_recorded_result(name):
    assert dev_snapshot.result(ANNEXES[name], FILINGS) == RECORDED[name]


def test_the_form_is_right_except_where_the_kit_is_known_to_fall_short():
    wrong = {
        name
        for name, annex in ANNEXES.items()
        if RECORDED[name]["form"]
        != (None if annex["form"] == "other" else annex["form"])
    }
    read_as_an_annex = SEVERAL_ANNEXES | ELECTIONS_IN_A_CONFIRMATION
    known = read_as_an_annex | ON_THE_ENGLISH_FORM | NOT_RECOGNISED | NOT_READ
    assert wrong == known
    assert all(RECORDED[name]["form"] is None for name in NOT_READ)
    assert all(RECORDED[name]["form"] == "csa-1994-ny" for name in read_as_an_annex)
    assert all(RECORDED[name]["form"] is None for name in NOT_RECOGNISED)


def test_no_value_is_read_wrongly_on_any_filing_the_kit_has_seen():
    """A term the kit cannot settle is a miss of some kind, never a Mismatch
    against a value a person confirmed."""
    mismatched = [
        (name, term)
        for name in ANNEXES
        for term, outcome in RECORDED[name]["not_matched"].items()
        if outcome == "Mismatch"
    ]
    assert mismatched == []


def test_what_a_filing_adds_after_a_name_is_shown_beside_the_match():
    notes = RECORDED["swissre-2007"]["notes"]["party_b"]
    assert notes.startswith("the agreement adds: not in its individual capacity")
    assert "party_b" not in RECORDED["swissre-2007"]["not_matched"]
    described = RECORDED["2025-1690080"]["notes"]
    assert described["party_a"] == (
        "the agreement adds: established as a Limited Liability company under the "
        "laws of Delaware"
    )


# Exhibits where at least one term matched. Some record only the parties'
# names, and on a few of those the kit finds neither.
WITH_A_MATCH = [
    name
    for name in CHECKED
    if set(ANNEXES[name]["values"]) - set(RECORDED[name]["not_matched"])
]


def test_most_filings_have_a_term_that_matched():
    assert len(CHECKED) - len(WITH_A_MATCH) <= 4


@pytest.mark.parametrize("name", WITH_A_MATCH)
def test_a_planted_error_is_caught_on_every_term_that_matched(name):
    """Every matched term is given a wrong value at once: some filings are
    large, and one check of each is enough to show each error is caught. The
    samples and the invented annex plant one error at a time."""
    agreement, form = loaded(name)
    values = dev_snapshot.stated(ANNEXES[name]).values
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
