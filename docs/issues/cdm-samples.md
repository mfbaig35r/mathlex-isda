**Title:** Legal agreement samples: some JSON values differ from their PDFs

**Type:** Bug

Thank you for publishing the credit support samples. I used them to test an open-source checker and found some places where a JSON file and its PDF disagree. Could a maintainer confirm which side is right? Checked at commit `905daee` (master, 2026-12-23).

### Values that differ

| Sample | Field | JSON | PDF |
| --- | --- | --- | --- |
| `02-2016-ny-law-vm-csa` | `agreementDate` (line 5) | 2024-06-10 | January 30 2023 |
| `04-2018-eng-law-im-csd` | `masterAgreementDatedAsOfDate` (line 123) | 2025-06-10 | April 20 2020 |
| `06-2018-eng-law-im-csd` | `governingLaw` (line 7) | USNY | Subject to English Law |
| `10-1995-eng-law-csd` | `baseCurrency` (line 42) | GBP | United States Dollars (the PDF's rounding amount is in GBP, so the PDF may be the side to fix) |
| `03-1995-eng-law-csd` | Party 2 threshold (line 244) | 0 | USD 3,000,000, falling to zero on a default event |
| `03-2016-ny-law-vm-csa` | `resolutionTime` (line 73) | 01:00:00 | 1:00 p.m. |

### Other points

1. **`03-2016-ny-law-vm-csa`:** the PDF elections are blank, but the JSON gives a minimum transfer amount of 150,000 and rounding of 10,000. The wrong PDF may have been uploaded.
2. **`04-1994-ny-law-csa`:** both `notificationTime` entries are for `Party1` (lines 478 and 487). The second looks like it should be `Party2`.
3. **`marginPercentage` scale:** the model describes 104% as `1.04`, and the eligible collateral samples follow that. All 20 legacy and VM annexes use whole numbers such as `100` and `90`. Valuation percentages below 100% would also fail the model's rule that the value is at least 1, so is `marginPercentage` the intended field here?

4. **`07-1994-ny-law-csa`:** Party 1's threshold has `zeroEvent: false` (line numbers vary by formatter), but the PDF's proviso reads "with respect to a party, the Threshold with respect to that party shall be zero". That wording seems to cover both parties. Is `false` intended for Party 1?

### Question

`09-1995-eng-law-csd` gives the master agreement date as 2006-09-26, the date it was amended and restated. The original date in the PDF is 3 February 2006. `10-1995-eng-law-csd` uses the original date for the same kind of wording. Which is preferred?

I'm happy to open a pull request for whichever changes you agree.
