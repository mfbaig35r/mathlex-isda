"""Read a data record into plain values: term name to the value as shown.

Two formats: Common Domain Model JSON (a legal agreement with credit support
elections) and a simple CSV with the columns ``term`` and ``value``. A value
the kit cannot use is never dropped silently: it becomes a problem the report
lists.
"""

from __future__ import annotations

import csv
import io
import json
import math
from dataclasses import dataclass, replace
from pathlib import Path

from mathlex_kernel.core import canonical

from mathlex_isda.terms import PARTIES, TERMS

ELECTIONS = ("agreementTerms", "agreement", "creditSupportAgreementElections")
# The row a drafted record carries to say it has not been reviewed.
STATUS = "_status"
# The record names parties by role. Array order is not reliable.
ROLES = {"Party1": "party_a", "Party2": "party_b"}


class RecordError(Exception):
    """The record cannot be read. The message says why, for a person."""


@dataclass(frozen=True)
class Record:
    """A record's terms, and what a person should know about the record."""

    values: dict[str, str]
    problems: tuple[str, ...] = ()
    # The content address of the file the record was read from, where it was.
    source: str = ""


def read(path: Path) -> Record:
    """Read a record file by its extension."""
    suffix = path.suffix.lower()
    data = path.read_bytes()
    if suffix == ".json":
        try:
            parsed = json.loads(data)
        except (ValueError, UnicodeDecodeError) as error:
            raise RecordError(f"{path.name}: not valid JSON ({error})") from error
        return replace(from_cdm(parsed), source=canonical.content_address(data))
    if suffix == ".csv":
        try:
            stated = from_csv(data.decode("utf-8-sig"))
        except UnicodeDecodeError as error:
            raise RecordError(f"{path.name}: not UTF-8 text") from error
        return replace(stated, source=canonical.content_address(data))
    raise RecordError(f"{path.name}: a record is a .json or a .csv file")


def from_csv(text: str) -> Record:
    """A record from CSV text with the columns ``term`` and ``value``."""
    rows = csv.DictReader(io.StringIO(text))
    if rows.fieldnames is None or {"term", "value"} - set(rows.fieldnames):
        raise RecordError("a CSV record needs the columns term and value")
    stated: list[tuple[str, object]] = []
    problems: list[str] = []
    for row in rows:
        term_id = (row["term"] or "").strip()
        if term_id == STATUS:
            problems.append(
                f"the record is an {row['value']}. A record drawn from an agreement "
                "proves nothing about that agreement until a person has reviewed it"
            )
            continue
        if term_id not in TERMS:
            raise RecordError(
                f"the record names a term the kit does not know: {term_id!r}"
            )
        stated.append((term_id, row["value"] or ""))
    return _checked(stated, problems)


def from_cdm(data: object) -> Record:
    """The terms a CDM legal agreement record states."""
    elections = _at(data, *ELECTIONS)
    if not isinstance(elections, dict):
        raise RecordError("the record has no credit support agreement elections")
    problems: list[str] = []
    stated: list[tuple[str, object]] = []
    for role, entry in _by_party(
        _at(data, "agreementTerms", "counterparty"), "role", "party name", problems
    ):
        name = _at(entry, "partyReference", "name")
        stated.append((role, _at(name, "@data") or _at(name, "value")))
    stated += [
        ("annex_date", _at(data, "agreementDate")),
        (
            "master_date",
            _at(
                elections,
                "masterAgreementDatedAsOfDate",
                "masterAgreementDatedAsOfDate",
            ),
        ),
        ("governing_law", _at(data, "legalAgreementIdentification", "governingLaw")),
        ("base_currency", _at(elections, "baseAndEligibleCurrency", "baseCurrency")),
    ]
    obligations = _at(elections, "creditSupportObligations")
    for term, key in (("threshold", "threshold"), ("mta", "minimumTransferAmount")):
        elected = _at(obligations, key, "partyElection")
        for party, election in _by_party(elected, "party", term, problems):
            stated += _amount_election(f"{term}.{party}", election)
    rounding = _at(obligations, "rounding")
    for which in ("delivery", "return"):
        stated += [
            (f"rounding.{which}.amount", _at(rounding, f"{which}Amount")),
            (f"rounding.{which}.direction", _at(rounding, f"{which}Direction")),
            (
                f"rounding.{which}.currency",
                _currency(_at(rounding, f"{which}Amount"), _at(rounding, "currency")),
            ),
        ]
    times = _at(elections, "calculationAndTiming", "notificationTime", "partyElections")
    for party, election in _by_party(times, "party", "notification time", problems):
        stated += _time(f"notification_time.{party}", _at(election, "notificationTime"))
    stated += _time(
        "resolution_time", _at(elections, "disputeResolution", "resolutionTime")
    )
    return _checked(stated, problems)


