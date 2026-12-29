# Mathlex ISDA kit: requirements

A free, open-source kit that checks an ISDA Credit Support Annex (CSA) against a data record of its terms, using the Mathlex kernel. Version 1 covers New York law annexes: the 1994 form and the 2016 variation margin form. Since 0.3.0 it also reads the two English law title transfer annexes: the 1995 form and the 2016 variation margin form.

Written December 25, 2026. Numbers marked *proposed* are targets to confirm, not commitments.

## 1. What it does

A CSA sets how two trading parties exchange collateral. The same terms are usually also held as data in another system. The kit answers one question: **does the data match the signed agreement?**

Input: an agreement (HTML, Word, text or PDF) and a record (JSON in the Common Domain Model format, or a simple CSV). Output: a report in which every term is one of these:

| Result | Meaning |
| --- | --- |
| Match | The agreement states this value at a known place |
| Mismatch | The agreement states a different value; show both |
| Not found | The record has a value and the finder could not locate the term |
| Not read | The finder located the term, but its wording has no conversion; show the quote |
| Ambiguous | More than one candidate, and they do not all match the record; show each |
| Blank | The agreement has a place for this value and it is not filled in |
| No clause found | The kit found no such clause for this party. A note says whether the record claims there is one |
| No currency found | The kit found no currency it knows beside the amount |

**Success for version 1:** someone outside the project installs it, runs it on a public sample in under 10 minutes, and gets a correct report.

### Not in version 1

- Eligible collateral tables, haircuts and concentration limits
- Credit Support Deeds, initial margin annexes, full Schedules and confirmations (English law annexes were out of version 1 and were added in 0.3.0)
- Legal advice, or any view on whether a term is acceptable
- Any server, account or hosted service

## 2. Read these first

