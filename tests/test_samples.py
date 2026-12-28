"""The sixteen public samples in scope: each PDF against its own record,
then with one value changed, then with the agreement reworded. Nine are on
the New York law forms and seven on the English law ones.

Everything not listed in EXPECTED is a Match. Each listed result was checked
by eye against the PDF's text (docs/REQUIREMENTS.md, section 8)."""

from __future__ import annotations

import re
import shutil
from dataclasses import replace
from functools import cache
from pathlib import Path

import pytest
from conftest import REQUIRE_SAMPLES, SAMPLES, planted, results

from mathlex_isda import forms, read, record
from mathlex_isda.check import check
from mathlex_isda.record import Record
from mathlex_isda.report import Report
from mathlex_isda.terms import ENGLISH_FORMS

LEGACY, VM = "legacy-csa-sample-data", "vm-csa-sample-data"
NO_PROVISO = {
    f"{term}.{party}.zero_on_event": "Not stated"
    for term in ("threshold", "mta")
    for party in ("party_a", "party_b")
}
VM_NO_PROVISO = {k: v for k, v in NO_PROVISO.items() if k.startswith("mta")}
EXPECTED: dict[str, dict[str, str]] = {
    # The record shortens both names; the threshold is a ratings table.
    f"{LEGACY}/01-1994-ny-law-csa": {
        "party_a": "Mismatch",
        "party_b": "Mismatch",
        "base_currency": "Not found",
        "threshold.party_a": "Not read",
        "threshold.party_a.zero_on_event": "Not stated",
        "mta.party_a.zero_on_event": "Not stated",
    },
    f"{LEGACY}/04-1994-ny-law-csa": {"base_currency": "Not found", **NO_PROVISO},
    # The PDF says "3 million million" for Party B, and repeats a label before
    # a page break in Party B's minimum transfer amount. Its threshold proviso
    # is about "a party", so it covers Party A too; the record says it does not.
    f"{LEGACY}/07-1994-ny-law-csa": {
        "base_currency": "Not found",
        "threshold.party_a.zero_on_event": "Mismatch",
        "threshold.party_b": "Not read",
        "mta.party_b": "Not read",
        "mta.party_b.currency": "Not stated",
    },
    # The names sit in a fill-in line the PDF's text scrambles.
    f"{LEGACY}/08-1994-ny-law-csa": {
        "party_a": "Not found",
        "party_b": "Not found",
        "base_currency": "Not found",
        **NO_PROVISO,
    },
    f"{VM}/01-2016-ny-law-vm-csa": VM_NO_PROVISO,
    f"{VM}/02-2016-ny-law-vm-csa": {"annex_date": "Mismatch", **VM_NO_PROVISO},
    # The PDF's amounts are blank.
    f"{VM}/03-2016-ny-law-vm-csa": {
        "resolution_time": "Mismatch",
        "mta.party_a": "Not stated",
        "mta.party_b": "Not stated",
        "rounding.delivery.amount": "Not stated",
        "rounding.return.amount": "Not stated",
        # The form prints "$" before each blank. That is no currency of an
        # amount the parties agreed, so it is not a Match.
        "mta.party_a.currency": "Not stated",
        "mta.party_b.currency": "Not stated",
        "rounding.delivery.currency": "Not stated",
        "rounding.return.currency": "Not stated",
        **VM_NO_PROVISO,
    },
    f"{VM}/04-2016-ny-law-vm-csa": VM_NO_PROVISO,
    # Rounding is to a multiple of "10,000 units of Base Currency", so no
    # currency is written beside the amount.
    f"{VM}/05-2016-ny-law-vm-csa": {
        "rounding.delivery.currency": "Not stated",
        "rounding.return.currency": "Not stated",
    },
    # English law. Every amount in these two is written with a bare "$",
    # which under English law does not say whose dollar it is. The records
    # say USD; the kit does not say they match. In sample 05 the base
    # currency is the euro.
    f"{LEGACY}/02-1995-eng-law-csa": {
        "mta.party_a.currency": "Not read",
        "mta.party_b.currency": "Not read",
        "rounding.delivery.currency": "Not read",
        "rounding.return.currency": "Not read",
        **NO_PROVISO,
    },
    f"{LEGACY}/05-1995-eng-law-csa": {
        "threshold.party_a.currency": "Not read",
        "threshold.party_b.currency": "Not read",
        "mta.party_a.currency": "Not read",
        "mta.party_b.currency": "Not read",
        **NO_PROVISO,
    },
    # The proviso follows Party B's amount and speaks of "such party", which
    # points back at the party just named. The record gives it to both.
    # Rounding is to "10,000" with no currency beside it.
    f"{VM}/06-2016-eng-law-vm-csa": {
        "mta.party_a.zero_on_event": "Not stated",
        "rounding.delivery.currency": "Not stated",
        "rounding.return.currency": "Not stated",
    },
    f"{VM}/07-2016-eng-law-vm-csa": {},
    f"{VM}/08-2016-eng-law-vm-csa": {},
    f"{VM}/09-2016-eng-law-vm-csa": {},
    f"{VM}/10-2016-eng-law-vm-csa": {},
}
PROBLEMS = {
    f"{LEGACY}/04-1994-ny-law-csa": (
        "notification time: the record lists Party A twice; the first is used",
    )
}
SAMPLE_NAMES = list(EXPECTED)

