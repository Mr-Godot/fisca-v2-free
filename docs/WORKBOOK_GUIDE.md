# Workbook guide

`fisca workbook` builds an Excel review workbook (`.xlsx`) from your profile and transactions. It is a **review tool**: it shows every number, where it came from, and what still needs your judgment. It is not a tax return.

```bash
fisca workbook --out workbooks/review-2025.xlsx
```

Run it from your workspace, or pass the workspace as the first argument. Without `--out`, the file goes to `workbooks/review-<tax_year>.xlsx`. The output path must stay inside the workspace.

The workbook opens in Excel, LibreOffice Calc, Numbers, and Google Sheets. It contains **literal values only**: no formulas, no macros, and no external links. Change an input and run `fisca workbook` again rather than editing totals in the file.

## Tabs at a glance

| # | Tab | Question it answers | Review order |
|---|---|---|---|
| 1 | `README_DISCLAIMER` | What is this, and what are its limits? | 1 |
| 2 | `SUMMARY` | What are my totals and estimates? | 2 |
| 3 | `TRANSACTIONS` | Which rows did fisca accept, and with what values? | 4 |
| 4 | `HOME_OFFICE` | How was the home office claim built? | 5 |
| 5 | `CCA` | How was depreciation on each asset computed? | 6 |
| 6 | `FORM_LINES` | Which amount goes on which official line? | 7 |
| 7 | `REVIEW` | What still needs my decision? | 3 (and last) |

Start with the disclaimer and summary, then clear the `REVIEW` flags, then check the detail tabs, and finish on `REVIEW` again.

## 1. `README_DISCLAIMER`

- The full disclaimer: not tax advice, verify everything, you are responsible.
- Generation details: fisca version, jurisdiction, tax year, filing type, sales tax registration, and the list of tabs.

## 2. `SUMMARY`

The short disclaimer at the top, then two columns, `Item` and `Amount (CAD)`:

- Gross business income and net business income (T2125 line 9946, after the home office deduction).
- Total income (T1 15000), net income (T1 23600), and taxable income (T1 26000).
- Federal income tax (after the Quebec abatement, when it applies), provincial income tax, and contributions such as CPP/CPP2, QPP, QPIP, the Health Services Fund, or the Ontario Health Premium.
- Total income tax, total contributions, total payable, instalments paid, and the estimated balance owing.
- Net sales tax remittance.
- Effective rate and marginal rate.

Estimates assume business income is your only income unless your profile sets `other_income`. Credits fisca does not model change the final result; the `REVIEW` tab names them.

## 3. `TRANSACTIONS`

Every accepted row, with these columns:

| # | Column | Meaning |
|---|---|---|
| 1 | `Row` | Row number in your CSV, used by `REVIEW` |
| 2 | `Date` | Transaction date |
| 3 | `Kind` | `income` or `expense` |
| 4 | `Category` | Category key, for example `software` |
| 5 | `Description` | Your description, with any SIN, card, or account number masked |
| 6 | `Amount` | Amount before sales tax, in the row's currency |
| 7 | `Currency` | Three-letter code, `CAD` by default |
| 8 | `FX rate` | Rate to CAD (1 for CAD rows) |
| 9 | `Amount CAD` | `Amount` times `FX rate` |
| 10 | `Business share` | Share used for business (100% unless set) |
| 11 | `GST`, `QST`, `HST` | Sales tax on the row |
| 12 | `Receipt` | Your receipt reference |
| 13 | `Notes` | Your notes |

Rows that fisca rejected, or that fall outside the tax year, do not appear here. `REVIEW` lists them. Text from your CSV is always stored as plain text, so a description that starts with `=` cannot run anything.

## 4. `HOME_OFFICE`

Shows how the business-use-of-home claim is built from the profile `home_office_details`:

| # | Row | Meaning |
|---|---|---|
| 1 | `Business share` | Your office share of the home |
| 2 | `Heating and electricity (business share)` | Utilities times the share |
| 3 | `Other home expenses (business share)` | Rent, insurance, maintenance, mortgage interest, property taxes, condo fees, and other costs times the share |
| 4 | `Eligible` | The total before the income limit |
| 5 | `Income limit` | Business income before the home office deduction |
| 6 | `Deductible` | The amount claimed this year |
| 7 | `Carry forward` | The excess you can carry to next year |

The tab has an `Item` column and a `Federal T2125` column. **Quebec workbooks** (`CA-QC`) also show a `Quebec TP-80` column, where costs other than heating and electricity are further limited to 50%. When no home office is claimed, the tab says so.

## 5. `CCA`

One row per capital asset in the profile `capital_assets` list:

| # | Column | Meaning |
|---|---|---|
| 1 | `Asset` | Your description |
| 2 | `Class` | CCA class, for example `50` |
| 3 | `Rate` | Class rate from `cca_classes.json` |
| 4 | `Opening UCC` | Undepreciated capital cost at the start of the year |
| 5 | `Additions` | Cost of the asset added this year |
| 6 | `Dispositions` | `disposal_proceeds` from the profile (CRA caps this at the original cost; enter the lower amount) |
| 7 | `UCC before adj.` | Opening UCC plus additions minus dispositions |
| 8 | `First-year adj.` | Half-year rule or accelerated incentive adjustment |
| 9 | `Rule` | What fisca applied: `half_year`, `aiip_x` plus a factor, `none`, `recapture`, or `no_recapture_10_1` |
| 10 | `CCA` | CCA before the business share |
| 11 | `Business share` | Business-use share of the asset |
| 12 | `CCA claimed` | Maximum CCA for the business share (you may claim less) |
| 13 | `Closing UCC` | Carries forward to next year's `opening_ucc` |
| 14 | `Recapture` | Recaptured CCA, when dispositions exceed the pool |

Check the first-year rule against Guide T4002 for your purchase date. See [LAWS_AND_FORMS.md](LAWS_AND_FORMS.md#capital-cost-allowance-cca).

## 6. `FORM_LINES`

The bridge to the official forms:

| # | Column | Meaning |
|---|---|---|
| 1 | `Form` | T2125, T1, SCHEDULE-8, GST34, TP-80, TP-1, FPZ-500, or ON428 |
| 2 | `Line` | Official line number, or a stable key such as `OHP` when the form has no numbered line |
| 3 | `Label` | Line description |
| 4 | `Amount (CAD)` | Computed amount |
| 5 | `Source` | The official form or guide the line comes from |

Use this tab side by side with the official form or your certified tax software. If a line number on the current form differs, the official form wins. `fisca forms --jurisdiction CODE` prints each form's official URL.

## 7. `REVIEW`

Every item that needs a human decision:

| # | Column | Meaning |
|---|---|---|
| 1 | `Severity` | `error` (fix before relying on numbers), `warning` (check it), or `info` (read it) |
| 2 | `Code` | Short flag code, for example `missing_receipt` |
| 3 | `Row` | Transaction row, when the flag is about one row |
| 4 | `Field` | Column involved, when there is one |
| 5 | `Message` | What fisca noticed, in plain words |

`error` and `warning` rows are highlighted. Typical flags: a missing receipt, a possible duplicate, an unknown category, sales tax above the usual rate, a masked identifier (`pii_masked`), a business loss, CCA rules to confirm (`cca_class_12_software`, `cca_class_10_1_disposition`), and credits that fisca does not model.

## Sharing the workbook

Run `fisca privacy-scan workbooks/review-2025.xlsx` before you send it to anyone. The scanner reads the workbook's cell text. The workbook should never contain your SIN, date of birth, or bank details.
