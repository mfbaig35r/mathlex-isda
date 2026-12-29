"""The default finder: fixed patterns over the agreement's own words.

A pattern locates the words that state a term and nothing more. Whether those
words can be read, and what they mean, is for the term's readings and then the
kernel. So a pattern is generous about what follows a label: words it cannot
classify are still returned, and are reported as Not read.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator

from mathlex_isda.find import Flat, Found, name_end
from mathlex_isda.find import body as body_of
from mathlex_isda.find import headings as headings_of
from mathlex_isda.read import Agreement
from mathlex_isda.terms import BLANK as NO_VALUE
from mathlex_isda.terms import PARTIES, ZERO_PROVISOS, one_of

OPEN = "[\u201c\"\u2018']?"
CLOSE = "[\u201d\"\u2019']?"
# A currency before an amount, as a whole word: "EURO" is not "EUR" and an "O".
MONEY = (
    r"(?:USD\$?|EUROS?|EUR|GBP|JPY|CHF|U\.S\.\s?\$|US\s?\$|\$|\u20ac|\u00a3)"
    r"(?![A-Za-z])\s*"
)
BLANK = r"[.\u2026_]{3,}[.\u2026_ ]*"
# A number, with any scale words. Not one that runs into a page footer, which a
# PDF's text can put straight after a line that ends in a currency.
NUMBER = (
    r"\d(?:[\d,]*\d)?(?:\.\d+)?(?![\d,]*\d)(?!\s+ISDA\s?\u00ae)"
    r"(?:\s(?:thousand|million|billion))*"
)
AMOUNT = (
    # A currency alone is one with nothing after it, not one before a number.
    rf"(?:{MONEY})?(?:{NUMBER}|zero|nil|{BLANK})|{MONEY}(?=\s|$)(?!\s*\d)"
    r"|infinity|infinite|unlimited"
)
# Words the kit cannot classify: quoted up to the end of the clause.
PROSE = '[^\\n;.(\u201c"]{1,100}'
TIME = r"(?:12(?::00)?\s+noon|noon|\d{1,2}(?:[:.]\d{2})?\s?(?:[ap]\.?m\.?)?)"
CITY = r"[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}"
DATE = (
    r"(?:[a-z]+\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}"
    r"|\d{1,2}(?:st|nd|rd|th)?(?:\s+day\s+of)?\s+[a-z]+\.?,?\s+\d{4}"
    rf"|{BLANK})"
)
NAME = '(?:(?!\\s+and\\s)[^\\n()\u201c\u201d"\u2026_])+?'
# Between "between" and the role, a name may run over a line break.
NAME_BEFORE_ROLE = '[^()\u201c\u201d"\u2026_]{2,400}?'
CURRENCY_WORDS = r"[A-Z][A-Za-z.]*(?:\s+[A-Z][A-Za-z.]*){0,3}"

# What ends the clause a value sits in: the next lettered or numbered
# sub-paragraph, the next defined term, or the end of the passage.
NEXT_CLAUSE = '\\s*(?:\\((?:[a-z]|[ivx]+|[A-Z])\\)\\s|[\u201c"]|\\n|$)'
OTHERWISE = re.compile(
    '[^\\n\u201c"(]{0,120}?unless\\s+otherwise\\s+specified\\s+here:?[ \\t\u00a0]*'
    rf"(?P<o>.*?)(?={NEXT_CLAUSE})",
    re.IGNORECASE,
)
NOTHING_SPECIFIED = re.compile(
    rf"(?:{BLANK}|[.\s]*|not\s+specified|none(?:\s+specified)?|n/a|not\s+applicable)\.?",
    re.IGNORECASE,
)
PROVISO = re.compile(one_of(ZERO_PROVISOS), re.IGNORECASE)
# The next statement: the next defined term, or a lettered or numbered
# sub-paragraph that opens after a sentence or a line. A list inside one
# sentence, "zero if (i) ... or (ii) ...", does not end the statement.
NEXT_STATEMENT = re.compile(
    r"\smeans\s|(?:(?<=[.;:])\s+|\n\s*)\((?:[A-Za-z]|[ivx]+)\)\s"
)
# A full form defines each term by pointing at the elections paragraph: "the
# amount specified as such for that party in Paragraph 13". That is not a value.
# Words that may follow a party's name before its value.
WHEN = (
    r"(?:\s+(?:and|on|at)\s+any\s+(?:Valuation\s+Date|time|date\s+of\s+determination)"
    r"|\s+at\s+any\s+time)?"
)
DEFERS = re.compile(
    r"the\s+amount\s+specified|(?:has\s+)?the\s+meaning\s+specified", re.I
)
PROVISO_WINDOW = 500
SAME_STATEMENT = 500


def words(phrase: str) -> str:
    """A phrase as a pattern, with any whitespace between its words."""
    return r"\s+".join(re.escape(word) for word in phrase.split())


def compiled(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


def label(name: str) -> str:
    """A defined term followed by "means", as an elections paragraph writes it."""
    return rf"{OPEN}{words(name)}{CLOSE}:?\s+(?:shall\s+mean|means):?,?"


# --------------------------------------------------------------------------
# Statements: a label and the words after it
# --------------------------------------------------------------------------


QUOTED = "[\u201c\"\u2018']"
UNQUOTED = "[\u201d\"\u2019']"
ALIAS = r"(?P<alias>[A-Z][A-Za-z]*(?:\s[A-Z][A-Za-z]*){0,2})"
OR = r"\s*(?:,|/|;|\bor\b|\band\b)\s*(?:the\s+)?"
# Words that may open the brackets: "(hereinafter referred to as "Party A" ...".
LEAD_IN = '[^()\u201c\u201d"]{0,40}?'


# A role given to one party alone, as an amended Paragraph 1(b) does: "all
# references in this Annex to the "Secured Party" ... will be to Party A
# exclusively". Only these roles, and only in these words.
ROLES = ("Secured Party", "Pledgor", "Transferee", "Transferor")
SOLE_ROLE = re.compile(
    rf"references\s+in\s+this\s+Annex\s+to\s+the\s+{QUOTED}"
    rf"(?P<alias>{'|'.join(words(role) for role in ROLES)})\s*{UNQUOTED}"
    r"(?:(?!either\s+party|references\s+in\s+this\s+Annex\s+to)[^;]){0,400}?"
    r"(?:will|shall)\s+be\s+to\s+(?P<party>Party\s+[AB])\s+(?:exclusively|only)\b",
    re.IGNORECASE,
)


def aliases(agreement: Agreement) -> dict[str, set[str]]:
    """Other names the agreement gives each party. In the heading, a name in
    the same brackets as the role, such as ("Party A" or the "Bank"). In the
    text, a role given to one party alone. A name given to both is no name."""
    heading = "\n".join(flat.text for flat in headings_of(agreement))
    found: dict[str, set[str]] = {}
    for role in PARTIES.values():
        formal = rf"{QUOTED}?{words(role)}{UNQUOTED}?"
        other = rf"{QUOTED}{ALIAS}{UNQUOTED}"
        orders = (rf"{formal}{OR}{other}", rf"{other}{OR}{formal}")
        found[role] = {
            match.group("alias")
            for order in orders
            for match in re.finditer(rf"\({LEAD_IN}{order}\s*\)", heading)
        } - set(PARTIES.values())
    for match in SOLE_ROLE.finditer(body_of(agreement).text):
        role = " ".join(match.group("party").split()).title()
        found[role].add(" ".join(match.group("alias").split()))
    shared = found["Party A"] & found["Party B"]
    return {role: names - shared for role, names in found.items()}


def called(agreement: Agreement) -> dict[str, str]:
    """A pattern for each party's names: "Party A" and its other names."""
    return {
        # A whole word: "Defaulting Party at the time" does not name Party A.
        role: rf"(?:the\s+)?(?:{'|'.join(words(n) for n in [role, *sorted(names)])})\b"
        for role, names in aliases(agreement).items()
    }


