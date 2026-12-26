"""Reading a CDM record."""

from __future__ import annotations

import pytest
from conftest import cdm

from mathlex_isda.record import RecordError, from_cdm


def test_party_a_is_the_party_with_role_party1_wherever_it_is_listed():
    assert from_cdm(cdm(100000)) == {"mta.party_a": "100000"}
    assert from_cdm(cdm(100000, role="Party2")) == {"mta.party_a": "999"}


def test_a_whole_amount_written_with_a_decimal_point_is_read():
    assert from_cdm(cdm(100000.0)) == {"mta.party_a": "100000"}


@pytest.mark.parametrize("amount", [100000.5, "100000", True])
def test_an_amount_that_is_not_a_whole_number_is_refused(amount):
    with pytest.raises(RecordError):
        from_cdm(cdm(amount))


def test_a_record_with_no_elections_is_refused():
    with pytest.raises(RecordError, match="no credit support agreement elections"):
        from_cdm({"agreementTerms": {}})
