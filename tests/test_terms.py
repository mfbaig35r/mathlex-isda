"""The term list: closed lists, conversions the kernel runs, and the package."""

from __future__ import annotations

import json
from importlib import resources

import pytest
from mathlex_kernel.core import derive

from mathlex_isda import terms
from mathlex_isda.find.patterns import FINDERS

TABLES = {
    "months": terms.MONTHS,
    "meridiems": terms.MERIDIEMS,
    "noons": terms.NOONS,
    "currencies": terms.CURRENCIES,
    "cities": terms.CITIES,
    "laws": terms.LAWS,
    "directions": terms.DIRECTIONS,
    "zeros": terms.ZEROS,
    "infinities": terms.INFINITIES,
    "zero provisos": terms.ZERO_PROVISOS,
}


def converted(conversion: terms.Json, quote: str) -> str:
    """What the kernel makes of a quote, as text."""
    value = derive.value_to_json(derive.run(conversion, derive.Scope(quote)))
    return str(next(iter(value.values())))


@pytest.mark.parametrize("name", TABLES)
def test_the_kernel_reads_every_wording_of_a_closed_list(name):
    table = TABLES[name]
    conversion = terms.lookup(table)
    for wording, value in table.items():
        assert converted(conversion, wording) == value
        assert converted(conversion, wording.upper()) == value


@pytest.mark.parametrize("name", TABLES)
def test_a_wording_outside_a_closed_list_cannot_match(name):
    assert converted(terms.lookup(TABLES[name]), "something else") == terms.NO_READING
    assert terms.NO_READING not in TABLES[name].values()


def test_no_record_value_can_look_like_the_fallback():
    for term in terms.TERMS.values():
        if term.id not in ("party_a", "party_b"):
            assert not term.shape.fullmatch(terms.NO_READING), term.id


@pytest.mark.parametrize(
    ("quote", "factor", "value"),
    [
        ("5", 1_000_000, "5000000"),
        ("5.25", 1_000_000, "5250000"),
        ("2,500", 1_000, "2500000"),
    ],
)
def test_a_scaled_amount_is_a_whole_number(quote, factor, value):
    assert converted(terms.scaled(factor), quote) == value


@pytest.mark.parametrize(
    ("quote", "value"), [("250,000", "250000"), ("250,000.00", "250000"), ("05", "5")]
)
def test_a_whole_amount_drops_grouping_and_zero_cents(quote, value):
    assert converted(terms.whole(), quote) == value


def test_every_term_has_a_finder_and_every_finder_a_term():
    assert set(FINDERS) == set(terms.TERMS)


@pytest.mark.parametrize("form", terms.FORMS)
def test_the_package_definitions_are_built_from_the_term_list(form):
    package = resources.files("mathlex_isda") / "package" / "finance.isda"
    committed = json.loads((package / f"{form}.json").read_bytes())
    assert committed == terms.definition(form), "run scripts/build_package.py"


def test_the_2016_form_has_no_threshold():
    claims = terms.definition(terms.CSA_2016_VM)["claims"]
    assert not any(claim.startswith("threshold") for claim in claims)
    assert "threshold.party_a" in terms.definition(terms.CSA_1994)["claims"]
    english = terms.definition(terms.CSA_2016_VM_EN)["claims"]
    assert not any(claim.startswith("threshold") for claim in english)
    assert "threshold.party_a" in terms.definition(terms.CSA_1995_EN)["claims"]


def test_the_english_forms_have_the_same_terms_as_the_new_york_ones():
    for new_york, english in zip(
        terms.NEW_YORK_FORMS, terms.ENGLISH_FORMS, strict=True
    ):
        assert terms.definition(new_york) == terms.definition(english)


def test_a_currency_before_an_amount_is_a_whole_word():
    amount = terms.TERMS["mta.party_a"].readings_on(terms.CSA_1995_EN)
    read = [
        words
        for words in ("EUR 250,000", "EURO 250,000", "Euros 250,000", "GBP250,000")
        if any(r.spans(words) and r.parts for r in amount)
    ]
    assert read == ["EUR 250,000", "EURO 250,000", "Euros 250,000", "GBP250,000"]
    for words in ("EUROPE 250,000", "EURX 250,000", "SEK 250,000", "A$250,000"):
        assert not any(r.spans(words) for r in amount), words


def test_a_bare_dollar_sign_has_a_reading_under_new_york_law_only():
    term = terms.TERMS["mta.party_a.currency"]

    def reads(form: str, words: str) -> bool:
        return any(r.spans(words) and r.parts for r in term.readings_on(form))

    for form in terms.NEW_YORK_FORMS:
        assert reads(form, "$")
    for form in terms.ENGLISH_FORMS:
        assert not reads(form, "$")
        for words in ("USD", "US$", "U.S.$", "EUR", "EURO", "GBP", "\u00a3"):
            assert reads(form, words), words