pytestmark = pytest.mark.usefixtures("samples")


@pytest.fixture(autouse=True)
def _pdftotext() -> None:
    if shutil.which("pdftotext") is None:
        if REQUIRE_SAMPLES:
            pytest.fail("pdftotext is required: install poppler")
        pytest.skip("pdftotext is not installed")


@cache
def loaded(name: str) -> tuple[read.Agreement, Record, str]:
    base = SAMPLES / name / Path(name).name
    agreement = read.read(base.with_suffix(".pdf"))
    return agreement, record.read(base.with_suffix(".json")), forms.detect(agreement)


@cache
def baseline(name: str) -> Report:
    return check(*loaded(name))


def expected(name: str) -> dict[str, str]:
    _, stated, _ = loaded(name)
    return {**dict.fromkeys(stated.values, "Match"), **EXPECTED[name]}


@pytest.mark.parametrize("name", SAMPLE_NAMES)
def test_each_sample_against_its_own_record(name):
    report = baseline(name)
    assert results(report) == expected(name)
    assert report.problems == PROBLEMS.get(name, ())
    assert all(
        f.from_layer == "PDF text" for f in report.findings if f.result.value == "Match"
    )


def test_the_known_mismatches_show_both_sides():
    dates = {f.term: f for f in baseline(f"{VM}/02-2016-ny-law-vm-csa").findings}
    assert dates["annex_date"].record_value == "2024-06-10"
    assert dates["annex_date"].quotes[0].text == "January 30 2023"
    times = {f.term: f for f in baseline(f"{VM}/03-2016-ny-law-vm-csa").findings}
    assert times["resolution_time"].record_value == "01:00"
    assert times["resolution_time"].quotes[0].text == "1:00 p.m."
    assert times["mta.party_a.currency"].note == "the amount it belongs to is blank"
    # The record says the amount falls to zero on an event; no clause was found.
    assert times["mta.party_a.zero_on_event"].note == (
        "the kit found no such clause for this party, but the record says there is one"
    )
    names = {f.term: f for f in baseline(f"{LEGACY}/01-1994-ny-law-csa").findings}
    assert (
        names["party_a"].note
        == 'differs: check the name (only the agreement has "Ltd.")'
    )


def test_the_form_of_every_sample_is_detected_or_refused():
    """All thirty credit support samples: the sixteen in scope are read as
    their form, and every other one is refused: the deeds, the initial margin
    documents and the custody documents."""
    detected = {}
    for pdf in sorted(SAMPLES.glob("*/*/*.pdf")):
        name = f"{pdf.parent.parent.name}/{pdf.parent.name}"
        try:
            detected[name] = forms.detect(read.read(pdf))
        except forms.UnknownFormError:
            detected[name] = None
    in_scope = {name: form for name, form in detected.items() if form}
    assert set(in_scope) == set(SAMPLE_NAMES)
    named = {
        "1994-ny-law-csa": "csa-1994-ny",
        "2016-ny-law-vm-csa": "csa-2016-vm-ny",
        "1995-eng-law-csa": "csa-1995-en",
        "2016-eng-law-vm-csa": "csa-2016-vm-en",
    }
    assert all(form == named[name.split("/")[1][3:]] for name, form in in_scope.items())
    assert sorted(set(in_scope.values())) == sorted(named.values())
    assert len(detected) >= 30


