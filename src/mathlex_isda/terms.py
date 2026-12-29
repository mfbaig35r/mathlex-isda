"""The term list: each term's name, what its record value looks like, and how
the agreement's words become that value.

A term has **readings**. A reading is one way the agreement may word the term:
a pattern the found words must match in full, and for each part of the value a
**conversion**, written in the kernel's derivation language. The conversion
runs inside the kernel on the words quoted from the agreement, so the kit never
decides what a quote means.

Every list of wordings is closed and lives here, once. The pattern that accepts
a wording and the conversion that reads it are built from the same list. Words
no reading accepts are reported as Not read, never sent to the kernel
(docs/REQUIREMENTS.md, section 3, rule 7). Each lookup still ends in a value no
record can hold, so if the two ever disagreed the result would be a Mismatch,
never a false Match.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

type Json = dict[str, Json] | list[Json] | str | int | bool | None

QUOTE: Json = {"quote": True}
KIND = "finance.isda.value"
NO_READING = "no reading"

CSA_1994 = "csa-1994-ny"
CSA_2016_VM = "csa-2016-vm-ny"
# The English law annexes transfer title. Their elections are the same terms.
CSA_1995_EN = "csa-1995-en"
CSA_2016_VM_EN = "csa-2016-vm-en"
NEW_YORK_FORMS = (CSA_1994, CSA_2016_VM)
ENGLISH_FORMS = (CSA_1995_EN, CSA_2016_VM_EN)
FORMS = (*NEW_YORK_FORMS, *ENGLISH_FORMS)
# The forms that have a Threshold. The variation margin forms have none.
WITH_THRESHOLD = (CSA_1994, CSA_1995_EN)

PARTIES = {"party_a": "Party A", "party_b": "Party B"}
FLAGS = re.IGNORECASE | re.ASCII
# A space inside a wording. The patterns are ASCII, where \\s leaves out the
# no-break space that agreements use freely.
SP = "[\\s\u00a0]"


def operation(name: str, *arguments: Json, **options: Json) -> Json:
    """One call of a kernel operation, such as ``core.integer``."""
    call: dict[str, Json] = {"op": f"core.{name}", "args": list(arguments)}
    if options:
        call["opts"] = options
    return call


def text(value: str) -> Json:
    return {"text": value}


def lookup(table: dict[str, str]) -> Json:
    """The quote, lower-cased, looked up in a closed table. The kernel has no
    lookup operation, so this is nested ``core.if``, ending in a value that
    cannot match."""
    lowered = operation("lower", QUOTE)
    expression = text(NO_READING)
    for wording, value in reversed(table.items()):
        expression = operation(
            "if", operation("eq", lowered, text(wording)), text(value), expression
        )
    return expression


def one_of(table: dict[str, str]) -> str:
    """A pattern matching exactly the wordings of a table, spaces loosened."""
    longest_first = sorted(table, key=len, reverse=True)
    return "|".join(re.escape(w).replace(r"\ ", SP + "+") for w in longest_first)


# --------------------------------------------------------------------------
# The closed lists
# --------------------------------------------------------------------------

MONTHS = {
    name: str(number)
    for number, names in enumerate(
        (
            ("january", "jan", "jan."),
            ("february", "feb", "feb."),
            ("march", "mar", "mar."),
            ("april", "apr", "apr."),
            ("may",),
            ("june", "jun", "jun."),
            ("july", "jul", "jul."),
            ("august", "aug", "aug."),
            ("september", "sep", "sep.", "sept", "sept."),
            ("october", "oct", "oct."),
            ("november", "nov", "nov."),
            ("december", "dec", "dec."),
        ),
        start=1,
    )
    for name in names
}
MERIDIEMS = {
    "a.m.": "am",
    "a.m": "am",
    "am.": "am",
    "am": "am",
    "p.m.": "pm",
    "p.m": "pm",
    "pm.": "pm",
    "pm": "pm",
}
NOONS = {"12 noon": "12:00", "12:00 noon": "12:00", "noon": "12:00"}
CURRENCIES = {
    "united states dollars": "USD",
    "united states dollar": "USD",
    "u.s. dollars": "USD",
    "us dollars": "USD",
    "usd": "USD",
    "euro": "EUR",
    "euros": "EUR",
    "eur": "EUR",
    "pounds sterling": "GBP",
    "sterling": "GBP",
    "great british pounds": "GBP",
    "gbp": "GBP",
    "japanese yen": "JPY",
    "yen": "JPY",
    "jpy": "JPY",
    "swiss francs": "CHF",
    "chf": "CHF",
    "canadian dollars": "CAD",
    "cad": "CAD",
    "australian dollars": "AUD",
    "aud": "AUD",
}
# Business centre codes as the Common Domain Model writes them.
CITIES = {
    "new york": "USNY",
    "new york city": "USNY",
    "chicago": "USCH",
    "london": "GBLO",
    "tokyo": "JPTO",
    "paris": "FRPA",
    "frankfurt": "DEFR",
    "zurich": "CHZU",
    "hong kong": "HKHK",
    "singapore": "SGSI",
    "sydney": "AUSY",
    "toronto": "CATO",
    "brussels": "BEBR",
    "madrid": "ESMA",
    "athens": "GRAT",
    "bangkok": "THBA",
    "casablanca": "MACA",
}
LAWS = {"new york law": "USNY", "english law": "GBEN"}
DIRECTIONS = {"up": "Up", "down": "Down"}
# The currency written before an amount. In a New York law form a bare dollar
# sign is United States dollars. The euro sign is left out: the kernel's
# lower-casing does not reach it, so it has no conversion.
AMOUNT_CURRENCIES = {
    "$": "USD",
    "usd": "USD",
    "usd$": "USD",
    "us$": "USD",
    "us $": "USD",
    "u.s.$": "USD",
    "u.s. $": "USD",
    "eur": "EUR",
    "euro": "EUR",
    "euros": "EUR",
    "gbp": "GBP",
    "\u00a3": "GBP",
    "jpy": "JPY",
    "chf": "CHF",
}
# In an English law form a bare dollar sign does not say whose dollar it is:
# such an annex is as likely to be in another currency as in United States
# dollars. So there the sign alone has no reading, and is reported Not read.
BARE_DOLLAR = "$"
ENGLISH_AMOUNT_CURRENCIES = {
    wording: code
    for wording, code in AMOUNT_CURRENCIES.items()
    if wording != BARE_DOLLAR
}
ZEROS = {"zero": "0", "nil": "0"}
INFINITIES = {"infinity": "infinity", "infinite": "infinity", "unlimited": "infinity"}
ZERO_PROVISOS = {
    f"{verb} {does} zero": "true"
    for verb in ("shall", "will")
    for does in ("mean", "be", "equal", "be deemed to be")
} | {"is zero": "true", "zero if": "true"}
# What can take an amount to zero: a default, a termination, or a fall in
# credit standing. A closed list. A clause that takes an amount to zero for
# another reason, such as the passing of a date, has no reading.
TRIGGERS = (
    "event of default",
    "termination event",
    "defaulting party",
    "affected party",
    "specified condition",
    "credit event upon merger",
    "ratings event",
    "downgrade",
    "collateral event",
    "collateralization event",
)
# A fall in credit standing that an annex states in the negative. These are
# triggers whole, and the only negative words a condition may hold.
NEGATIVE_TRIGGERS = (
    r"does\s+not\s+have\s+a\s+credit\s+rating",
    r"no\s+relevant\s+entity\s+has",
    r"credit\s+rating\s+(?:falls|drops|is|has\s+fallen)\s+below",
)
# Words that open a condition under which something is so.
WHEN = (
    r"if|where|when|whenever|while|upon|following|(?:for\s+)?so\s+long\s+as|"
    r"at\s+any\s+time(?:\s+(?:when|that))?|in\s+the\s+event(?:\s+that|\s+of)?"
)
# Words that turn a condition round, or make an exception of it. None may
# stand between the word that opens a condition and the amount's fall to
# zero: "if no Event of Default has occurred", "has not occurred", "until".
NEGATION = (
    r"\b(?:no|not|never|neither|nor|unless|except|without|until|otherwise|absent|"
    r"before|fails?|failed|ceases?|ceased)\b|\bother\s+than\b|\bprior\s+to\b|\bsave\s+(?:that|for|if)\b"
)
# The amounts an annex defines. A proviso is about the one named last before
# the words "shall be zero".
AMOUNT_NAMES = (
    "minimum transfer amount",
    "threshold",
    "independent amount",
    "delivery amount",
    "return amount",
    "credit support amount",
)
# How many decimals a scaled amount may have and still be a whole amount.
SCALES = {"thousand": (1_000, 3), "million": (1_000_000, 6), "billion": (10**9, 9)}

# The currency that may stand before an amount: one from the closed list, as
# a whole word. The amount's own reading is its number; the currency is a
# term of its own, read from the same list.
# A plain text filing can break its line between a currency and its number.
DOLLARS = rf"(?:{one_of(AMOUNT_CURRENCIES)})(?![A-Za-z]){SP}*"
BLANK = "[.\u2026_\\s\u00a0]*"


# --------------------------------------------------------------------------
# Readings
# --------------------------------------------------------------------------


def same(value: str) -> str:
    return value


@dataclass(frozen=True)
class Part:
    """One claim of a reading: the words to quote, how the kernel converts
    them, and what the record holds for it."""

    name: str
    group: str
    conversion: Json | None
    of_record: Callable[[str], str] = same
    # Compare without regard to capitals, as for a name set in capitals.
    fold_case: bool = False

    def claim_id(self, term_id: str) -> str:
        return f"{term_id}.{self.name}" if self.name else term_id


@dataclass(frozen=True)
class Reading:
    """One way an agreement may word a term. With no parts, the wording is a
    blank: the agreement sets no value for the term."""

    wording: re.Pattern[str]
    parts: tuple[Part, ...]
    whole: Callable[[dict[str, str]], str] | None = None

    def value(self, parts: dict[str, str]) -> str:
        """A record value put together from the values of this reading's
        parts, by name: the reverse of each part's ``of_record``."""
        return self.whole(parts) if self.whole else parts[""]

    def spans(self, words: str) -> dict[str, tuple[int, int]] | None:
        """Where each part's words sit, if this reading accepts the words."""
        match = self.wording.fullmatch(words)
        if match is None:
            return None
        return {part.group: match.span(part.group) for part in self.parts}


