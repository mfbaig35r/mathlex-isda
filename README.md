# mathlex-isda

Checks that a data record matches an ISDA Credit Support Annex, using the
[Mathlex](https://github.com/mfbaig35r/mathlex) kernel.

A Credit Support Annex sets how two trading parties exchange collateral. The
same terms are usually also held as data in another system. This kit answers
one question: does the data match the signed agreement?

It reads two forms, both under New York law: the 1994 Credit Support Annex and
the 2016 Credit Support Annex for Variation Margin.

This project is independent. It is not endorsed by ISDA or FINOS. Every report
is a rehearsal: it warrants nothing, and it is not legal advice.

## Quickstart

You need Python 3.13, [uv](https://docs.astral.sh/uv/), git and, for PDFs,
`pdftotext` (part of poppler: `brew install poppler`, or
`apt install poppler-utils`).

```
git clone <this repository> && cd mathlex-isda
uv sync
uv run python scripts/fetch_samples.py
```

The last command fetches public sample agreements, each a PDF with its data
record, from the [Common Domain Model](https://github.com/finos/common-domain-model)
repository. Check one:

```
S=.samples/common-domain-model/examples/samples/legal-agreements/isda-credit-support-annex-docs/vm-csa-sample-data/02-2016-ny-law-vm-csa/02-2016-ny-law-vm-csa
uv run isda-check $S.pdf $S.json
```

```
Form: csa-2016-vm-ny

party_a: Match, from PDF text. Record: First Bank plc
    agreement: "First Bank plc" (body p 5, characters 0 to 14)
party_b: Match, from PDF text. Record: Next Energy LLC
    agreement: "Next Energy LLC" (body p 5, characters 19 to 34)
annex_date: Mismatch. Record: 2024-06-10
    agreement: "January 30 2023" (body p 2, characters 64 to 79)
...
19 terms checked: 16 Match, 1 Mismatch, 2 Not stated.
  Mismatch: the agreement states a different value.
  Not stated: the agreement refers to the term but sets no value.
This is a rehearsal. It checks that a record matches the agreement for the terms listed, and warrants nothing.
```

The record gives the annex date as 10 June 2024. The agreement says
30 January 2023.

## Commands

```
isda-check AGREEMENT RECORD      check one record against one agreement
isda-check --batch FOLDER        check every record that has an agreement of the same name beside it
isda-extract AGREEMENT           draft a record from an agreement, marked unreviewed
```

- `AGREEMENT` is HTML, Word (`.docx`), plain text or PDF. A scanned PDF with no
  text is refused.
- `RECORD` is Common Domain Model JSON, or a CSV with the columns `term` and
  `value`.
- `--json` prints the report as data. `--bundle DIR` keeps the Mathlex bundle
  and the kernel's verdict. `--form` names the form when the heading does not.
- `isda-check` exits with 0 when every term matches, 1 when anything needs
  review, and 2 when the check cannot run.

## What a result means

| Result | Meaning |
| --- | --- |
| Match | The agreement states this value at a known place |
| Mismatch | The agreement states a different value; both are shown |
| Not found | The kit could not locate the term in the agreement |
| Not read | The kit located the term, but does not read its wording; the words are quoted |
| Ambiguous | The agreement states the term in more than one place; each is shown |
| Not stated | The agreement refers to the term but sets no value |

Four things hold for every report:

1. **Only the Mathlex kernel decides Match and Mismatch.** The kit locates
   words and hands them to the kernel with the record's value.
2. **The part that finds a term is never shown the record's value,** so it
   cannot pick the text that agrees.
3. **The kit does not guess.** A term it cannot place or read is reported as
   such, as plainly as a Mismatch. A miss is better than a wrong reading.
4. **The same input gives the same output,** byte for byte.

"Match, from PDF text" means the words were extracted from a PDF with
`pdftotext`. Nobody has confirmed that the extracted text is what the page
shows.

## The terms

Party names, the annex date and the master agreement date, governing law, base
currency, each party's threshold (1994 form) and minimum transfer amount and
whether each falls to zero on a default, rounding amounts and directions,
notification time and resolution time with their cities. The exact names and
value formats are in [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md), section 4.

A CSV record looks like this:

```
term,value
party_a,"Harbor Bank, N.A."
master_date,2024-06-10
mta.party_a,250000
notification_time.party_a,13:00
notification_time.party_a.city,USNY
```

## Limits

- The listed terms only, on the two New York law forms only. The kit gives no
  view on any other wording.
- United States dollar amounts in whole dollars. Any other amount is reported
  as Not read.
- Eligible collateral, haircuts, English law documents, initial margin
  documents, Schedules and confirmations are not read.
- A record drafted by `isda-extract` is not evidence. A check against a draft
  says so and never reports a clean result.
- Tested on eight real filings so far, all used while building. See the
  status below.

## Status

Built: every term on nine public samples, with the known differences between
those samples' PDFs and records found; planted errors and reworded agreements
as tests; batch mode; record drafting.

On eight real annexes from SEC filings, against expected values a person has
confirmed (`fixtures/edgar-dev.json`): 148 terms, of which 130 match, 13 are
not found, 4 are ambiguous (one annex gives two notification times) and 1
differs (one annex names a party with its capacity). No value is read wrongly,
and a planted error is caught on every term that matched. The kit's patterns
were written with these eight annexes in view, so this is not an independent
measure.

Not done:

- **The held-out test** of docs/REQUIREMENTS.md, section 8, on annexes the
  kit has never seen. Its numbers will be published here, good or bad.
- **Windows and Linux.** The tests have run on macOS only.

## Development

```
scripts/gate.sh
```

runs the linter, the tests and a wheel build on a clean copy of the working
tree. The samples and filings are fetched by script and are never committed
here, because some contain ISDA form text.

Licensed under the Apache License, Version 2.0.