@pytest.mark.parametrize("name", SAMPLE_NAMES)
def test_planted_errors_are_caught_on_every_term_that_matched(name):
    agreement, stated, form = loaded(name)
    places = {f.term: f.quotes for f in baseline(name).findings}
    matched = [f.term for f in baseline(name).findings if f.result.value == "Match"]
    assert matched
    for term in matched:
        # Stated in several places, a term that cannot match is ambiguous.
        caught = "Ambiguous" if len(places[term]) > 1 else "Mismatch"
        for wrong in planted(term, stated.values[term]):
            changed = Record({**stated.values, term: wrong}, stated.problems)
            report = check(agreement, changed, form)
            assert results(report) == {**expected(name), term: caught}, (term, wrong)


# Negative controls built by script: the sample's own text with one thing
# reworded everywhere it occurs. No result may change.
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
REWORDINGS = {
    "n1_usd_for_the_dollar_sign": lambda t: re.sub(r"\$ ?(?=\d)", "USD ", t),
    "n1_cents_added": lambda t: re.sub(
        r"(\$ ?\d[\d,]*\d)(?![\d,.]|\s(?:million|thousand))", r"\1.00", t
    ),
    "n3_day_before_month": lambda t: re.sub(
        rf"\b({MONTHS}) (\d{{1,2}})(?:st|nd|rd|th)?,? (\d{{4}})", r"\2 \1 \3", t
    ),
    "n3_ordinal_and_comma": lambda t: re.sub(
        rf"\b({MONTHS}) (\d{{1,2}})(?:st|nd|rd|th)?,? (\d{{4}})", r"\1 \2th, \3", t
    ),
    "n4_times_without_dots": lambda t: re.sub(
        r"(\d) ?([ap])\.?m\.?(?=,)", lambda m: f"{m[1]}{m[2]}m", t
    ),
    "n5_new_york_city": lambda t: t.replace("New York time", "New York City time"),
    "n6_no_break_spaces": lambda t: t.replace(
        "New York time", "New\u00a0York time"
    ).replace("Party A:", "Party\u00a0A:"),
    "n6_straight_quotes": lambda t: t.replace("\u201c", '"').replace("\u201d", '"'),
}


def reworded(name: str, rewording: str) -> Report:
    agreement, stated, form = loaded(name)
    text = REWORDINGS[rewording](agreement.data.decode())
    changed = replace(
        read.from_bytes(text.encode(), read.TEXT, "layer.txt"), layer=agreement.layer
    )
    return check(changed, stated, form)


# Under English law, "USD" for "$" is not a harmless rewording: it names the
# currency that the sign alone does not.
NAMES_THE_DOLLAR = "n1_usd_for_the_dollar_sign"


@pytest.mark.parametrize("rewording", REWORDINGS)
@pytest.mark.parametrize("name", SAMPLE_NAMES)
def test_a_reworded_sample_gives_the_same_results(name, rewording):
    if rewording == NAMES_THE_DOLLAR and loaded(name)[2] in ENGLISH_FORMS:
        pytest.skip("not a harmless rewording under English law; tested below")
    assert results(reworded(name, rewording)) == expected(name)


@pytest.mark.parametrize(
    "name", [f"{LEGACY}/02-1995-eng-law-csa", f"{LEGACY}/05-1995-eng-law-csa"]
)
def test_naming_the_dollar_in_an_english_sample_turns_not_read_into_a_match(name):
    """Change one fact: the agreement now says whose dollar it is."""
    unread = [term for term, result in EXPECTED[name].items() if result == "Not read"]
    assert unread
    assert all(term.endswith(".currency") for term in unread)
    after = results(reworded(name, NAMES_THE_DOLLAR))
    assert after == {**expected(name), **dict.fromkeys(unread, "Match")}


def test_the_rewordings_change_the_samples():
    """A control that rewords nothing proves nothing."""
    texts = [loaded(name)[0].data.decode() for name in SAMPLE_NAMES]
    for rewording, reword in REWORDINGS.items():
        assert sum(reword(text) != text for text in texts) >= 5, rewording