def statements(
    agreement: Agreement, flat: Flat, name: str, party: str, value: str
) -> list[re.Match[str]]:
    """Where a per-party term is stated: for this party alone, for both at
    once, or for neither by name. The first way that is used wins."""
    names = called(agreement)
    respect = r"(?:with\s+respect\s+to|in\s+respect\s+of|for)"
    both = rf"(?:each\s+of\s+)?{names['Party A']},?\s+and\s+{names['Party B']}"
    another = rf"(?:{names['Party A']}|{names['Party B']})"
    one = rf"{names[party]}(?!,?\s+and\s+{another}){WHEN}"
    # Inside one statement: not past the next sub-paragraph or defined term.
    within = rf"(?:(?!\s\([A-Z]\)|\smeans\b)[\s\S]){{0,{SAME_STATEMENT}}}?"
    is_ = r"(?:(?:shall\s+be|is)\s+)?"
    everyone = rf"(?:{both}|each\s+party|both\s+parties|either\s+party|a\s+party)"
    ways = (
        rf"{label(name)}\s+{respect}\s+{one}:?,?\s*{is_}",
        rf"{label(name)}\s+{respect}\s+{everyone}:?,?\s*{is_}",
        rf"{label(name)}{within}\b{respect}\s+{one}:?,?\s*{is_}",
        rf"{label(name)}(?!,?\s+{respect})\s*(?=\S)",
    )
    for way in ways:
        found = [
            match
            for match in compiled(rf"{way}(?P<v>{value})").finditer(flat.text)
            if not DEFERS.match(match.group("v"))
        ]
        if found:
            return found
    return []


