"""Form detection: two forms are read, the rest are refused with a reason."""

from __future__ import annotations

import pytest
from conftest import annex

from mathlex_isda import read
from mathlex_isda.forms import UnknownFormError, detect
from mathlex_isda.terms import CSA_1994, CSA_2016_VM


def headed(*lines: str) -> read.Agreement:
    return read.from_bytes("\n\n".join(lines).encode(), read.TEXT, "annex.txt")


def test_the_1994_new_york_annex():
    assert detect(annex()) == CSA_1994


def test_the_2016_variation_margin_annex():
    agreement = headed(
        "(Agreements Subject to New York Law Only)",
        "2016 CREDIT SUPPORT ANNEX FOR VARIATION MARGIN (VM) dated as of June 10 2024",
    )
    assert detect(agreement) == CSA_2016_VM


@pytest.mark.parametrize(
    ("heading", "reason"),
    [
        ("CREDIT SUPPORT ANNEX (Subject to English Law)", "an English law document"),
        ("CREDIT SUPPORT DEED (Subject to English Law)", "a Credit Support Deed"),
        (
            "2018 CREDIT SUPPORT ANNEX FOR INITIAL MARGIN (IM) Subject to New York Law",
            "an initial margin document",
        ),
        ("COLLATERAL TRANSFER AGREEMENT", "a collateral transfer agreement"),
    ],
)
def test_another_form_is_refused_by_name(heading, reason):
    with pytest.raises(UnknownFormError, match=reason):
        detect(headed(heading))


def test_a_heading_that_names_no_annex_is_refused():
    with pytest.raises(UnknownFormError, match="does not name a Credit Support Annex"):
        detect(headed("Master Services Agreement", "Subject to New York Law"))


def test_an_annex_that_does_not_say_its_law_is_refused_with_the_way_out():
    with pytest.raises(UnknownFormError, match="--form"):
        detect(headed("CREDIT SUPPORT ANNEX to the Schedule"))