def reading(
    pattern: str, *parts: Part, whole: Callable[[dict[str, str]], str] | None = None
) -> Reading:
    return Reading(re.compile(pattern, FLAGS), parts, whole)


def whole() -> Json:
    """A whole number: "100,000" and "100,000.00" are both 100000."""
    return operation("integer", QUOTE)


def scaled(factor: int) -> Json:
    """ "3 million" and "3.5 million": the number times its scale, whole."""
    number = operation("number", QUOTE)
    return operation("integer", operation("mul", number, {"number": str(factor)}))


AMOUNT_READINGS = (
    reading(
        rf"(?:{DOLLARS})?(?P<q>(?:\d{{1,3}}(?:,\d{{3}})+|\d+)(?:\.0+)?)",
        Part("", "q", whole()),
    ),
    *(
        reading(
            rf"(?:{DOLLARS})?(?P<q>(?:\d{{1,3}}(?:,\d{{3}})+|\d+)(?:\.\d{{1,{places}}})?){SP}?{word}",
            Part("", "q", scaled(factor)),
        )
        for word, (factor, places) in SCALES.items()
    ),
    reading(rf"(?:{DOLLARS})?(?P<q>{one_of(ZEROS)})", Part("", "q", lookup(ZEROS))),
)
INFINITY_READING = reading(
    rf"(?P<q>{one_of(INFINITIES)})", Part("", "q", lookup(INFINITIES))
)
BLANK_AMOUNT = reading(rf"(?:{DOLLARS})?{BLANK}")
BLANK_WORDS = reading(BLANK)


