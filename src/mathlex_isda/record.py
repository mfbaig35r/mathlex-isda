"""Read a data record into plain values: term name to the value as shown.

Version 0.1.0 reads one term from Common Domain Model JSON. The CSV reader,
every other term and the record checks come in build step 2.
"""

from __future__ import annotations

import json
from pathlib import Path

type Record = dict[str, str]

ELECTIONS = ("agreementTerms", "agreement", "creditSupportAgreementElections")
# The record names parties by role. Array order is not reliable.
ROLES = {"Party1": "party_a", "Party2": "party_b"}


class RecordError(Exception):
    """The record cannot be read. The message says why, for a person."""


def read(path: Path) -> Record:
    """Read a record file by its extension."""
    if path.suffix.lower() != ".json":
        raise RecordError(f"{path.name}: this version reads CDM JSON records only")
    try:
        data = json.loads(path.read_bytes())
    except (ValueError, UnicodeDecodeError) as error:
        raise RecordError(f"{path.name}: not valid JSON ({error})") from error
    return from_cdm(data)


def from_cdm(data: object) -> Record:
    """The terms a CDM legal agreement record states."""
    elections = _at(data, *ELECTIONS)
    if elections is None:
        raise RecordError("the record has no credit support agreement elections")
    record: Record = {}
    transfer = _at(elections, "creditSupportObligations", "minimumTransferAmount")
    for election in _at(transfer, "partyElection") or []:
        party = ROLES.get(_at(election, "party"))
        amount = _at(election, "fixedAmount", "amount", "value")
        if party == "party_a" and amount is not None:
            record["mta.party_a"] = _whole(amount, "minimum transfer amount")
    return record


def _whole(amount: object, name: str) -> str:
    if isinstance(amount, bool) or not isinstance(amount, int | float):
        raise RecordError(f"the record's {name} is not a number: {amount!r}")
    if amount != int(amount):
        raise RecordError(f"the record's {name} is not a whole amount: {amount!r}")
    return str(int(amount))


def _at(data: object, *keys: str) -> object:
    for key in keys:
        if not isinstance(data, dict) or key not in data:
            return None
        data = data[key]
    return data