# The number of an item in a list, "1.   infinity, unless ...". It is not an
# amount, though it is a number straight after the label.
LIST_NUMBER = r"\d{1,2}\.[ \t\u00a0]+(?=[A-Za-z(\u201c\"])"


def amount_statements(
    agreement: Agreement, flat: Flat, name: str, party: str
) -> list[re.Match[str]]:
    # An amount "if" or "unless" something is a condition, not an amount: it
    # is quoted as words. A list may open the words: "(a) the amount set
    # forth ...", or "1. infinity, unless ...".
    return statements(
        agreement,
        flat,
        name,
        party,
        rf"(?!{LIST_NUMBER})(?:{AMOUNT})(?!\s+(?:if|unless)\b)"
        rf"|(?:\([a-z]\)\s|{LIST_NUMBER})?{PROSE}",
    )


def otherwise(flat: Flat, end: int) -> tuple[int, int] | None:
    """A form states a default "unless otherwise specified here". The span of
    what is specified there, or None when nothing is."""
    match = OTHERWISE.match(flat.text, end)
    if match is None or NOTHING_SPECIFIED.fullmatch(match.group("o")):
        return None
    return match.span("o")


def trimmed(flat: Flat, start: int, end: int) -> Found | None:
    """The span without the spaces around it, as a place in one passage."""
    text = flat.text[start:end]
    start += len(text) - len(text.lstrip())
    end -= len(text) - len(text.rstrip())
    return flat.found(start, max(start, end))


# --------------------------------------------------------------------------
# One finder per kind of term
# --------------------------------------------------------------------------

type Find = Callable[[Agreement], Iterator[Found | None]]


def amount(name: str, party: str) -> Find:
    def find(agreement: Agreement) -> Iterator[Found | None]:
        flat = body_of(agreement)
        for match in amount_statements(agreement, flat, name, party):
            yield trimmed(flat, *match.span("v"))

    return find


# A proviso about whichever party an event happens to: "with respect to a
# party, the amount for that party shall be zero". It covers both parties,
# wherever it is written. "Such party" alone points back at the party just
# named, so it does not.
ANY_PARTY = re.compile(r"\b(?:a|any|either|each)\s+party\b", re.IGNORECASE)


SENTENCE_END = re.compile(r"[.;](?=\s|$)")
CLAUSE_LENGTH = 700


def clause_around(
    flat: Flat, phrase: re.Match[str], low: int, high: int
) -> tuple[int, int]:
    """The clause a phrase sits in: back to the sentence before it and on to
    the end of its own, within one passage and within the limits given."""
    text = flat.text
    first, last = flat.passage_span(phrase.start())
    low = max(low, phrase.start() - CLAUSE_LENGTH, first)
    high = min(high, phrase.end() + CLAUSE_LENGTH, last)
    before = [end.end() for end in SENTENCE_END.finditer(text, low, phrase.start())]
    start = before[-1] if before else low
    after = SENTENCE_END.search(text, phrase.end(), high)
    end = after.start() if after else high
    while start < end and text[start] in " \t\u00a0,:":
        start += 1
    return start, end


CURRENCY_TOKEN = re.compile(MONEY.removesuffix(r"\s*"), re.IGNORECASE)


NOTHING_WRITTEN = re.compile(NO_VALUE)


def currency_of(amount_finder: Find) -> Find:
    """The currency written before an amount. Where the amount has none, the
    empty place before it: the agreement states no currency there. The same
    where the amount is a blank: a dollar sign printed before a row of dots
    is part of the form, not the currency of an amount the parties agreed."""

    def find(agreement: Agreement) -> Iterator[Found | None]:
        for found in amount_finder(agreement):
            if found is None:
                continue
            text = agreement.passages[found.passage].text
            token = CURRENCY_TOKEN.match(text, found.start, found.end)
            blank = token and NOTHING_WRITTEN.fullmatch(text, token.end(), found.end)
            end = token.end() if token and not blank else found.start
            yield Found(found.passage, found.start, end)

    return find