def _clock(record: str) -> tuple[int, int]:
    hour, minute = record.split(":")[:2]
    return int(hour), int(minute)


TIME_READINGS = (
    reading(
        rf"(?P<hour>0?[1-9]|1[0-2])[:.](?P<minute>[0-5]\d){SP}?"
        rf"(?P<meridiem>{one_of(MERIDIEMS)})",
        Part("hour", "hour", whole(), lambda r: str(_clock(r)[0] % 12 or 12)),
        Part("minute", "minute", whole(), lambda r: str(_clock(r)[1])),
        Part(
            "meridiem",
            "meridiem",
            lookup(MERIDIEMS),
            lambda r: "am" if _clock(r)[0] < 12 else "pm",
        ),
        whole=lambda p: (
            f"{int(p['hour']) % 12 + (12 if p['meridiem'] == 'pm' else 0):02}"
            f":{int(p['minute']):02}"
        ),
    ),
    # Without a.m. or p.m., only hours that cannot be misread: 13 to 23, and
    # 00 to 09 written with two digits.
    reading(
        r"(?P<hour>0\d|1[3-9]|2[0-3]):(?P<minute>[0-5]\d)",
        Part("hour24", "hour", whole(), lambda r: str(_clock(r)[0])),
        Part("minute", "minute", whole(), lambda r: str(_clock(r)[1])),
        whole=lambda p: f"{int(p['hour24']):02}:{int(p['minute']):02}",
    ),
    reading(rf"(?P<q>{one_of(NOONS)})", Part("", "q", lookup(NOONS))),
    BLANK_WORDS,
)

