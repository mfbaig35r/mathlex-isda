# mathlex-isda

Checks that a data record matches an ISDA Credit Support Annex, using the
[Mathlex](https://github.com/mfbaig35r/mathlex) kernel.

A Credit Support Annex sets how two trading parties exchange collateral. The
same terms are usually also held as data in another system. This kit answers
one question: does the data match the signed agreement?

It reads four forms:

| Law | Form | Name in the kit |
| --- | --- | --- |
| New York | 1994 Credit Support Annex | `csa-1994-ny` |
| New York | 2016 Credit Support Annex for Variation Margin | `csa-2016-vm-ny` |
| English | 1995 Credit Support Annex (Transfer) | `csa-1995-en` |
| English | 2016 Credit Support Annex for Variation Margin (Title Transfer) | `csa-2016-vm-en` |

The English law forms are new in 0.3.0. They have been tested on one unseen
agreement, which is not a measure. See [Status](#status).

This project is independent. It is not endorsed by ISDA or FINOS. Every report
is a rehearsal: it warrants nothing, and it is not legal advice.

## Quickstart

You need Python 3.13, [uv](https://docs.astral.sh/uv/), git and, for PDFs,
`pdftotext` (part of poppler: `brew install poppler`, or
`apt install poppler-utils`).

```
git clone https://github.com/mfbaig35r/mathlex-isda && cd mathlex-isda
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
Agreement: sha256:270b046cce84d99e4718f69d964435c8b006d49aa8e479517b3c78b743ebbd14
Record: sha256:f721145c55a387fef0a69585f9fef39736727c4eb85d256db10ca00ce0cd6332

party_a: Match, from PDF text. Record: First Bank plc
    agreement: "First Bank plc" (body p 5, characters 0 to 14)
party_b: Match, from PDF text. Record: Next Energy LLC
    agreement: "Next Energy LLC" (body p 5, characters 19 to 34)
annex_date: Mismatch. Record: 2024-06-10
    agreement: "January 30 2023" (body p 2, characters 64 to 79)
...
23 terms checked: 20 Match, 1 Mismatch, 2 No clause found.
  Mismatch: the agreement states a different value.
  No clause found: the kit found no such clause for this party; the note says whether the record claims there is one.
This is a rehearsal. It checks that a record matches the agreement for the terms listed, and warrants nothing.
```

The record gives the annex date as 10 June 2024. The agreement says
30 January 2023.

## Commands

```
isda-check AGREEMENT RECORD      check one record against one agreement
isda-check --batch FOLDER        check every record that has an agreement of the same name beside it
isda-check ... --complete        also exit 1 when the record leaves out a term the kit checks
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

## Use it from an assistant

The kit includes a server for assistants that speak the Model Context
Protocol, such as Claude. You ask in plain words; the assistant runs the
check and shows you the evidence. The assistant decides nothing: it calls the
same code as the commands above, and the kernel alone decides Match and
Mismatch.

Start it from your clone, naming the folder that holds your files:

```
uv run mathlex-isda-mcp --root /path/to/your/files
```

To add it to Claude Code:

```
claude mcp add mathlex-isda -- uv run --directory /path/to/mathlex-isda mathlex-isda-mcp --root /path/to/your/files
```

For Claude Desktop, add this to its configuration file:

```json
{
  "mcpServers": {
    "mathlex-isda": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/mathlex-isda",
               "mathlex-isda-mcp", "--root", "/path/to/your/files"]
    }
  }
}
```

To install without a clone, straight from this repository:

```
uv tool install --python 3.13 "mathlex-isda[mcp] @ git+https://github.com/mfbaig35r/mathlex-isda"
```

That puts `mathlex-isda-mcp`, `isda-check` and `isda-extract` on your path, so
the server starts with `mathlex-isda-mcp --root /path/to/your/files`. The
server is an optional extra: leave out `[mcp]` and you get the two commands,
which need only the kernel.

Then ask, for example on the public sample above:

> Check `02-2016-ny-law-vm-csa.pdf` against `02-2016-ny-law-vm-csa.json`.
> What does not match? Show me the passage. What could you not establish?

The assistant checks once. The date mismatch, the passage behind it and the
two unresolved terms all come from that one saved run.

| Tool | What it does |
| --- | --- |
| `inspect_agreement` | Says whether the kit can read a file, the form it detects and the terms it would check. |
| `check_agreement` | Checks a record against an agreement and saves the run. |
| `get_findings` | Lists a run's findings, all of them or by result, including every term that was not resolved. |
| `get_evidence` | Shows what is behind one finding: the quote in its passage, the kernel's claims, and what the evidence does not show. |
| `extract_record` | Drafts a record from an agreement. The draft stays marked unreviewed. |
| `check_portfolio` | Checks many pairs and accounts for every file, paired or not. |
| `export_report` | Gives the saved report, as text or as data, to hand to someone else. |

What to know before you use it:

- **Your documents' words reach the assistant's provider.** The server runs
  on your machine, but what a tool returns goes to the assistant: quotes from
  the agreement, the words around them, and the record's values. Running
  locally does not keep those on your machine.
- **It reads only the folders you name** with `--root`. A path that leaves
  them is refused.
- **It saves runs** to `~/.mathlex-isda`, or to the folder given with
  `--store`: the report, the kept bundle and the kernel's verdict. A run holds
  text from your agreement. Delete the folder to remove them.
- **The same two files give the same run.** A changed record is a new run, and
  the earlier one stays.
- **An assistant can still misreport a result.** The server tells it to show
  findings as given and never to say "verified". Read the report itself, which
  `export_report` gives you, before you rely on anything.

## What a result means

| Result | Meaning |
| --- | --- |
| Match | The agreement states this value at a known place |
| Mismatch | The agreement states a different value; both are shown |
| Not found | The kit could not locate the term in the agreement |
| Not read | The kit located the term, but does not read its wording; the words are quoted |
| Ambiguous | The agreement states the term in more than one place, and the places do not all match the record; each is shown |
| Blank | The agreement has a place for this value and it is not filled in |
| No clause found | The kit found no such clause for this party. A note says whether the record claims there is one |
| No currency found | The kit found no currency it knows beside the amount |

A party's name is checked as the name alone. Where the agreement goes on to
describe the party or the capacity it acts in, the report shows those words
beside the result: `party_b: Match (the agreement adds: not in its individual
capacity but solely as trustee)`. Capitals do not count.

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

- The listed terms only, on the four forms only. The kit gives no view on any
  other wording.
- Whole amounts, in a currency from the kit's list. An amount is checked as a
  number and its currency as a term of its own. Where a record states an
  amount and not its currency, and the agreement writes one, the report says
  the currency was not checked and the result is never clean.
- Under English law a bare "$" is not read as any currency, because it does
  not say whose dollar it is. "USD" and "US$" are read. Under New York law a
  bare "$" is read as United States dollars.
- A record with no term the kit checks cannot be checked: the command says so
  and exits with 2. A check of nothing is never reported as a success.
- Eligible collateral, haircuts, Credit Support Deeds, Irish, French and
  Japanese law annexes, initial margin documents, Schedules and confirmations
  are not read.
- A record drafted by `isda-extract` is not evidence. A check against a draft
  says so and never reports a clean result.
- It misses terms. On the latest full test, the sixth, 14 unseen filings
  chosen by rule, it read 92 of 160 terms (57.5%) and none wrongly. 38 of the
  68 it did not read are in three annexes it refused. On the annexes whose
  form it recognised, it read 75.4%.
- The English law forms have no passing measure. The seventh test, of 12
  unseen filings chosen for English law, held eight English law annexes. The
  kit refused all eight and read 0 of 148 terms. The causes are fixed in
  0.4.1, and no unseen English law filings are left to measure the fix on.
  See [the seventh test](#the-seventh-test-english-law).
- An exhibit that holds the blank printed form and then the completed
  elections states each term twice. The kit reports those terms as Ambiguous
  or Blank and does not choose between the two.
- Governing law is read from the heading. An election that chooses another
  law is not read.
- It can read a party's name wrongly. The third test read three wrongly, and
  the fifth, of names alone, found 16 of 21 and read one wrongly. Both faults
  are fixed; the second fix has not been measured on unseen filings. See the
  status below.

## Changes

**0.4.1** fixes what the seventh held-out test showed. See
[the seventh test](#the-seventh-test-english-law).

- **The 1995 English form is recognised with its printed footnotes.** One
  footnote names the Credit Support Deed and New York law, and the kit
  refused the form for it. The footnotes' own words are now left out before
  the heading is read. A deed, or New York law, named in any other words is
  refused as before.
- **A confirmation that only refers to an annex is refused.** "The parties
  shall be deemed to have entered into a 1995 Credit Support Annex" is not an
  annex's heading.
- **Plain text.** A title that runs on from the line above is found. A clause
  that wraps over several lines is read whole, up to the end of its
  paragraph and no further. A line break between a currency and its number
  is read.
- **One amount for "Party A, and Party B"**, with the comma, is each party's.
- **Two names side by side over their roles** are read, where the line before
  opens the list and the line holds one "and".
- **Governing law.** "Subject to governing law other than English law", in a
  footnote, names no law.
- **What this changes for you.** English law annexes that were refused are
  now read. No reading of a New York annex in the filings the kit has seen
  changed.

**0.4.0** replaces the result Not stated with three, after another session with
an assistant.

- **Blank**: the agreement has a place for the value and it is not filled in.
- **No clause found**: the kit found no such clause for this party. The note
  says whether the record claims there is one, which is the case to look at.
- **No currency found**: the kit found no currency it knows beside the amount.
- **What this changes for you.** Anything that looks for "Not stated" in the
  JSON report must look for the three new names. No term moves to or from
  Match or Mismatch. Runs saved by an earlier version keep the result they
  were saved with and can still be read. The published held-out results below
  also keep the name they were recorded with.

**0.3.1** fixes what the sixth held-out test showed. See
[the sixth test](#the-sixth-test-meant-for-english-law).

- **A New York annex whose heading does not name the law** is recognised when
  it speaks of the Pledgor more often than of any Transferor. One stray
  "Transferor" in the filing used to be enough to refuse it.
- **Rounding** is read where it says "to the nearest $10,000" with no
  "multiple of", and where it speaks of "Delivery Amounts" in the plural.
- "USD$" is read as United States dollars.
- On the 93 filings the kit had seen before the test, one result changes: an
  annex it used to refuse is now recognised, and every recorded term matches.

**0.3.0** reads two English law forms: the 1995 Credit Support Annex
(Transfer) and the 2016 Credit Support Annex for Variation Margin (Title
Transfer). Their elections are the same terms as the New York forms.

- **What it was built on.** Seven public sample annexes and one annex from a
  public filing. On the seven samples, 156 of 175 terms match, none is wrong,
  and 19 are reported as Not read or Not stated, each for a reason given in
  `tests/test_samples.py`. This is what the kit was built against. It is not
  a measure: no English law annex the kit has not seen has been tested.
- **A bare "$" is not read under English law.** Two of the samples write
  every amount with a bare "$", and one of those has the euro as its base
  currency. Their records say USD. The kit reports those eight currencies as
  Not read; it does not say they match.
- **Amounts in other currencies are read.** "EUR 10,000" and "GBP 250,000"
  were Not read as amounts. The number is now read, on every form, and the
  currency stays a term of its own. To keep that safe, a record that states
  such an amount without its currency now gets a problem in the report.
- **Three faults in the shared finder,** found on two real English law
  filings and fixed for every form:
  - the number of a list item, "1. infinity, unless ...", was read as an
    amount of 1;
  - an amount followed by "unless" was read as that amount, as "if" already
    was not;
  - a currency before such an amount was reported as a blank.
  None of the three changed a result on the 93 development filings.
- **English law is recognised by the form's own heading,** "Subject to English
  Law", not by any mention of English law. A Master Agreement's printed text
  mentions it in passing, and one filing was first recognised on that alone.
- Five cities added to the list: Athens, Bangkok, Brussels, Casablanca, Madrid.

**0.2.5** fixes a fifth false Match, found by a reviewer by the same method as
the first three: keep the record fixed and change one fact in the agreement.

- **A condition turned round matched.** With a record saying an amount falls
  to zero on an event, "if **no** Event of Default has occurred", "has **not**
  occurred", "**unless** an Event of Default has occurred" and "other than if"
  all matched. The kit had asked only whether a trigger was named somewhere in
  the clause. It now reads a clause only in a closed set of shapes, with no
  word of negation or exception inside, and reports every other wording as
  Not read. On the 93 development filings one result changes, from Match to
  Not read: a clause with a second condition that the record does not capture.
- **What this shows about the design.** The kernel confirms the words "shall
  be zero" and nothing of the condition. What a clause means beyond its quoted
  words is the kit's reading. The report has always said so; the reading now
  has to earn it, with tests for wordings that say the opposite.
- **`--complete`.** A record with one correct term used to exit 0 while 23
  terms went unchecked, each listed. With `--complete` the command exits 1
  whenever the record leaves out a term the kit checks on that form.

**0.2.4** finds party names in more of the layouts filings use, and fixes the
fault the fifth held-out test found.

- **More layouts are read**: two columns with ruled lines, a name followed by
  the capacity a trustee acts in, a name and its role on one line each, and a
  name with describing words on the lines after it. A name that itself runs
  over two lines is still not read.
- **A name comes from the annex and nowhere else.** In a filing whose text is
  not split into lines, the kit had read a name from the confirmation before
  the annex. See the fifth test, below.
- **A blank for a name, and words about a party by its role, are not names.**
  `[HEDGE COUNTERPARTY]` and "Each Party B specified on Appendix A" had been
  read as names.

**0.2.3** acts on a second session with an assistant.

- **A currency sign before a blank amount is no longer a Match.** On a form
  that prints "$" before a row of dots, the currency was reported as matching
  for an amount that was never filled in.
- **Not stated is described as what it is**: no value set, either a blank or
  no clause that the kit found. Where a clause is missing, the note also says
  whether the record claims there is one.
- **An exported report names the two files**, not only their addresses.

**0.2.2** finishes what that session asked for.

- **A quote from a PDF gives its page.** The page counts the file's pages from
  1, so it can differ from a number printed on the page. Where the kit cannot
  be sure of the page it gives none.
- **A party's name that differs says how**, such as "differs: check the name
  (only the agreement has "Ltd.")". The result is still a Mismatch.
- **Files left without a partner because of a typing slip are pointed out.**
  Names in one folder that differ only in punctuation, spaces or capitals are
  shown together. They are not paired.

**0.2.1** acts on the first real session with an assistant.

- **A report says which terms were not checked.** A check covers only the
  terms the record states. The report, and the server, now list the terms of
  the form the record leaves out.
- **Not stated says which kind.** An optional clause the agreement does not
  have is a different thing from a blank where a value belongs. A note now
  says which.
- **A mismatch on a date or a time says which parts differ**, such as "differs
  in: a.m. or p.m.". The result is still a Mismatch.
- **The server explains more.** It says what each of the kernel's levels
  means, shows a folder's files by their names within the folder, groups the
  pairs that could not run by reason, and gives a PDF's type as PDF.

**0.2.0** adds the server for assistants, described above. The commands are
unchanged but for one thing: `--batch` no longer picks between two agreements
of the same name. It reports the name as could not run.

**0.1.1** fixes three ways version 0.1.0 could report a Match that its
evidence did not support. They were found after publication, by keeping a
record fixed and changing one fact that matters in the agreement.

- **A clause that takes an amount to zero** was accepted on the words "shall
  be zero" alone. An amount that falls to zero on an anniversary, or a clause
  about a different amount, both matched. The kit now quotes the whole clause
  and reads it only when it names a default, a termination or a fall in credit
  standing, and is about this amount and this party.
- **A record in another currency** matched, because the currency was dropped
  when the record was read. The currency written before each amount is now a
  term of its own, and the kernel decides it.
- **A record with no terms** was reported as all matching.

Every report now also gives the content address of the agreement and of the
record file it checked. `tests/test_one_fact.py` keeps the method as a test.

The held-out tests below were run on version 0.1.0 and earlier, before these
fixes. None of the fixes changes a result on the filings those tests used,
except one term that was Not stated and is now a Match.

## Status

Built: every term on sixteen public samples (nine New York law, seven English
law), with the known differences between
those samples' PDFs and records found; planted errors and reworded agreements
as tests; batch mode; record drafting.

### The held-out tests

Each was run once, on annexes from SEC filings that nobody building the kit
had opened. A person recorded the expected values first, and the kit's code
was frozen before the values were loaded. After each test its annexes joined
the development set and the kit was improved with them in view.

| | First | Second | Third |
| --- | --- | --- | --- |
| Date | 2026-12-26 | 2026-12-26 | 2026-12-27 |
| Exhibits | 5, chosen by hand | 20, chosen by rule | 20, chosen by rule |
| Wrong readings (target: at most 1%) | **0 of 85**: met | **0 of 250**: met | **3 of 219 (1.4%)**: missed |
| Terms found and read (target: at least 80%) | **59 of 85 (69%)**: missed | **118 of 250 (47%)**: missed | **175 of 219 (79.9%)**: missed, narrowly |
| Same, on annexes whose form was recognised | 59 of 71 (83%) | 118 of 157 (75%) | 175 of 205 (85%) |

**On the third test** the kit found far more terms than before, and for the
first time it read values wrongly.

The three wrong readings are all party names, and each carries the report's
note "differs: check the name":

- On one annex both names were quoted together with the words that follow
  them in the heading: "Cumberland DRW LLC, established as a Limited Liability
  company under the laws of Delaware" for a party recorded as "Cumberland DRW
  LLC".
- On another a name was quoted with the comma that ends its line.

A fourth mismatch is a real difference, of a kind agreed before the test: the
filing names the party "by Wells Fargo Bank National Association, not in its
individual capacity", and the record gives the party alone.

So the kit's first property, never reporting a wrong value, did not hold on
this test. No amount, date, time, currency or direction was read wrongly on
any of the three tests: 553 terms on 45 exhibits. The wrong readings are of
names, where the kit quotes a line of the heading and the line holds more than
the name.

Other results of the third test:

- **Form.** Of the 14 exhibits that are one of the two forms, 13 were
  recognised. The one that was not is an interim annex inside a trade
  confirmation, 14 terms. Of the 6 exhibits that are neither form, 4 were
  refused. The other 2 each hold more than one annex, and the kit read them as
  an annex; it cannot yet tell that there are several.
- **The 44 terms not read:** 30 not found, 9 not read, 3 not stated and 2
  ambiguous.

The full results, term by term, are in `fixtures/edgar-heldout-result.json`,
`fixtures/edgar-heldout-2-result.json`, `fixtures/edgar-heldout-3-result.json`
and `fixtures/edgar-heldout-4-result.json`.

### The fourth test: party names

After the third test the kit was changed to end a party's name before the
words that describe the party or the capacity it acts in. A fourth test, run
once on 2026-12-27 on 20 more exhibits chosen by the same rule, measured names
only: 19 names that a person recorded from the headings. The bar, set before
the run, was that none be read wrongly.

| Measure | Result |
| --- | --- |
| Names read wrongly | **0 of 19**: bar met |
| Names found and read | **6 of 19 (32%)** |
| Annexes whose form was recognised | 12 of 15 |
| Other exhibits refused | 4 of 5 |

No name was read wrongly. But the kit found only six of the nineteen, so the
test says little about the change it was meant to measure: every name that is
followed by a capacity, such as a trustee's, was among those the kit did not
find at all. The kit is cautious about names to the point of missing most of
them on unseen filings.

**The kit crashed on one exhibit.** Its HTML is nested so deeply that the
Mathlex kernel's reader ran out of depth, and the kit stopped with an error
where it should have said it could not read the file. The test counts that
exhibit's two names as not found. Since the test the kit refuses such a file
with a reason; it still cannot read it.

### The fifth test: party names again

After the fourth test the kit was changed to read more of the layouts in
which filings name the parties. A fifth test, run once on 2026-12-27 on 20
more exhibits chosen by the same rule, measured names only: 21 names that a
person recorded from the headings. The bar, set before the run, was again that
none be read wrongly.

| Measure | Result |
| --- | --- |
| Names read wrongly | **1 of 21 (4.8%)**: bar not met |
| Names found and matched | **16 of 21 (76%)** |
| Annexes whose form was recognised | 12 of 14 |
| Other exhibits refused | 3 of 6 |

The kit finds far more names than it did: 76% against 32%. But it read one
wrongly, so the test fails.

**The wrong reading.** One exhibit is a confirmation with the annex after it,
filed as text that is not split into lines. Its opening sentence names the
parties, and so does the annex's own heading. The kit took Party A's name from
the opening sentence, where the filing writes "Bank of America, N.A" with no
full stop at the end. The annex's heading has the full stop, and so did the
record. The kit quoted the filing's words exactly, from the wrong place. It
reported a Mismatch with the note "only punctuation or capitals differ": a
false alarm on a correct record, and not a false Match. It is still a name
read from somewhere other than the annex's heading, which the kit must not do.

**The four not found.** Two are in an annex the kit did not recognise, deep
inside a larger agreement. Two are in a heading whose two columns ran together
into one line, "BANK and COMPANY," which the kit rightly did not try to split.

**Since the test** the fault is fixed. That filing's text is not split into
lines, so no line was the annex's title alone, and the kit took the whole
file for the annex. It now finds the title on its own line inside a long
passage and starts there, and a heading reaches back over short lines only.
On that exhibit the kit now reads neither name: the annex's own heading
leaves a bracket off Party B's role, a wording the kit does not read. A
second exhibit set the same way, which the kit had not recognised, is now
read, with both names matching. None of this is a measure: the set is spent.

Half of the exhibits recorded as neither form were read as a 1994 annex. Each
holds more than one annex, or elections inside a confirmation, which the kit
cannot yet tell apart from a single annex.

### The sixth test: meant for English law

A sixth test was run once on 2026-12-28, with the kit frozen at commit
`5b90a1b`. It was meant to measure the English law forms. It did not: the
search word used to choose the set, "Transferor", does not pick out English
law annexes. Of the 14 exhibits chosen, a person recorded 11 as the 1994 New
York annex, one as the 1995 English annex and two as neither. So this is a
test of the kit on unseen New York annexes after the changes of 0.2.4, 0.2.5
and 0.3.0, with one English annex in it.

The bar, set before the run: no term read wrongly, and at least 80% of terms
found and read on the annexes whose form the kit recognised.

| Measure | Result |
| --- | --- |
| Terms read wrongly | **0 of 160**: met |
| Terms found and read, on annexes whose form was recognised | **92 of 122 (75.4%)**: missed |
| Terms found and read, on every annex | 92 of 160 (57.5%) |
| Annexes whose form was recognised | 9 of 12 |
| Other exhibits refused | 1 of 2 |

Where the 68 unread terms are:

- **38 are in three annexes the kit did not recognise.** It refused each one,
  so nothing in them was checked.
- **19 are rounding terms the kit did not find,** in four annexes.
- **5 are Ambiguous,** all in one annex: the minimum transfer amounts, which
  the kit found stated in more than one place.
- **6 others:** a party name, a minimum transfer amount and its currency, and
  an annex date were not found; a ratings-based threshold and one clause that
  takes an amount to zero were not read.

**The one English law annex** was recognised as the 1995 form. 10 of its 11
recorded terms matched and the annex date was not found. One annex is not a
measure of the English forms.

One of the two exhibits recorded as neither form holds more than one annex
and was read as a 1994 annex, as in earlier tests.

**Since the test** the set has been folded into the development set, and the
two largest causes are fixed in 0.3.1:

- The three annexes the kit refused are 1994 New York annexes whose heading
  does not name the law. The kit knows those by the words Pledgor and Secured
  Party, but gave up if the word "Transferor" appeared anywhere near. In
  these filings it appears in a novation confirmation or a transfer
  certificate. That word was also how the set was chosen, so the set leaned
  towards annexes the kit would refuse.
- The rounding terms were worded "to the nearest USD$10,000", with no
  "multiple of", or spoke of "Delivery Amounts" in the plural.

On these 14 exhibits the kit now matches 142 of the 160 terms. That is not a
measure: the set is spent.

One recorded value was corrected after the test. Party B of one annex had
been recorded as "The Supplemental Interest Trust", which the drafter flagged
as uncertain; an earlier set records the same kind of name with its series.
It is now recorded with its series. The annex was not recognised in the test,
so the result above did not depend on it.

### The seventh test: English law

A seventh test was run once on 2026-12-28, with the kit frozen at commit
`8746fa1`. Its set was chosen by the words of the English forms' own heading,
"Subject to English Law", and this time the rule worked: of the 12 exhibits,
a person recorded eight as the 1995 English annex and four as neither form.

The bar was the same: no term read wrongly, and at least 80% of terms found
and read on the annexes whose form the kit recognised.

| Measure | Result |
| --- | --- |
| Terms read wrongly | **0 of 148**: met, but only because no term was read |
| Terms found and read, on every annex | **0 of 148 (0%)**: missed |
| Annexes whose form was recognised | 0 of 8 |
| Other exhibits refused | 3 of 4 |

The kit refused every English law annex, so it checked no term in any of
them. It said nothing wrong and it was of no use.

- **Seven of the eight it refused as a Credit Support Deed.** The printed
  1995 English form has a footnote that names the deed as another document a
  person might use. The kit refuses an exhibit whose opening names a deed, so
  the form's own footnote was enough. The public samples the English forms
  were built on do not carry that footnote.
- **The eighth it refused as not naming its law,** though its heading says
  "Subject to English Law". The cause is not yet known.
- **One exhibit recorded as neither form was read as a 1995 English annex.**
  It is a confirmation that refers to an annex it does not contain.

Six of the 12 exhibits are plain text files, which no earlier set held. The
rule also set no quota for a period, because these 12 are every unseen
exhibit the search gives.

**That is the important limit.** There is no further set of unseen English
law annexes to be had from SEC filings. The faults above can be fixed, and
the fixes can be shown to work on these 12, but they cannot be measured on
filings the kit has not seen. Until another source of annexes is found, the
only measured figure for the English forms is this one.

**Since the test** the set has been folded into the development set, and the
causes are fixed in 0.4.1:

- The footnotes' own words are left out before the heading is read, which
  recognises seven of the eight.
- The eighth is plain text whose title runs on from the line above it, with
  no blank line between. The kit did not see a title and found no law.
- The confirmation is refused by its words, "deemed to have entered into".
- Behind the refusals were faults in reading plain text: a clause was cut at
  the end of its line, and an amount at a line break after its currency.

On these 12 exhibits the kit now recognises all eight annexes and matches 122
of the 148 terms, none wrongly. That is not a measure: the set is spent. Of
the 26 it does not match:

- **17 are in two exhibits that hold the blank printed form before the
  completed elections.** Each term is stated twice and the kit does not
  choose.
- **6 are in one annex whose elections are left blank.** Four recorded values
  come from the form's rule that a blank amount is zero, which the kit does
  not apply, and two are the directions of a rounding with no amount.
- **3 are party names** set out in ways the kit does not read.

One exhibit recorded as neither form is the 1995 English form without its
elections. The kit reads it as that form.

### The filings the kit has seen

`fixtures/edgar-dev.json` holds the exhibits of all seven tests and eight
others, 119 in all, with expected values confirmed by a person. What the kit
makes of each is recorded in `fixtures/edgar-dev-results.json`, and a test
fails if any result changes. On these the kit reads 901 of 1,050 terms and reads
none wrongly. That figure is not a measure: the kit's patterns were written
with those filings in view.

### Not done

- **Measuring the English law forms after the fix.** The seventh test
  measured them: the kit refused all eight English law annexes and read none
  of 148 terms. The causes are fixed in 0.4.1, and there is no unseen set
  left to measure the fix on. Another source of English law annexes is
  needed.
- **An exhibit with the blank form before the completed elections.** The kit
  reports its terms as Ambiguous or Blank.
- **Reading more of a New York annex.** The sixth test read 75% of the terms
  on unseen annexes it recognised, under the 80% target, and did not
  recognise three of twelve. The causes are fixed in 0.3.1, and the fixes
  have not been measured on unseen filings.
- **An amount restated by a proviso.** Where a clause says the "Minimum
  Transfer Amount" then "means zero" on an event, the kit sees the amount
  stated twice and reports Ambiguous.
- **Finding party names reliably.** The fifth test found 16 of 21 and read
  one from the wrong place in the exhibit. That fault is fixed, and the fix
  has not been measured on unseen filings.
- **Reading a page whose HTML is nested very deeply.** The kit refuses it.
- **Telling when an exhibit holds more than one annex.** The kit reads such an
  exhibit as one annex.
- **Recognising an interim annex inside a trade confirmation.**

## Development

```
scripts/gate.sh
```

runs the linter, the tests and a wheel build on a clean copy of the working
tree. CI runs the same checks on Linux and Windows. The tests on SEC
filings run only where the filings have been fetched, so CI skips them. The samples and filings are fetched by script and are never committed
here, because some contain ISDA form text.

Licensed under the Apache License, Version 2.0.