def zero_clauses(
    agreement: Agreement, flat: Flat, name: str, party: str
) -> Iterator[tuple[int, tuple[int, int] | None]]:
    """For each of a party's amounts: where it ends, and the clause in or
    after it, before the next statement, that takes an amount to zero."""
    text = flat.text
    for match in amount_statements(agreement, flat, name, party):
        start, end = match.span("v")
        stop = NEXT_STATEMENT.search(text, end, end + PROVISO_WINDOW)
        limit = stop.start() if stop else min(len(text), end + PROVISO_WINDOW)
        phrase = PROVISO.search(text, start, limit)
        if phrase is None:
            yield end, None
        else:
            # A clause that begins inside the value, "zero if ...", starts there.
            low = start if phrase.start() < end else end
            yield end, clause_around(flat, phrase, low, limit)


def zero_proviso(name: str, party: str) -> Find:
    """The clause that takes this party's amount to zero: after its amount and
    before the next statement, or after the other party's amount when the
    clause is about any party. A clause that names only the other party is
    not this party's. Where there is none, the empty place after this party's
    amount: the agreement states nothing."""
    other = next(role for role in PARTIES.values() if role != party)

    def find(agreement: Agreement) -> Iterator[Found | None]:
        flat = body_of(agreement)
        names = called(agreement)

        def about_this_party(span: tuple[int, int]) -> bool:
            clause = flat.text[slice(*span)]
            named = {
                role
                for role in PARTIES.values()
                if re.search(names[role], clause, re.I)
            }
            return not named or party in named

        def about_any_party(span: tuple[int, int]) -> bool:
            return ANY_PARTY.search(flat.text[slice(*span)]) is not None

        for_any_party = [
            flat.found(*span)
            for _, span in zero_clauses(agreement, flat, name, other)
            if span is not None and about_any_party(span) and about_this_party(span)
        ]
        for end, span in zero_clauses(agreement, flat, name, party):
            if span is not None and about_this_party(span):
                yield flat.found(*span)
            elif for_any_party:
                yield from for_any_party
            else:
                yield flat.found(end, end)

    return find


ROUNDED = r"(?:will|shall)\s+be\s+rounded"
# "to the nearest integral multiple of $10,000", or "to the nearest $10,000".
MULTIPLE = r"to\s+the\s+nearest(?:\s+(?:integral\s+)?(?:multiple|amount)\s+of)?"
RESPECTIVELY = r"(?:,?\s+respectively,?)?"


def _amount_named(which: str) -> str:
    return rf"{words(which)}s?(?:\s+\(VM(?:/IA)?\))?"


# "The Delivery Amount and the Return Amount will be rounded up and down ...",
# or "the Delivery Amount will be rounded up and the Return Amount will be
# rounded down ...": one amount for both.
ROUNDING_TOGETHER = (
    compiled(
        rf"{_amount_named('Delivery Amount')}\s+and\s+(?:the\s+)?"
        rf"{_amount_named('Return Amount')}\s+{ROUNDED}\s+(?P<delivery>up|down)\s+and\s+"
        rf"(?P<return>up|down){RESPECTIVELY}\s+{MULTIPLE}\s+(?P<v>{AMOUNT})"
    ),
    compiled(
        rf"{_amount_named('Delivery Amount')}\s+{ROUNDED}\s+(?P<delivery>up|down)\s+and\s+"
        rf"(?:the\s+)?{_amount_named('Return Amount')}\s+{ROUNDED}\s+(?P<return>up|down)"
        rf"{RESPECTIVELY}\s+{MULTIPLE}\s+(?P<v>{AMOUNT})"
    ),
    # Both the same way: "... will be rounded down to the nearest ...".
    compiled(
        rf"{_amount_named('Delivery Amount')}\s+and\s+(?:the\s+)?"
        rf"{_amount_named('Return Amount')}\s+{ROUNDED}\s+(?P<both>up|down)\s+"
        rf"{MULTIPLE}\s+(?P<v>{AMOUNT})"
    ),
)


def rounding(which: str, group: str) -> Find:
    """Rounding is stated for both amounts in one sentence, or in one each."""
    alone = compiled(
        rf"{_amount_named(which)}\s+{ROUNDED}\s+(?P<direction>up|down)\s+"
        rf"{MULTIPLE}\s+(?P<v>{AMOUNT})"
    )
    together_group = {"direction": which.split(maxsplit=1)[0].lower(), "v": "v"}[group]

    def find(agreement: Agreement) -> Iterator[Found | None]:
        flat = body_of(agreement)
        together = [
            match
            for pattern in ROUNDING_TOGETHER
            for match in pattern.finditer(flat.text)
        ]
        for match in together:
            named = together_group if together_group in match.groupdict() else "both"
            yield trimmed(flat, *match.span(named))
        if not together:
            for match in alone.finditer(flat.text):
                yield trimmed(flat, *match.span(group))

    return find