_MONTH = rf"(?P<month>{one_of(MONTHS)})"
_DAY = r"(?P<day>0?[1-9]|[12]\d|3[01])(?:st|nd|rd|th)?"
_YEAR = r"(?P<year>\d{4})"
_DATE_PARTS = (
    Part("year", "year", None, lambda r: r[0:4]),
    Part("month", "month", lookup(MONTHS), lambda r: str(int(r[5:7]))),
    Part("day", "day", whole(), lambda r: str(int(r[8:10]))),
)


def _iso(parts: dict[str, str]) -> str:
    return f"{parts['year']}-{int(parts['month']):02}-{int(parts['day']):02}"


DATE_READINGS = (
    reading(rf"{_MONTH}{SP}+{_DAY},?{SP}+{_YEAR}", *_DATE_PARTS, whole=_iso),
    reading(
        rf"{_DAY}(?:{SP}+day{SP}+of)?{SP}+{_MONTH},?{SP}+{_YEAR}",
        *_DATE_PARTS,
        whole=_iso,
    ),
    BLANK_WORDS,
)


def looked_up(table: dict[str, str]) -> tuple[Reading, ...]:
    return (
        reading(rf"(?P<q>{one_of(table)})", Part("", "q", lookup(table))),
        BLANK_WORDS,
    )


NAME_READINGS = (
    reading(r"(?s:(?P<q>\S(?:.*\S)?))", Part("", "q", None, fold_case=True)),
)


def phrases(names: tuple[str, ...]) -> str:
    return "|".join(re.escape(name).replace(r"\ ", SP + "+") for name in names)