def _amount_election(term_id: str, election: object) -> list[tuple[str, object]]:
    """A threshold or minimum transfer amount as one party elected it."""
    fixed = _at(election, "fixedAmount")
    ratings = _at(election, "ratingsBased")
    currency = None
    if fixed is not None:
        value: object = _at(fixed, "amount", "value")
        zero = _at(fixed, "zeroEvent")
        currency = _currency(value, _at(fixed, "amount", "unit", "currency", "@data"))
    elif ratings is not None:
        value, zero = "ratings_table", _at(ratings, "zeroEvent")
    elif _at(election, "infinity") is True:
        value, zero = "infinity", None
    else:
        value, zero = "other", None
    return [
        (term_id, value),
        (f"{term_id}.currency", currency),
        (f"{term_id}.zero_on_event", zero),
    ]


def _currency(amount: object, code: object) -> object:
    """The currency a record gives an amount. An amount of nothing has none
    worth checking, and the model writes "NA" where there is none."""
    positive = (
        isinstance(amount, int | float) and not isinstance(amount, bool) and amount > 0
    )
    return code if positive and code != "NA" else None


def _time(term_id: str, stated: object) -> list[tuple[str, object]]:
    return [
        (term_id, _at(stated, "hourMinuteTime")),
        (f"{term_id}.city", _at(stated, "businessCenter", "@data")),
    ]


def _by_party(
    entries: object, key: str, what: str, problems: list[str]
) -> list[tuple[str, object]]:
    """Each party's entry, by role. A role listed twice is a problem: the
    first entry is used and the report says so."""
    seen: dict[str, object] = {}
    for entry in entries if isinstance(entries, list) else []:
        role = _at(entry, key)
        party = ROLES.get(role) if isinstance(role, str) else None
        if party is None:
            problems.append(f"{what}: the record names a party the kit does not know")
        elif party in seen:
            problems.append(
                f"{what}: the record lists {PARTIES[party]} twice; the first is used"
            )
        else:
            seen[party] = entry
    return [(party, seen[party]) for party in PARTIES if party in seen]


def _checked(stated: list[tuple[str, object]], problems: list[str]) -> Record:
    """Keep the values that look as their terms require; list the others."""
    values: dict[str, str] = {}
    for term_id, raw in stated:
        if raw is None:
            continue
        shown = _shown(term_id, raw)
        term = TERMS[term_id]
        if term_id in values:
            problems.append(f"{term_id}: the record states it twice; the first is used")
        elif shown is None or not term.shape.fullmatch(shown):
            problems.append(
                f"{term_id}: the record's value {raw!r} is not {term.looks_like}; "
                "it was not checked"
            )
        else:
            values[term_id] = shown
    return Record(values, tuple(problems))


def _shown(term_id: str, raw: object) -> str | None:
    """A raw value as text: whole numbers without a decimal point, flags as
    true or false, a time without zero seconds."""
    if isinstance(raw, bool):
        return "true" if raw else "false"
    if isinstance(raw, int | float):
        whole = math.isfinite(raw) and raw == int(raw)
        return str(int(raw)) if whole else None
    if not isinstance(raw, str):
        return None
    is_time = term_id.split(".", maxsplit=1)[0].endswith(
        "_time"
    ) and not term_id.endswith("city")
    if is_time and raw.endswith(":00") and len(raw) == 8:
        return raw[:5]
    return raw


def _at(data: object, *keys: str) -> object:
    for key in keys:
        if not isinstance(data, dict) or key not in data:
            return None
        data = data[key]
    return data