NEXT_TERM = re.compile(
    '[\u201c"][A-Z][^\u201d"\\n]{1,60}[\u201d"]:?\\s+(?:means|has)\\b'
)
CLAUSE = 800


def time(name: str, group: str) -> Find:
    """A time and its city. A form's default stands unless something is
    specified after it; what is specified is then the statement."""
    stated = compiled(rf"(?P<time>{TIME}),?\s+(?P<city>{CITY})(?:,\s+{CITY})?\s+time")
    after_label = compiled(rf"{label(name)}\s*")
    prose = compiled(PROSE)

    def find(agreement: Agreement) -> Iterator[Found | None]:
        flat = body_of(agreement)
        for start in after_label.finditer(flat.text):
            match = stated.match(flat.text, start.end())
            if match is None:
                # Not stated straight after the label: every time given before
                # the next defined term, or the words the kit cannot read.
                clause = NEXT_TERM.search(flat.text, start.end())
                end = min(
                    clause.start() if clause else len(flat.text), start.end() + CLAUSE
                )
                several = list(stated.finditer(flat.text, start.end(), end))
                for each in several:
                    yield trimmed(flat, *each.span(group))
                unread = prose.match(flat.text, start.end())
                if not several and unread is not None:
                    yield trimmed(flat, *unread.span())
                continue
            specified = otherwise(flat, match.end())
            if specified is None:
                yield trimmed(flat, *match.span(group))
                continue
            instead = stated.match(flat.text, specified[0])
            if instead is None:
                yield trimmed(flat, *specified)
            else:
                yield trimmed(flat, *instead.span(group))

    return find


BASE_CURRENCY = compiled(rf"{label('Base Currency')}\s*")
CURRENCY = re.compile(CURRENCY_WORDS)
ABBREVIATION = re.compile(r"\b[A-Z]\.[A-Z]\.$")


def base_currency(agreement: Agreement) -> Iterator[Found | None]:
    flat = body_of(agreement)
    for start in BASE_CURRENCY.finditer(flat.text):
        match = CURRENCY.match(flat.text, start.end())
        if match is None:
            continue
        specified = otherwise(flat, match.end())
        if specified is not None:
            yield trimmed(flat, *specified)
            continue
        begin, end = match.span()
        stated = flat.text[begin:end]
        if stated.endswith(".") and not ABBREVIATION.search(stated):
            end -= 1
        yield trimmed(flat, begin, end)


def heading(pattern: str, group: str = "v") -> Find:
    """A pattern over the heading of the agreement."""
    looked_for = compiled(pattern)

    def find(agreement: Agreement) -> Iterator[Found | None]:
        for flat in headings_of(agreement):
            for match in looked_for.finditer(flat.text):
                yield trimmed(flat, *match.span(group))

    return find


# A party's role in brackets, with or without another name beside it.
ROLE_A = rf"\([^()]{{0,40}}?\b{words('Party A')}\b[^()]{{0,40}}?\)"
ROLE_B = rf"\([^()]{{0,40}}?\b{words('Party B')}\b[^()]{{0,40}}?\)"
# "X and Y ("Party A") ("Party B")", as a PDF's two columns come out, or
# "X ("Party A") and Y ("Party B")".
# All on one line: a PDF's two columns come out as "X and Y (A) (B)".
ONE_LINE = "[ \t\u00a0]+"
NAMES_THEN_ROLES = compiled(
    rf"(?:^|\n)(?:[^\n]*?\bbetween{ONE_LINE})?(?P<party_a>{NAME}){ONE_LINE}and{ONE_LINE}"
    rf"(?P<party_b>{NAME}){ONE_LINE}{ROLE_A.replace('[^()]', '[^()\n]')}{ONE_LINE}"
    rf"{ROLE_B.replace('[^()]', '[^()\n]')}"
)
# Brackets between a name and its role that are not the role: (the "Trustee").
NOT_THE_ROLE = r"(?:\((?![^()]*Party\s+[AB])[^()]*\)\s*)?"
NAME_THEN_ROLE = compiled(
    rf"\bbetween\s+(?P<party_a>{NAME_BEFORE_ROLE})\s*{NOT_THE_ROLE}{ROLE_A},?\s+and\s+"
    rf"(?P<party_b>{NAME_BEFORE_ROLE})\s*{NOT_THE_ROLE}{ROLE_B}"
)
LEADERS = re.compile(r"\.{3}")
# A ruled line to write on. It is never a name.
RULE = re.compile(r"_{3}")

