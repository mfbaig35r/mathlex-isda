"""Reading a record: Common Domain Model JSON and CSV."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import RECORD

from mathlex_isda.record import RecordError, from_cdm, from_csv, read


def amount(party: str, value: object, zero: bool = False) -> dict:
    return {
        "party": party,
        "fixedAmount": {
            "zeroEvent": zero,
            "amount": {"value": value, "unit": {"currency": {"@data": "USD"}}},
        },
    }


def time(party: str | None, clock: str, city: str) -> dict:
    stated = {"hourMinuteTime": clock, "businessCenter": {"@data": city}}
    return {"party": party, "notificationTime": stated} if party else stated


def cdm() -> dict:
    """A CDM record that states the same terms as the tests' record."""
    elections = {
        "masterAgreementDatedAsOfDate": {"masterAgreementDatedAsOfDate": "2024-06-10"},
        "baseAndEligibleCurrency": {"baseCurrency": "USD"},
        "creditSupportObligations": {
            "threshold": {
                "partyElection": [
                    {"party": "Party2", "infinity": True},
                    amount("Party1", 5000000),
                ]
            },
            "minimumTransferAmount": {
                "partyElection": [
                    amount("Party1", 250000),
                    amount("Party2", 100000.0, True),
                ]
            },
            "rounding": {
                "deliveryAmount": 10000,
                "deliveryDirection": "Up",
                "returnAmount": 10000,
                "returnDirection": "Down",
                "currency": "USD",
            },
        },
        "calculationAndTiming": {
            "notificationTime": {
                "partyElections": [
                    time("Party1", "13:00:00", "USNY"),
                    time("Party2", "13:00:00", "USNY"),
                ]
            }
        },
        "disputeResolution": {"resolutionTime": time(None, "10:00:00", "GBLO")},
    }
    return {
        "agreementDate": "2024-06-12",
        "legalAgreementIdentification": {"governingLaw": "USNY"},
        "agreementTerms": {
            "counterparty": [
                {
                    "role": "Party2",
                    "partyReference": {"name": {"@data": "Quarry Fund LP"}},
                },
                {
                    "role": "Party1",
                    "partyReference": {"name": {"@data": "Harbor Bank, N.A."}},
                },
            ],
            "agreement": {"creditSupportAgreementElections": elections},
        },
    }


EXTRA = {
    "threshold.party_a.zero_on_event": "false",
    "mta.party_a.zero_on_event": "false",
}


def test_a_cdm_record_gives_every_term_it_states():
    record = from_cdm(cdm())
    assert record.values == {**RECORD, **EXTRA}
    assert record.problems == ()


def test_n8_parties_are_read_by_role_not_by_their_order():
    data = cdm()
    data["agreementTerms"]["counterparty"].reverse()
    obligations = data["agreementTerms"]["agreement"][
        "creditSupportAgreementElections"
    ]["creditSupportObligations"]
    obligations["minimumTransferAmount"]["partyElection"].reverse()
    assert from_cdm(data).values == {**RECORD, **EXTRA}


def test_a_party_listed_twice_is_a_problem_and_the_first_is_used():
    data = cdm()
    timing = data["agreementTerms"]["agreement"]["creditSupportAgreementElections"][
        "calculationAndTiming"
    ]
    timing["notificationTime"]["partyElections"][1] = time("Party1", "09:00:00", "GBLO")
    record = from_cdm(data)
    assert record.values["notification_time.party_a"] == "13:00"
    assert "notification_time.party_b" not in record.values
    assert record.problems == (
        "notification time: the record lists Party A twice; the first is used",
    )


def test_a_threshold_is_an_amount_infinity_or_a_ratings_table():
    data = cdm()
    elected = data["agreementTerms"]["agreement"]["creditSupportAgreementElections"][
        "creditSupportObligations"
    ]["threshold"]["partyElection"]
    elected[0] = {
        "party": "Party2",
        "ratingsBased": {"zeroEvent": True, "variableSet": []},
    }
    elected[1] = {"party": "Party1", "somethingNew": {}}
    values = from_cdm(data).values
    assert values["threshold.party_b"] == "ratings_table"
    assert values["threshold.party_b.zero_on_event"] == "true"
    assert values["threshold.party_a"] == "other"


@pytest.mark.parametrize("value", [250000.5, "many", float("inf"), -1, [1]])
def test_a_value_the_kit_cannot_use_is_a_problem_not_a_silent_drop(value):
    data = cdm()
    data["agreementTerms"]["agreement"]["creditSupportAgreementElections"][
        "creditSupportObligations"
    ]["minimumTransferAmount"]["partyElection"][0] = amount("Party1", value)
    record = from_cdm(data)
    assert "mta.party_a" not in record.values
    assert any(p.startswith("mta.party_a: the record's value") for p in record.problems)


def test_a_time_with_seconds_is_a_problem():
    data = cdm()
    data["agreementTerms"]["agreement"]["creditSupportAgreementElections"][
        "disputeResolution"
    ]["resolutionTime"]["hourMinuteTime"] = "10:00:30"
    record = from_cdm(data)
    assert "resolution_time" not in record.values
    assert len(record.problems) == 1


def test_a_record_with_no_elections_is_refused():
    with pytest.raises(RecordError, match="no credit support agreement elections"):
        from_cdm({"agreementTerms": {}})


def test_a_csv_record_states_terms_by_name():
    lines = ["term,value", *(f'{term},"{value}"' for term, value in RECORD.items())]
    record = from_csv("\n".join(lines) + "\n")
    assert record.values == RECORD
    assert record.problems == ()


def test_a_csv_record_naming_an_unknown_term_is_refused():
    with pytest.raises(RecordError, match=r"does not know: 'mta\.party_c'"):
        from_csv("term,value\nmta.party_c,5\n")


def test_a_csv_record_without_its_columns_is_refused():
    with pytest.raises(RecordError, match="columns term and value"):
        from_csv("name,amount\nmta.party_a,5\n")


def test_a_csv_value_of_the_wrong_shape_or_stated_twice_is_a_problem():
    record = from_csv(
        "term,value\nmta.party_a,250000\nmta.party_a,9\nannex_date,June 2024\n"
    )
    assert record.values == {"mta.party_a": "250000"}
    assert len(record.problems) == 2


def test_a_record_file_of_another_type_is_refused(tmp_path: Path):
    path = tmp_path / "record.xml"
    path.write_text("<record/>")
    with pytest.raises(RecordError, match=r"\.json or a \.csv"):
        read(path)
