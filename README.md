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
| Ambiguous | The agreement states the term in more than one place, and the places do not all match the record; each is shown |
| Not stated | The agreement refers to the term but sets no value |

Four things hold for every report:

1. **Only the Mathlex kernel decides Match and Mismatch.** The kit locates
   words and hands them to the kernel with the record's value.
2. **The part that finds a term is never shown the record's value,** so it
   cannot pick the text that agrees.
3. **The kit does not guess.** A term it cannot place or read is reported as
   such, as plainly as a Mismatch. A miss is better than a wrong reading.
4. **The same input gives the same output,** byte for byte.

Two kinds of Match rest on a copy the kit made, not on the agreement itself,
and the report says which:

- **"Match, from PDF text":** the words were extracted from a PDF with
  `pdftotext`. Nobody has confirmed that the extracted text is what the page
  shows.
- **"Match, from a copy with repeated ids removed":** the Mathlex kernel
  refuses an HTML page that uses the same `id` twice, as many filings do. The
  kit reads a copy with the repeats taken out. An `id` shows no text, so the
  words are the same, and the copy is recorded with the hash of the original.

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
- It misses terms, and some filings it cannot read at all: on 20 unseen
  filings chosen by rule it read 47% of the terms. It reported no wrong
  value. See the status below.

## Status

Built: every term on nine public samples, with the known differences between
those samples' PDFs and records found; planted errors and reworded agreements
as tests; batch mode; record drafting.

### The held-out tests

Each was run once, on annexes from SEC filings that nobody building the kit
had opened. A person recorded the expected values first, and the kit's code
was frozen before the values were loaded.

| | First test | Second test |
| --- | --- | --- |
| Date | 2026-12-26 | 2026-12-26, after the finder was improved |
| Annexes | 5, chosen by hand | 20, chosen by rule from search results |
| Wrong readings (target: at most 1%) | **0 of 85**: met | **0 of 250**: met |
| Terms found and read (target: at least 80%) | **59 of 85 (69%)**: missed | **118 of 250 (47%)**: missed |

On both tests the kit reported no wrong value. On both it found fewer terms
than the target, and on the larger, rule-chosen set it found far fewer.

Where the 132 unread terms of the second test went:

- **60 terms, 4 annexes: the file could not be read at all.** The Mathlex
  kernel's HTML reader refuses a page that uses the same `id` twice, and these
  filings do. A fifth such file was one the kit should refuse anyway.
- **33 terms, 3 annexes: the form was not recognised,** so the kit refused
  them. They are annexes inside larger documents, or templates with no heading.
- **39 terms, on the 10 annexes the kit did read.** On those it read 118 of
  157 terms (75%).

The 3 exhibits that are not one of the two forms were all turned away, two by
the form check and one because it could not be read.

The second set is the better measure: it was chosen by a fixed rule, it is
four times the size, and it includes the filings a person would not pick as
examples. The full results, term by term, are in
`fixtures/edgar-heldout-result.json` and `fixtures/edgar-heldout-2-result.json`.

### The filings the kit has seen

After each test its annexes join the development set, and the kit is improved
with them in view (`fixtures/edgar-dev.json`: 33 exhibits, expected values
confirmed by a person). On the 30 that are one of the two forms: 483 terms, of
which 410 match, 42 are not found, 11 are not read, 10 are not stated, 7 are
ambiguous and 3 differ (each a party the filing names with its capacity, such
as a trustee). No value is read wrongly.

This figure is not a measure, as the second test showed: the kit read 94% of
the terms it had seen and 47% of those it had not.

### Not done

- **A third held-out test.** After the second test the kit was changed to
  read pages that repeat an `id`, and to find an annex inside a larger
  document by its own heading. Twenty more annexes have been chosen by rule
  (`fixtures/edgar-heldout-3.json`) and not opened. The result will be
  published here.
- **Windows and Linux.** The tests have run on macOS only.

## Development

```
scripts/gate.sh
```

runs the linter, the tests and a wheel build on a clean copy of the working
tree. The samples and filings are fetched by script and are never committed
here, because some contain ISDA form text.

Licensed under the Apache License, Version 2.0.