# A heading that puts each name and each role on a line of its own. A role's
# label may add the other role the party has: ("Party B" or "Secured Party").
ALSO = (
    rf"(?:\s+or\s+{QUOTED}?(?:Secured\s+Party|Pledgor|Transferee|Transferor)"
    rf"{UNQUOTED}?)?"
)
LABEL = {
    role: re.compile(
        rf"\(?\s*{QUOTED}?{words(role)}{UNQUOTED}?{ALSO}\s*\)?[,;.]?", re.I
    )
    for role in PARTIES.values()
}
# A name and its role on one line: BANK OF AMERICA, N.A. ("Party A"). The role
# is in brackets and in quotation marks, and the name holds neither.
ON_ONE_LINE = {
    role: re.compile(
        rf"(?:between\s+)?(?P<name>[^()\[\]\u201c\u201d\"\u2026_]{{2,400}}?)\s*"
        rf"\(\s*{QUOTED}{words(role)}{UNQUOTED}{ALSO}\s*\)[,;.]?(?:\s*and)?",
        re.I,
    )
    for role in PARTIES.values()
}
JOINER = re.compile(r"[.\u2026_\s]*(?:and|between)[.\u2026_\s]*", re.I)
OPENS_THE_LIST = re.compile(r"(?:.*\s)?between:?", re.I | re.S)
ASIDE = re.compile(r"\(.*\)", re.S)
NAME_LENGTH = 200
# The most lines a name and the words that describe it may take.
BLOCK_LENGTH = 6
LEADING_JOINER = re.compile(r"(?:and|between)\s+", re.I)
PLAIN_AND = re.compile(r"\s*and\s*", re.I)
# A name's place in a heading: its line, and where it starts and ends there.
Place = tuple[int, int, int]


def _is_name(text: str) -> bool:
    """A line that can open with a party's name: not a role, a joining word,
    an aside in brackets, or a fill-in line."""
    plain = not any(label.fullmatch(text) for label in LABEL.values())
    plain = plain and not JOINER.fullmatch(text)
    plain = plain and not OPENS_THE_LIST.fullmatch(text.strip())
    return (
        plain
        and not ASIDE.fullmatch(text)
        and not LEADERS.search(text)
        and not RULE.search(text)
        and re.search("[A-Za-z]", text) is not None
    )


def _name_in(
    lines: list[str], block: list[int], within: tuple[int, int] | None = None
) -> Place | None:
    """The name a block of lines opens with, or None when the block does not
    show where the name ends.

    A block is the lines between two markers, such as "between" and "and". One
    line is a name, less any words that describe the party. More than one line
    is a name only when the words after the first line's name are of that
    describing kind, from the closed list: "an unlimited company incorporated
    under the laws of England", "not in its individual capacity". A name that
    itself runs over two lines is not read, because a quote cannot cross
    lines and half a name is a wrong name."""
    if not block or len(block) > BLOCK_LENGTH:
        return None
    first = lines[block[0]]
    low, high = within or (0, len(first))
    if not _is_name(first[low:high]):
        return None
    begin = low + len(first[low:high]) - len(first[low:high].lstrip())
    joined_by = LEADING_JOINER.match(first, begin, high)
    begin = joined_by.end() if joined_by else begin
    own = first[begin:high].rstrip()
    rest = " ".join(lines[k].strip() for k in block[1:])
    words_after = f"{own} {rest}" if rest else own
    stop = name_end(words_after, 0, len(words_after))
    if stop > len(own) or not 2 <= stop <= NAME_LENGTH:
        return None
    return block[0], begin, begin + stop


