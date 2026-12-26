# mathlex-isda

Checks that a data record matches an ISDA Credit Support Annex, using the
[Mathlex](https://github.com/mfbaig35r/mathlex) kernel.

A Credit Support Annex sets how two trading parties exchange collateral. The
same terms are usually also held as data in another system. This kit answers
one question: does the data match the signed agreement?

**Status: early.** Build step 1 of 7 is done. The kit checks one term, the
minimum transfer amount for Party A, end to end. See
[docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) for the full plan.

This project is independent. It is not endorsed by ISDA or FINOS.

## Try it

Needs Python 3.13, [uv](https://docs.astral.sh/uv/), git and, for PDFs,
`pdftotext` (part of poppler).

```
uv sync
uv run python scripts/fetch_samples.py
S=.samples/common-domain-model/examples/samples/legal-agreements/isda-credit-support-annex-docs/legacy-csa-sample-data/01-1994-ny-law-csa/01-1994-ny-law-csa
uv run isda-check $S.pdf $S.json --form csa-1994-ny
```

```
Form: csa-1994-ny

mta.party_a: Match, from PDF text. Record: 100000
    agreement: "100,000" (body p 27, characters 114 to 121)

1 term in the record: 1 Match.
This is a rehearsal. It checks that a record matches the agreement for the terms listed, and warrants nothing.
```

Add `--bundle DIR` to keep the Mathlex bundle and the kernel's verdict.

## What a result means

| Result | Meaning |
| --- | --- |
| Match | The agreement states this value at a known place |
| Mismatch | The agreement states a different value |
| Not found | The kit could not locate the term in the agreement |
| Not read | The kit located the term, but does not read its wording |
| Ambiguous | The agreement states the term in more than one place |

Only the Mathlex kernel decides Match and Mismatch. The part of the kit that
finds a term in the agreement is never shown the record's value.

"Match, from PDF text" means the words were extracted from a PDF with
`pdftotext`. Nobody has confirmed that the extracted text is what the page
shows.

## Limits

- One term so far. New York law forms only: the 1994 annex and the 2016
  variation margin annex.
- The kit gives no view on any other wording, and no legal advice.
- Every report is a rehearsal and warrants nothing.

## Development

```
scripts/gate.sh
```

runs the linter, the tests and a wheel build on a clean copy of the working
tree. The samples are fetched from the
[Common Domain Model](https://github.com/finos/common-domain-model) repository
and are never committed here.

Licensed under the Apache License, Version 2.0.