| Source | Why |
| --- | --- |
| [Mathlex repository](https://github.com/mfbaig35r/mathlex), pinned at `d1eee69` | The kernel. Read `docs/CHARTER.md`, then `kernel/spec/bundle.md`, `claims.md`, `prelude.md`, `schema-rules.md` and `records.md` |
| The two starting scripts | A prototype that checked 29 public samples, and a second example on a fund's capital call. The kit was built from the first. Both were removed from the repository at version 0.1, because the second did not run without files that were never here; they remain in the git history (`prototype/`, up to commit `e2064c5`) |
| `docs/issues/mathlex-list-options.md` | Known bug that affects this build (section 7) |

## 3. Architecture

Create a **new repository**, `mathlex-isda`, licensed Apache-2.0. Do not add ISDA knowledge to the kernel: CI there rejects legal vocabulary by design. Do not depend on the private Mathlex platform, because outsiders must be able to run the kit.

```
mathlex-isda/
  src/mathlex_isda/
    read.py        agreement file -> text with stable positions
    record.py      CDM JSON or CSV -> plain record
    find/          finders: patterns.py (default), model.py (optional)
    terms.py       the term list: names, kinds, conversions
    forms.py       which form an agreement is on, from its heading
    bundle.py      record + found terms -> Mathlex bundle and verdict
    check.py       one check: finder first, then the kernel, then the report
    extract.py     agreement -> draft record, marked unreviewed
    report.py      findings -> readable report and JSON
    cli.py         isda-check, isda-extract
    package/finance.isda/   package.json, one definition per form, version 0.1.0
  tests/  fixtures/  docs/
  scripts/         fetch_samples.py, fetch_edgar.py, dev_report.py, dev_snapshot.py,
                   build_package.py,
                   select_heldout.py, heldout_prompt.py, held_out.py,
                   gate.sh (every CI check, on a clean copy)
```

### How a check maps to Mathlex

| Mathlex concept | In this kit |
| --- | --- |
| Document | The record, rendered as plain text, one `term: value` per paragraph |
| Source | The agreement. HTML, Word and text are read by the kernel. A PDF goes in as a text layer, with the original's hash |
| Claim | One term: its place in the record, its place in the agreement, the quoted words, and the conversion |
| Document type | One per form: `finance.isda.csa-1994-ny`, `finance.isda.csa-2016-vm-ny`, `finance.isda.csa-1995-en`, `finance.isda.csa-2016-vm-en` |
| Rule | A check across terms, such as the master agreement date not being after the annex date |
| Authority | `rehearsal` only. Every report must say it warrants nothing |

### Rules that must not be broken

1. **The finder never sees the record's values.** It reads only the agreement. If it knew the expected value, it could pick whichever text agrees and hide a real mismatch. Enforce this in the function signature and test it.
2. **The kernel decides.** No finder, model or script may mark a term as matched.
3. **Never guess.** No candidate means Not found, and a wording with no conversion means Not read. Several candidates are each sent to the kernel: the term is a Match only if every one of them matches the record, and Ambiguous otherwise (decided 2026-12-26; before that, several candidates were always Ambiguous).
4. **Never drop a term silently.** The report counts every term in the record, with Not found and Not read shown as clearly as Mismatch.
5. **Do not check an agreement against itself.** A record extracted from an agreement proves nothing about that agreement. Label extracted records as unreviewed.
6. **Same input, same output.** With the default finder, two runs give identical verdict bytes.
7. **No conversion, no claim.** Times, currencies, months, cities and governing law are converted through a closed list of wordings (section 7). When the finder locates a term whose wording is not on that list, it writes no claim and reports Not read, with the quote. Otherwise the kernel evaluates the conversion's fallback and reports a Mismatch that is really a miss. This depends only on the agreement's text, so rule 1 still holds. Keep each list in one place in `terms.py`, used by both the finder and the conversion, and keep the fallback that cannot match: if the two ever disagree, the result is a Mismatch, never a false Match. Test it with a wording outside each list.

## 4. Terms in version 1

CDM paths start at `agreementTerms.agreement.creditSupportAgreementElections` unless they begin with `/`.

| Term | CDM path | Notes |
| --- | --- | --- |
| `party_a`, `party_b` | `/agreementTerms.counterparty[]` | Use `role` (`Party1` is Party A). Array order is not reliable |
| `annex_date` | `/agreementDate` | Often absent in the 1994 form |
| `master_date` | `masterAgreementDatedAsOfDate.masterAgreementDatedAsOfDate` | Keep separate from the annex date |
| `governing_law` | `/legalAgreementIdentification.governingLaw` | `USNY` or `GBEN`; from the form's heading |
| `base_currency` | `baseAndEligibleCurrency.baseCurrency` | The 1994 form has no standard place for it |
| `threshold.party_a`, `.party_b` | `creditSupportObligations.threshold.partyElection[]` | 1994 form only. Can be an amount, zero, infinity or a ratings table |
| `mta.party_a`, `.party_b` | `creditSupportObligations.minimumTransferAmount.partyElection[]` | One sentence may cover both parties |
| `zero_on_event` for each of the above | `...fixedAmount.zeroEvent` | True when the amount falls to zero on a default |
| `rounding.delivery`, `.return` | `creditSupportObligations.rounding` | Amount and direction |
| `notification_time` | `calculationAndTiming.notificationTime.partyElections[]` | Time and city |
| `resolution_time` | `disputeResolution.resolutionTime` | Time and city |

As built, every term is one value, so some rows above are several terms. The names a record uses:

| Term | Value |
| --- | --- |
| `party_a`, `party_b` | The name as the agreement gives it; capitals may differ |
| `annex_date`, `master_date` | `YYYY-MM-DD` |
| `governing_law` | `USNY` |
| `base_currency` | A currency code, such as `USD` |
| `threshold.party_a`, `threshold.party_b` | A whole amount, `infinity`, `ratings_table` or `other`. 1994 form only |
| `mta.party_a`, `mta.party_b` | A whole amount |
| `threshold.party_a.zero_on_event`, `mta.party_a.zero_on_event`, and the same for Party B | `true` or `false` |
| `rounding.delivery.amount`, `rounding.return.amount` | A whole amount |
| `rounding.delivery.direction`, `rounding.return.direction` | `Up` or `Down` |
| `threshold.party_a.currency`, `mta.party_a.currency`, the same for Party B, `rounding.delivery.currency`, `rounding.return.currency` | The currency written before the amount, as a code such as `USD`. Since 0.1.1 |
| `notification_time.party_a`, `notification_time.party_b`, `resolution_time` | `HH:MM`, 24-hour |
| `notification_time.party_a.city`, `notification_time.party_b.city`, `resolution_time.city` | A business centre code, such as `USNY` |

Limits of the term list as built, each a miss and never a wrong reading:

- **United States dollar amounts only.** An amount written in another currency is Not read. Since 0.1.1 the currency written before an amount is a term of its own (`mta.party_a.currency` and the like), so a record in another currency is a Mismatch and not a silent Match.
- **Whole amounts only.** An amount with cents, in the record or the agreement, is not checked.
- **A ratings table is Not read.** The words are quoted for a person.
- **`zero_on_event` is checked only when a clause is found.** Since 0.1.1 the kit quotes the whole clause and reads it only when the clause names an event from a closed list (a default, a termination, a fall in credit standing) and takes this amount, for this party, to zero. A clause that takes the amount to zero for another reason, or that is about another amount, is Not read. A clause counts for a party when it follows that party's amount, or when it is about "a party" and follows the other party's; one that names only the other party does not. With no clause, the result is No clause found, whatever the record says, because the kernel cannot be shown an absence. The kernel is shown the words "shall be zero"; that the clause is about this amount and such an event is the kit's reading, which the report shows in full. Since 0.2.5 a trigger named somewhere in the clause is not enough: "if no Event of Default has occurred, the amount shall be zero" names one and means the opposite. The clause is read only in a closed set of shapes (a word that opens a condition, then the event, then zero; zero, then the condition; or "unless EVENT, in which case zero") with no word of negation or exception inside. A fall in credit standing stated in the negative, such as "does not have a Credit Rating", is a trigger whole. Every other wording is Not read.
- **No rules across terms yet.** The document types define claims and no rules.

Rules for reading them:

- **Infinity is not a number.** Store a threshold as a type (`amount`, `infinity`, `ratings_table`, `other`) plus an amount when there is one. For the last two, report the text for a person to read.
- **Form defaults count.** "10:00 a.m. … unless otherwise specified here: Not specified" means 10:00 a.m.
- **Parties have other names.** Expect "Bank" and "Counterparty", "Pledgor" and "Secured Party". Resolve them from the first page.
- **Cities map to CDM codes,** such as New York to `USNY` and London to `GBLO`. Take the list from the CDM repository.

## 5. Functional requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| F1 | `isda-check AGREEMENT RECORD` prints the report. Exit codes: 0 all match, 1 anything else to review, 2 cannot run | Must |
| F2 | `--json` writes the same content as data; `--bundle DIR` keeps the bundle and verdict | Must |
| F3 | Each finding shows the record's value, the agreement's value, a short quote and its location | Must |
| F4 | Detect the form (1994 NY, 2016 VM NY). Refuse others with a clear message | Must |
| F5 | Read HTML, Word and text with the kernel's own readers, so positions agree. PDFs through `pdftotext`, recorded as a text layer | Must |
| F6 | Refuse a scanned PDF with no text, and say why | Must |
| F7 | `isda-check --batch DIR` checks many pairs and prints a summary | Should |
| F8 | `isda-extract AGREEMENT` drafts a record, marked unreviewed | Should |
| F9 | Optional model finder behind the same interface. Off by default; needs an explicit flag; records the model and version; its answers go through the same kernel check | Could |
| F10 | `finance.isda` set type comparing an annex record with its master agreement record: parties and dates agree | Could |

Security and privacy: no network calls in the default path, no usage data collected, and no agreement text in logs.

## 6. References, templates and test documents

### Forms and templates

These are ISDA's copyright. **Link to them; do not copy form text or files into the repository.** [ISDA's copyright FAQ](https://www.isda.org/a/8quEE/FAQs-on-Copyright.pdf) limits copying to documenting real transactions.

- [Schedule to the 2002 ISDA Master Agreement](https://www.isda.org/book/schedule-to-the-2002-isda-master-agreement/) (Word; sign-in may be needed)
- [2016 CSA for Variation Margin, New York law](https://www.isda.org/book/2016-credit-support-annex-for-variation-margin-ny-law-pdf/) (product page; free Paragraph 13 downloads are listed there)
- [Template collateral schedules](https://www.isda.org/book/isda-template-collateral-schedules/) (login needed; for a later version)

### Data model

- [Common Domain Model repository](https://github.com/finos/common-domain-model), pinned at `905daee3ae779a49e04f30e11e07bce744cde3ea`
- [Legal agreements documentation](https://cdm.finos.org/docs/legal-agreements)
- [Contribution guide](https://github.com/finos/common-domain-model/blob/master/CONTRIBUTING.md)

### Public samples with matching data

[`examples/samples/legal-agreements`](https://github.com/finos/common-domain-model/tree/master/examples/samples/legal-agreements): 35 invented agreements, each a PDF with CDM JSON. Version 1 uses nine of them: `legacy-csa-sample-data/` 01, 04, 07 and 08, and `vm-csa-sample-data/` 01 to 05. Clone them in a setup script. At least one PDF still contains ISDA form text, so do not commit the files.

### Real agreements from SEC filings

Development set, all HTML. Expected values are in `fixtures/edgar-dev.json`. They were drafted and reviewed by two AI models and confirmed by the owner on 2026-12-26; the file's status line says so.

| Agreement | Form | What it tests |
| --- | --- | --- |
| [Wells Fargo / Hawaii Renewables, 2025](https://www.sec.gov/Archives/edgar/data/821483/000143774925030476/ex_865661.htm) | 1994 NY | Infinite threshold; standard paragraphs only referred to |
| [Wells Fargo / Montana Renewables, 2023](https://www.sec.gov/Archives/edgar/data/1340122/000134012223000098/clmt-20231003xex10d3.htm) | 1994 NY | Resolution time mentioned but not set |
| [FalconX / Pineapple, 2025](https://www.sec.gov/Archives/edgar/data/1938109/000149315225017119/ex10-3.htm) | 1994 NY | Two notification times; base currency in an unusual place |
| [HSBC / Accredited, 2006](https://www.sec.gov/Archives/edgar/data/1174735/000119312506230351/dex423.htm) | 1994 NY | Older filing; threshold falls to zero on default |
| [EDF / Summer Energy, 2018](https://www.sec.gov/Archives/edgar/data/1396633/000144586618000201/sume_ex10z3.htm) | 1994 NY | Both parties in one sentence |
| [JPMorgan / CMF Winton, 2017](https://www.sec.gov/Archives/edgar/data/1386164/000119312517254048/d425215dex114.htm) | 2016 VM NY | Undated annex |
| [Merrill Lynch / World Currency Gold Trust, 2017](https://www.sec.gov/Archives/edgar/data/1618181/000119312517248848/d424064dex101.htm) | 2016 VM NY | "Bank" and "Counterparty"; form default used |
| [CF Secured / Corgi ETF Trust, 2025](https://www.sec.gov/Archives/edgar/data/2078265/000207826526000184/ex-hxv.htm) | 2016 VM NY | Full form text included |

Held-out set. **Do not open these while building.** A person should record the right answers before the final test. Their contents have not been confirmed.

- [Wachovia, 2004](https://www.sec.gov/Archives/edgar/data/1015610/000108935505000024/a8821_ex10-11.htm)
- [Swiss Re Financial Products, 2007](https://www.sec.gov/Archives/edgar/data/1390485/000116231807000326/m0325exhibit414.htm)
- [Paragraph 13 exhibit, filed 2010](https://www.sec.gov/Archives/edgar/data/1043325/000095012310023678/c97614exv10w12.htm)
- [2016 VM annex, filed 2017](https://www.sec.gov/Archives/edgar/data/1095007/000119312517254027/d213831dex119.htm)
- [2016 VM annex, filed 2017](https://www.sec.gov/Archives/edgar/data/1269190/000119312517254120/d215318dex119.htm)

For later versions:

- [Bank of America / Katy Industries, 2005](https://www.sec.gov/Archives/edgar/data/54681/000114036105009819/ex10-1.htm): Master Agreement, Schedule and swap confirmation in one filing. One notional amount appears to be mistyped as "15,000.000.00", a good real-world test
- [Western Alliance / CPI Aerostructures Schedule, 2026](https://www.sec.gov/Archives/edgar/data/889348/000199937126027213/ex10-2.htm), with its [Master Agreement](https://www.sec.gov/Archives/edgar/data/889348/000199937126027213/ex10-1.htm)

Store links and hashes, and download with a script. Identify the client in the User-Agent and keep requests slow, as the SEC asks. These are public filings about real companies: report what they say, and never describe a finding as an error in a live contract.

## 7. Kernel behavior to plan for

Learned by running it. Each item cost time once.

- **Install from Git.** The kernel is not on PyPI: `pip install "git+https://github.com/mfbaig35r/mathlex@d1eee6936f51eb2a3fe62aa5e44e3020f9c417f1#subdirectory=kernel"`. It needs Python 3.13.
- **List options are refused in claims.** `core.format`, `core.option` and custom calendars fail schema validation there. Use nested `core.if`, or put the logic in a named derivation in the package.
- **No lookup operation.** Map values such as "Euro" to `EUR` with nested `core.if`, ending in a value that cannot match.
- **Dates need a standard shape.** "January 30 2023" and "21st March" do not parse. Check year, month and day as three claims, as the prototype does.
- **"3 million" does not parse.** Quote the number and multiply.
- **`core.if` evaluates both branches,** so it cannot guard a missing claim.
- **Omit `set_type`** when there is no set. `null` is refused.
- **Some characters are refused,** such as U+FFFC, which `pdftotext` can emit. Clean the text layer and record that you did.
- **JSON blobs must be canonical.** Use `mathlex_kernel.core.canonical.dumps`.
- **PDF terms stop at Assumed,** not Matched, until a person signs the text layer. Report this as "matches, from PDF text".
- **The kernel does not read JSON,** which is why the record is rendered as text.
- **The html reader refuses a page with a repeated `id`** (`duplicate_anchor`), and many SEC filings have them. The kit then reads a copy with each repeat removed and the first kept, declared as a layer of the original (decided 2026-12-26). Those terms stop at Assumed, like PDF terms, and the report says "from a copy with repeated ids removed".

## 8. Tests and acceptance

### Known mismatches to reproduce

In the nine samples in scope, the kit must report these. They are the only mismatches the prototype found, but it did not test party names, cities or `zero_on_event`. Check any other mismatch by eye, then either add it here or fix the finder. The full list, including out-of-scope forms, is in `docs/issues/cdm-samples.md`.

| Sample | Term | Record | Agreement |
| --- | --- | --- | --- |
| `02-2016-ny-law-vm-csa` | `annex_date` | 2024-06-10 | 2023-01-30 |
| `03-2016-ny-law-vm-csa` | `resolution_time` | 01:00 | 1:00 p.m. |
| `07-1994-ny-law-csa` | `threshold.party_a.zero_on_event` | false | "with respect to a party, the Threshold with respect to that party shall be zero" |

The third follows from a reading rule decided on 2026-12-26: a proviso about "a party… that party" covers both parties, wherever it is written. A proviso about "such party" points back at the party just named and covers that party only.

Also expected: `03-2016` has blank amounts in the PDF, so its transfer amounts and rounding are Blank. `04-1994` lists Party 1 twice for notification time, which the record reader must flag. Party names in `01-1994` are shortened in the record ("Zenith Capital Holdings" against "Zenith Capital Holdings Ltd."), so names need a decision (section 10).

### Negative controls

A planted error proves the kit catches a real difference. A negative control proves the opposite: the agreement and the record say the same thing in different ways, and the kit must not report a Mismatch. Without these, a kit that flags everything would pass the planted-error test.

| ID | The two sides differ only in | Example |
| --- | --- | --- |
| N1 | How an amount is written | "USD 250,000", "$250,000.00" and "U.S.$250,000" against `250000` |
| N2 | Words and scale | "USD 3 million" against `3000000`; "Zero" against `0` |
| N3 | How a date is written | "January 30, 2023", "January 30 2023" and "30th January 2023" against `2023-01-30` |
| N4 | How a time is written | "1:00 p.m.", "1.00pm" and "13:00" against `13:00` |
| N5 | How a currency or city is named | "United States Dollars" and "U.S. Dollars" against `USD`; "New York time" and "New York City time" against `USNY` |
| N6 | Typography and markup | Bold or italics inside a value, non-breaking spaces, curly quotes, a line break inside the term |
| N7 | Party labels | "Bank" and "Counterparty", or "Pledgor" and "Secured Party", for Party A and Party B |
| N8 | Order in the record | Party 2 listed before Party 1 in a CDM array |
| N9 | Paragraph lettering and order | Paragraph 13 subparagraphs relettered or moved |
| N10 | One sentence for both parties | "with respect to Party A and Party B: USD 250,000" against the same amount for each |
| N11 | A form default | "unless otherwise specified here: Not specified" against the form's default value |

Rules for the controls:

- **Build them by script.** Take an agreement that already matches its record, rewrite one thing, and check again. Use the nine samples and the development annexes as bases, so no form text is committed, plus short invented snippets for wordings the bases lack.
- **Pair each control with a planted error.** N4 sits beside the known `01:00` against "1:00 p.m." mismatch: the control must pass and its twin must fail. A finder that passes controls by being lax is caught by the twin.
- **A Mismatch on a control is a failure. A miss is not.** Not found, Not read or Ambiguous on a control is recorded and counted against the found rate, because a wrong reading is worse than a miss.
- **A control is never fixed by widening a comparison.** Fix it in the conversion for that term, and keep the twin failing.

Checked against the kernel at `d1eee69`, these controls need care in the conversion:

- `core.integer` reads "250,000", "$250,000" and "250,000.00" as `250000`, but refuses "USD 250,000" and "Zero". The finder's quote must stop at the digits, or at the symbol.
- `core.number` keeps decimals, and the kernel compares rendered text, so "250,000.00" through `core.number` gives `250000.00` and fails against `250000`. Use `core.integer` for whole amounts.
- `core.parse_date` reads "January 30, 2023" and "30 January 2023". It refuses a missing comma, an ordinal ("30th") and a double space, which is why dates are three claims.
- There is no time parsing. Times go through nested `core.if` over a closed list of wordings, ending in a value that cannot match. A wording outside the list is Not read under rule 7 of section 3, not a Mismatch.
- A quote must equal the agreement's text under the claim's listed normalizations. N6 needs `whitespace`, `quotes` and `line_breaks` listed on the claim. Inline markup needs nothing: the html reader joins it into the paragraph.
- A quote cannot cross a paragraph or a table cell. A value split across two cells is two claims, or a miss.

### Acceptance

| Test | Target (*proposed*) |
| --- | --- |
| Nine public samples | All known mismatches found; every other mismatch confirmed by a person |
| Eight development annexes, against hand-checked records | No wrong value reported; every miss shown as Not found, Not read or Ambiguous |
| Planted errors: change one value per record, across every term | 100% caught for terms that were found and read |
| Negative controls N1 to N11, on every base where the term was found and read | No Mismatch; at least 90% still Match; every twin planted error still caught |
| Held-out annexes, run once at the end | At most 1% wrong readings; at least 80% of terms found and read; Not found and Not read counted separately |
| Finder isolation | A test proves the finder cannot access record values |
| Repeatability | Identical verdict bytes on Linux and Windows |
| New user | Install to first report in under 10 minutes, following only the README |

A wrong reading is worse than a miss. If the two conflict, miss the term.

## 9. Build order

Stop after each step, show the results and wait for approval.

1. **Skeleton.** Repository, CI, pinned kernel, bundle writer from the prototype, one term end to end on one sample.
2. **Record and form detection.** CDM reader, CSV reader, form detection, party resolution.
3. **All terms on the nine samples.** Meet the first acceptance row.
4. **Real agreements.** Fetch script, hand-check `edgar-dev.json` with a person, then the development set, planted errors and negative controls.
5. **Report and command line.** F1 to F6, README, quickstart.
6. **Held-out test.** Run once, publish the numbers in the README, good or bad. The owner records the expected values in `fixtures/edgar-heldout.json` and fetches the files with `scripts/fetch_edgar.py --held-out`; then `scripts/held_out.py` runs the test. It refuses to run before the values are recorded, and refuses to run twice. **Run on 2026-12-26: 0 of 85 terms read wrongly (target at most 1%, met); 59 of 85 found and read, 69% (target at least 80%, missed).** The result is `fixtures/edgar-heldout-result.json`.
7. **A second held-out test** (added 2026-12-26). The first set had five annexes, so one document moved the result by 16 points, and it is now spent. `scripts/select_heldout.py` chose 20 more by a fixed rule from search results alone (`fixtures/edgar-heldout-2.json`). The finder is improved on the 13 annexes already seen, and then measured once on the 20. The share of terms read is reported two ways, agreed beforehand: over every annex, and over the annexes whose form the kit recognised. **Run on 2026-12-26: 0 of 250 terms read wrongly (met); 118 of 250 found and read, 47% (missed); 118 of 157, 75%, on the 10 annexes whose form the kit recognised.** Four annexes could not be read because the kernel's HTML reader refuses a page with a repeated `id`. The result is `fixtures/edgar-heldout-2-result.json`.
8. **A third held-out set** (chosen 2026-12-26). `fixtures/edgar-heldout-3.json`: 20 more annexes by the same rule, sharing no filer with anything seen. It measures the work done after the second test, starting with reading pages that repeat an `id` and recognising an annex inside a larger document. **Run on 2026-12-27: 175 of 219 terms found and read, 79.9% (target at least 80%, missed narrowly); 3 of 219 read wrongly, 1.4% (target at most 1%, missed). All three are party names quoted with the words or the comma that follow them.** A fourth mismatch is a party the filing names with its capacity. The result is `fixtures/edgar-heldout-3-result.json`.
9. **A fourth held-out set, for names only** (chosen 2026-12-27). The third test found three party names read wrongly, each quoted with the words that follow it in the heading. `fixtures/edgar-heldout-4.json` holds 20 more exhibits by the same rule; only the two party names are recorded for each, because the change it measures is where a name ends. **Run on 2026-12-27: 0 of 19 names read wrongly (the bar set beforehand, met); 6 of 19 found.** Form recognised on 12 of 15 annexes. The kit crashed on one exhibit whose HTML is nested too deeply for the kernel's reader. The result is `fixtures/edgar-heldout-4-result.json`.
    A **fifth held-out set, for names only** (chosen 2026-12-27, `fixtures/edgar-heldout-5.json`) measured the layouts added after the fourth test, with the kit frozen at commit `a1cca4a`. Run once on 2026-12-27: 16 of 21 names matched (the fourth test: 6 of 19), 4 not found, and 1 read wrongly, so the bar of no name read wrongly was not met. The wrong reading was taken from a confirmation's opening sentence and not from the annex's heading, in an exhibit filed as text that is not split into lines. Section 3 is why this is a fault and not a detail: a name must come from the annex.
10. **Version 0.1.1** (2026-12-27). A review after publication found three ways to get a Match that the evidence did not support: a clause that takes an amount to zero for a reason that is no default, or that is about another amount; a record in another currency; and a record with no terms. All three are fixed, and `tests/test_one_fact.py` holds the method that found them: keep the record fixed, change one fact that matters in the agreement, and require the result to change. The held-out tests above were run before these fixes.
    **Version 0.2.5** (2026-12-27). A reviewer found a fifth false Match by the same method: a condition turned round. See the note on `zero_on_event` above. The general lesson is about where meaning is established. The kernel confirms that quoted words are in the document and equal the record after conversion. What a clause means beyond its quoted words is the kit's reading, so each such reading must be a closed set of shapes, tested against wordings that say the opposite.
    **Version 0.3.0** (2026-12-28). Two English law forms: the 1995 Credit Support Annex (Transfer) and the 2016 Credit Support Annex for Variation Margin (Title Transfer). Decisions:
    - **Same terms.** The English forms' elections, in Paragraph 11, are the terms the kit already checks. Nothing the kit checks is about how the collateral is held, so title transfer needs no term of its own. Thresholds stay off both variation margin forms.
    - **A form is recognised by its own heading,** "Subject to English Law". Any other mention of English law proves nothing: a Master Agreement's printed text makes one. A title transfer annex that does not name its law is refused, because the Irish and French law annexes use the same words. Deeds, initial margin documents and Irish, French and Japanese law annexes stay refused.
    - **A bare "$" has no reading under English law** (owner's decision, 2026-12-28). It does not say whose dollar it is. The currency is reported as Not read; "USD" and "US$" are read. This is the first term whose readings differ by form (`Term.on_form`).
    - **An amount is its number; its currency is its own term.** Amounts after any currency on the closed list are now read on every form. Because a number alone matches in any currency, a record that states a positive amount and not its currency, where the agreement writes one, gets a problem in the report and is never clean.
    - **A list number is not an amount, and an amount "unless" something is a condition.** Both were found on real English law filings and fixed in the shared finder. Each has tests.
    - **Not measured.** Built on seven public samples and one filing from the development set. No held-out test of English law annexes has been run; the README says so. A set chosen by rule from public filings is the next step before any rate is quoted.
    A **sixth held-out set** (chosen 2026-12-28, `fixtures/edgar-heldout-6.json`) was meant to measure the English forms. Its rule added the word "Transferor" to the search, which does not pick out English law annexes: 11 of the 14 exhibits were the 1994 New York annex and one was the 1995 English annex. Run once on 2026-12-28 with the kit frozen at `5b90a1b`: no term read wrongly of 160; 92 of 122 (75.4%) found and read on the annexes recognised, under the 80% target; 9 of 12 forms recognised. The English forms remain unmeasured. The lesson for the next set: choose by words of the form's own heading, such as "Subject to English Law", and check the rule against the development set's known forms before spending a set on it.
    **Version 0.3.1** (2026-12-28). The sixth test's causes: a pledge annex with no law in its heading was refused if "Transferor" appeared anywhere near it, and rounding was read only with the words "multiple of". Both fixed, with tests. A pledge is now an annex that names the Pledgor more often than any Transferor. One recorded name was corrected by the owner after the test, with a note in the fixture; the test's published result did not depend on it. The set is folded into the development set (107 exhibits).
    A **seventh held-out set** (chosen 2026-12-28, `fixtures/edgar-heldout-7.json`) was chosen by the words of the English forms' heading, "Subject to English Law": 12 exhibits, six of them plain text, with no quota for a period because they are every unseen exhibit the search gives. Eight were recorded as the 1995 English annex and four as neither form. Run once on 2026-12-28 with the kit frozen at `8746fa1`: no term read wrongly and none read, 0 of 148; 0 of 8 forms recognised; 3 of 4 other exhibits refused. Seven annexes were refused as a Credit Support Deed, because the printed form's footnote names the deed. No unseen English law set remains, so a fix cannot be measured on unseen filings.
    **Version 0.4.1** (2026-12-28). The seventh test's causes, each fixed with tests: the 1995 English form's printed footnotes name the Credit Support Deed and New York law, and their words are now left out before the heading is read; a title that runs on from the line above in plain text is found; a confirmation that only refers to an annex is refused; a clause is bounded by its passage and not by its line; a line break may fall between a currency and its number; one amount for "Party A, and Party B" is each party's; two names side by side over their roles are read. The set is folded into the development set, 119 exhibits. On the 12 spent exhibits the kit now matches 122 of 148 terms, none wrongly, which is not a measure.
11. **Version 0.2.0** (2026-12-27). A server for assistants, over the Model Context Protocol, on the person's own machine. Its rules:
    - **The assistant decides nothing.** The server's tools call the functions the commands call (`app.py`, `runs.py`). No tool accepts a result or a value to assert. Section 3 holds unchanged: the finder never sees record values and the kernel decides.
    - **A check is saved as a run.** Its name comes from the two files' contents, the form asked for and the kit's version. Later questions are answered from the saved run and never by reading the files again. A run keeps the bundle and verdict of every kernel check behind it, including the further bundles for a term stated in several places.
    - **Every input is accounted for.** A check of many pairs reports each pair as checked or could not run, each name that could pair two ways as not paired, and each file with no counterpart. Nothing is paired by a guess.
    - **Limits travel with the evidence.** Each finding's evidence says what it does not show: that no claim reached the kernel, that the words came from a PDF's text, that a name match is about the name only, that the reading of a zero clause is the kit's.
    - **Files.** The server reads only under the folders it is started with and writes only to its own store. Text from a file is labelled `document_text` or `record_value`.
    - **Not private by being local.** What a tool returns reaches the assistant's provider. The server's instructions, its help and the README say so.
12. **Optional.** F7 to F10, in the order users ask.

## 10. Questions for the owner

Use the default if there is no answer.

| Question | Default |
| --- | --- |
| Repository name and owner? | `mathlex-isda`, private until step 6 |
| Must party names match exactly? | Yes, except for capitals: a name that differs only in capitals is a Match, noted "capitals differ" (decided 2026-12-26). A name ends before words that describe the party or the capacity it acts in, such as "a Delaware limited liability company" or "not in its individual capacity but solely as trustee"; the record gives the name alone, the result is a Match, and the report shows the added words (decided 2026-12-27; before that such a name was a Mismatch). Show any other near match as "differs: check the name" |
| Who hand-checks the expected values? | The owner; the build stops at step 4 until done |
| Fix the list-options bug in the kernel first? | No; use the workaround and file the issue |
| Is the model finder wanted in version 1? | No |

## 11. Wording for the README and reports

- Say "checks that a record matches the agreement". Do not say "verified", "certified" or "legally correct".
- Say the kit is independent and not endorsed by ISDA or FINOS. Do not use ISDA's logo.
- State the limits: listed terms only, the four forms only, and no view on any other wording.