def names_on_their_own_lines(flat: Flat) -> dict[str, Place]:
    """Each party's name where the heading sets names and roles on lines.
    These layouts are read, and nothing else:

        between / NAME / (role) / and / NAME / (role)        one after another
        between / NAME / and / NAME / (role) / (role)        in two columns
        NAME (role) / NAME (role)                            each on one line

    A name counts only when the lines around it show where it starts: the
    word that opens the list, the "and" between the two, or a role. Words that
    describe the party may follow the name, on its line or the next ones. A
    ruled line to sign on is left out before the lines are read."""
    kept = [
        (number, text)
        for number, (_, text) in enumerate(flat.passages)
        if not (RULE.search(text) and not re.search("[A-Za-z]", text))
    ]
    lines = [text for _, text in kept]

    def first(patterns: dict[str, re.Pattern[str]], role: str) -> int | None:
        hits = (
            k for k, line in enumerate(lines) if patterns[role].fullmatch(line.strip())
        )
        return next(hits, None)

    def opened(i: int) -> bool:
        return i >= 0 and OPENS_THE_LIST.fullmatch(lines[i].strip()) is not None

    def joined(i: int) -> bool:
        return i >= 0 and JOINER.fullmatch(lines[i]) is not None

    def marker_before(i: int, *also: int | None) -> int | None:
        """The nearest line above that shows a name starts after it."""
        for k in range(i - 1, max(-1, i - BLOCK_LENGTH - 2), -1):
            if opened(k) or joined(k) or k in also:
                return k
        return None

    roles = list(LABEL)
    at = {role: first(LABEL, role) for role in roles}
    same = {role: first(ON_ONE_LINE, role) for role in roles}
    blocks: dict[str, tuple[list[int], tuple[int, int] | None]] = {}
    for role in roles:
        line = same[role]
        if line is not None:
            match = ON_ONE_LINE[role].fullmatch(lines[line].strip())
            offset = len(lines[line]) - len(lines[line].lstrip())
            if match is not None:
                span = (offset + match.start("name"), offset + match.end("name"))
                blocks[role] = ([line], span)
    a, b = at["Party A"], at["Party B"]
    if a is not None and b == a + 1 and not blocks:
        # Two columns: both names come before both roles.
        before = [i for i in range(a) if not ASIDE.fullmatch(lines[i])]
        last_two = [i for i in before if not joined(i)][-2:]
        between = [i for i in before if last_two and last_two[0] < i < last_two[-1]]
        if (
            len(last_two) == 2
            and opened(last_two[0] - 1)
            and all(joined(i) for i in between)
        ):
            blocks = {
                "Party A": ([last_two[0]], None),
                "Party B": ([last_two[1]], None),
            }
        else:
            # A name with words that describe it, over more than one line:
            # between / NAME ... / and / NAME ... / (role) / (role).
            # The "and" is the word alone, never one among dots to fill in.
            joins = [i for i in range(a) if PLAIN_AND.fullmatch(lines[i])]
            opens = [i for i in range(joins[-1]) if opened(i)] if joins else []
            one_and = opens and not any(opens[-1] < i for i in joins[:-1])
            if one_and and opens[-1] + 1 < joins[-1] < a - 1:
                # Each party has lines of its own, so neither is the other's.
                blocks = {
                    "Party A": (list(range(opens[-1] + 1, joins[-1])), None),
                    "Party B": (list(range(joins[-1] + 1, a)), None),
                }
    elif a is not None and b is not None and a == b + 1 and not blocks:
        # Two columns with the roles the other way round. Which name is whose
        # is not shown, so neither is read.
        blocks = {}
    else:
        other = {"Party A": "Party B", "Party B": "Party A"}
        for role in roles:
            label = at[role]
            if role in blocks or label is None:
                continue
            marker = marker_before(label, at[other[role]], same[other[role]])
            if marker is not None and marker + 1 < label:
                blocks[role] = (list(range(marker + 1, label)), None)
    found: dict[str, Place] = {}
    for role, (block, within) in blocks.items():
        place = _name_in(lines, block, within)
        if place is not None:
            line, begin, stop = place
            found[role] = (kept[line][0], begin, stop)
    return found


# Plain text sets two columns on two lines, the names side by side over their
# roles. The line before must open the list, and the names' line may hold one
# "and" only: with two, where the first name ends is not shown.
# The lines read: between / NAME and NAME / (role) (role).
_SIDE = rf"[^()\[\]\n\u201c\u201d\"\u2026_]{{2,{NAME_LENGTH}}}?"
SIDE_BY_SIDE = re.compile(
    rf"^[ \t]*(?P<party_a>{_SIDE})[ \t]+and[ \t]+(?P<party_b>{_SIDE})[ \t]*\n"
    rf"[ \t]*\(\s*{QUOTED}{words('Party A')}{UNQUOTED}\s*\)[ \t]+"
    rf"\(\s*{QUOTED}{words('Party B')}{UNQUOTED}\s*\)[ \t]*$",
    re.I | re.M,
)
AND_WORD = re.compile(r"\band\b", re.I)


def names_side_by_side(flat: Flat, party: str) -> Found | None:
    """A party's name where plain text sets both names on one line."""
    for number, (passage, text) in enumerate(flat.passages):
        match = SIDE_BY_SIDE.search(text)
        if match is None:
            continue
        line = text[match.start() : match.start("party_b") + len(match["party_b"])]
        above = text[: match.start()].strip() or (
            flat.passages[number - 1][1].strip() if number else ""
        )
        if (
            len(AND_WORD.findall(line)) != 1
            or LEADERS.search(line)
            or not OPENS_THE_LIST.fullmatch(above)
        ):
            return None
        return Found(passage, *match.span(party))
    return None