def zero_on_an_event() -> str:
    """The shapes in which a clause takes an amount to zero on an event, as a
    pattern that looks ahead over the clause.

    That a trigger is named somewhere in the clause is not enough. "If no
    Event of Default has occurred, the amount shall be zero" names one and
    means the opposite. A clause is read only in one of these shapes, with no
    word of negation or exception inside it:

        if EVENT ..., the amount shall be zero       the condition, then zero
        zero if EVENT ...                            zero, then the condition
        unless EVENT ..., in which case ... zero     an exception that is zero

    "If" stands for any word that opens a condition. EVENT is a trigger from
    the closed list, or a fall in credit standing stated in the negative,
    such as "does not have a Credit Rating". Anything else has no reading:
    "unless EVENT, the amount shall be zero", "other than if EVENT", "until
    EVENT". The kit says so; it does not decide what such a clause means."""
    zero = one_of(ZERO_PROVISOS)
    event = rf"(?:{phrases(TRIGGERS)}|{'|'.join(NEGATIVE_TRIGGERS)})"
    plain = rf"(?:(?!{NEGATION}).)"
    # The plain words of a condition, which may hold a negative trigger whole.
    words = rf"(?:{'|'.join(NEGATIVE_TRIGGERS)}|{plain})"
    then_zero = rf"\b(?:{WHEN})\b{words}{{0,250}}?{event}{words}{{0,400}}?(?:{zero})"
    # "zero if" is itself one of the phrases, so the word alone opens this.
    zero_then = rf"\bzero\s+(?:{WHEN})\b{words}{{0,250}}?{event}"
    excepted = (
        rf"\bunless\b{words}{{0,250}}?{event}{words}{{0,250}}?"
        rf"(?:in\s+which\s+case|then)\b{words}{{0,150}}?(?:{zero})"
    )
    # A condition that an exception opens is no condition to rely on: "other
    # than if", "except where", "not if".
    excluded = rf"(?:other\s+than|except|save|unless|not|nor)\s+(?:{WHEN})\b"
    return rf"(?=(?:(?!{excluded}).)*?(?:{then_zero}|{zero_then}|{excepted}))"


def flag_readings(amount: str) -> tuple[Reading, ...]:
    """How a clause may say that an amount falls to zero on an event.

    The words found are the whole clause. A reading accepts it only when the
    clause has one of the shapes of ``zero_on_an_event``, and the amount it
    takes to zero is this one: the amount named last before "shall be zero",
    or none named at all, as in "it shall be zero". The kernel is shown the
    words "shall be zero"; that the clause is about this amount and such an
    event is the kit's reading of the clause, which the report shows in full.

    With no clause the words are empty, and the agreement states nothing."""
    zero = one_of(ZERO_PROVISOS)
    clause = (
        rf"(?s){zero_on_an_event()}"
        rf"(?:.*(?:{phrases((amount.lower(),))}))?"
        rf"(?:(?!{phrases(AMOUNT_NAMES)}).)*?(?P<q>{zero}).*"
    )
    return (reading(clause, Part("", "q", lookup(ZERO_PROVISOS))), BLANK_WORDS)


# --------------------------------------------------------------------------
# Terms
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Term:
    """One term the kit checks."""

    id: str
    readings: tuple[Reading, ...]
    shape: re.Pattern[str]
    looks_like: str
    forms: tuple[str, ...] = FORMS
    # Where a form reads the term from a different list of wordings.
    on_form: tuple[tuple[str, tuple[Reading, ...]], ...] = ()

    def readings_on(self, form: str) -> tuple[Reading, ...]:
        """The readings this term has on a form."""
        return dict(self.on_form).get(form, self.readings)

    def claim_ids(self) -> list[str]:
        ids = {
            part.claim_id(self.id) for option in self.readings for part in option.parts
        }
        return sorted(ids)


def _term(
    term_id: str,
    readings: tuple[Reading, ...],
    shape: str,
    looks_like: str,
    forms: tuple[str, ...] = FORMS,
    on_form: tuple[tuple[str, tuple[Reading, ...]], ...] = (),
) -> Term:
    return Term(term_id, readings, re.compile(shape), looks_like, forms, on_form)