def name_found(flat: Flat, start: int, end: int) -> Found | None:
    """A name inside the words matched for it, as a place in one passage."""
    place = trimmed(flat, start, end)
    if place is None:
        return None
    text = next(text for index, text in flat.passages if index == place.passage)
    stop = name_end(text, place.start, place.end)
    return Found(place.passage, place.start, stop) if stop > place.start else None


# Words that are never a party's name: a blank in square brackets for a name
# to be filled in, and words that speak of a party by its role, as in "Each
# Party B specified on Appendix A".
NOT_A_NAME = re.compile(r"[\[\]]|\bPart(?:y|ies)\s+[AB]\b", re.I)


def names_in(flat: Flat, party: str) -> Iterator[Found | None]:
    """A party's name in one heading, unless the words there are no name."""
    texts = dict(flat.passages)
    for place in _names_in(flat, party):
        named = place and texts[place.passage][place.start : place.end]
        yield None if named and NOT_A_NAME.search(named) else place


def _names_in(flat: Flat, party: str) -> Iterator[Found | None]:
    for pattern in (NAME_THEN_ROLE, NAMES_THEN_ROLES):
        matches = list(pattern.finditer(flat.text))
        places = [
            name_found(flat, *match.span(party))
            for match in matches
            if not LEADERS.search(match.group("party_a") + match.group("party_b"))
        ]
        if any(place is not None for place in places):
            yield from places
            return
        if matches:
            # Matched, but the name runs over a line and cannot be quoted
            # whole. The lines may still show where the name itself ends.
            break
    place = names_on_their_own_lines(flat).get(PARTIES[party])
    if place is not None:
        line, begin, stop = place
        yield Found(flat.passages[line][0], begin, stop)
        return
    side = names_side_by_side(flat, party)
    if side is not None:
        yield side


def party_name(party: str) -> Find:
    def find(agreement: Agreement) -> Iterator[Found | None]:
        for flat in headings_of(agreement):
            yield from names_in(flat, party)

    return find


def _finders() -> dict[str, Find]:
    # The annex's own date: after its title, or after the title of its
    # elections, "Elections and Variables to the ISDA Credit Support Annex".
    annex = (
        r"(?:CREDIT\s+SUPPORT\s+ANNEX(?:\s+FOR\s+VARIATION\s+MARGIN(?:\s+\(VM\))?)?"
        r"(?:\s+Elections\s+and\s+Variables)?"
        r"|Elections\s+and\s+Variables\s+to\s+the\s+(?:(?:19|20)\d\d\s+)?(?:ISDA\s+)?"
        r"Credit\s+Support\s+Annex)"
        rf",?\s+dated\s+as\s+of\s+(?P<v>{DATE})"
    )
    master = rf"Master\s+Agreement,?\s+dated(?:\s+as\s+of)?\s+(?P<v>{DATE})"
    # The form's footnote speaks of an annex "made subject to governing law
    # other than English law": that names no law.
    law = (
        r"Subject\s+to\s+(?!(?:a|the|any|governing|applicable|different)\s)"
        r"(?P<v>[A-Z][a-z]+(?:\s[A-Z][a-z]+)?\s+Law)"
    )
    finders: dict[str, Find] = {
        "annex_date": heading(annex),
        "master_date": heading(master),
        "governing_law": heading(law),
        "base_currency": base_currency,
        "rounding.delivery.amount": rounding("Delivery Amount", "v"),
        "rounding.delivery.direction": rounding("Delivery Amount", "direction"),
        "rounding.return.amount": rounding("Return Amount", "v"),
        "rounding.return.direction": rounding("Return Amount", "direction"),
        "rounding.delivery.currency": currency_of(rounding("Delivery Amount", "v")),
        "rounding.return.currency": currency_of(rounding("Return Amount", "v")),
        "resolution_time": time("Resolution Time", "time"),
        "resolution_time.city": time("Resolution Time", "city"),
    }
    for party, role in PARTIES.items():
        finders[party] = party_name(party)
        for term, name in (
            ("threshold", "Threshold"),
            ("mta", "Minimum Transfer Amount"),
        ):
            finders[f"{term}.{party}"] = amount(name, role)
            finders[f"{term}.{party}.currency"] = currency_of(amount(name, role))
            finders[f"{term}.{party}.zero_on_event"] = zero_proviso(name, role)
        finders[f"notification_time.{party}"] = time("Notification Time", "time")
        finders[f"notification_time.{party}.city"] = time("Notification Time", "city")
    return finders


FINDERS = _finders()


class PatternFinder:
    """Finds terms with the patterns above."""

    def find(self, term_id: str, agreement: Agreement) -> list[Found]:
        if term_id not in FINDERS:
            return []
        candidates = [found for found in FINDERS[term_id](agreement) if found]
        return list(dict.fromkeys(candidates))