def _currency_term(term_id: str, forms: tuple[str, ...] = FORMS) -> Term:
    """The currency written before an amount, as each form reads it."""
    english = looked_up(ENGLISH_AMOUNT_CURRENCIES)
    return _term(
        term_id,
        looked_up(AMOUNT_CURRENCIES),
        *CURRENCY_SHAPE,
        forms=forms,
        on_form=tuple((form, english) for form in ENGLISH_FORMS if form in forms),
    )


AMOUNT_SHAPE = (r"0|[1-9]\d*", "a whole amount, such as 250000")
THRESHOLD_SHAPE = (
    r"0|[1-9]\d*|infinity|ratings_table|other",
    "a whole amount, infinity, ratings_table or other",
)
TIME_SHAPE = (r"(?:[01]\d|2[0-3]):[0-5]\d", "a time, such as 13:00")
DATE_SHAPE = (r"\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])", "a date: YYYY-MM-DD")
CODE_SHAPE = (r"[A-Z]{4}", "a four-letter code, such as USNY")
FLAG_SHAPE = (r"true|false", "true or false")
CURRENCY_SHAPE = (r"[A-Z]{3}", "a currency code, such as USD")
NAME_SHAPE = (r"[^\x00-\x1f\x7f]*[^\x00-\x20\x7f][^\x00-\x1f\x7f]*", "a name")


def _terms() -> list[Term]:
    terms = [
        _term("annex_date", DATE_READINGS, *DATE_SHAPE),
        _term("master_date", DATE_READINGS, *DATE_SHAPE),
        _term("governing_law", looked_up(LAWS), *CODE_SHAPE),
        _term("base_currency", looked_up(CURRENCIES), *CURRENCY_SHAPE),
        _term(
            "rounding.delivery.amount", (*AMOUNT_READINGS, BLANK_AMOUNT), *AMOUNT_SHAPE
        ),
        _term(
            "rounding.delivery.direction",
            looked_up(DIRECTIONS),
            r"Up|Down",
            "Up or Down",
        ),
        _term(
            "rounding.return.amount", (*AMOUNT_READINGS, BLANK_AMOUNT), *AMOUNT_SHAPE
        ),
        _term(
            "rounding.return.direction", looked_up(DIRECTIONS), r"Up|Down", "Up or Down"
        ),
        _currency_term("rounding.delivery.currency"),
        _currency_term("rounding.return.currency"),
        _term("resolution_time", TIME_READINGS, *TIME_SHAPE),
        _term("resolution_time.city", looked_up(CITIES), *CODE_SHAPE),
    ]
    for party in PARTIES:
        terms += [
            _term(party, NAME_READINGS, *NAME_SHAPE),
            _term(
                f"threshold.{party}",
                (*AMOUNT_READINGS, INFINITY_READING, BLANK_AMOUNT),
                *THRESHOLD_SHAPE,
                forms=WITH_THRESHOLD,
            ),
            _term(
                f"threshold.{party}.zero_on_event",
                flag_readings("Threshold"),
                *FLAG_SHAPE,
                forms=WITH_THRESHOLD,
            ),
            _currency_term(f"threshold.{party}.currency", WITH_THRESHOLD),
            _term(f"mta.{party}", (*AMOUNT_READINGS, BLANK_AMOUNT), *AMOUNT_SHAPE),
            _currency_term(f"mta.{party}.currency"),
            _term(
                f"mta.{party}.zero_on_event",
                flag_readings("Minimum Transfer Amount"),
                *FLAG_SHAPE,
            ),
            _term(f"notification_time.{party}", TIME_READINGS, *TIME_SHAPE),
            _term(f"notification_time.{party}.city", looked_up(CITIES), *CODE_SHAPE),
        ]
    return terms


TERMS: dict[str, Term] = {term.id: term for term in _terms()}


def definition(form: str) -> dict[str, Json]:
    """A form's document type as the rule package defines it: every claim a
    record of that form may carry."""
    claims = {
        claim_id: {"kind": KIND}
        for term in TERMS.values()
        if form in term.forms
        for claim_id in term.claim_ids()
    }
    return {"claims": dict(sorted(claims.items())), "rules": []}
