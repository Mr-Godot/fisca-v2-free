# Annual workflow

The yearly process for a Canadian sole proprietor, from an empty folder to numbers you can verify and file.

```
Init -> Intake -> Review -> Compute -> Workbook -> Privacy Scan -> Verify (official forms / CPA)
```

> Not tax advice. fisca prepares figures for your review. You or your CPA confirm and file them. See [DISCLAIMER.md](../DISCLAIMER.md).

## Overview

| # | Stage | Command | You get | Typical time |
|---|---|---|---|---|
| 1 | Init | `fisca init DIR`, `fisca setup DIR` | Workspace and profile | 10 minutes |
| 2 | Intake | Edit `inputs/transactions.csv` and the profile | All income and expenses for the year | 1 to 4 hours |
| 3 | Review | `fisca check --json` | Flags to resolve | 30 minutes |
| 4 | Compute | `fisca compute --json` | Totals and tax estimates | Seconds |
| 5 | Workbook | `fisca workbook` | `workbooks/review-<year>.xlsx` | Seconds |
| 6 | Privacy scan | `fisca privacy-scan` | Confirmation nothing sensitive leaks | Seconds |
| 7 | Verify | Official forms or a CPA | Filed return | Varies |

Run every command from inside the workspace, or pass the workspace folder as the first argument (for example `fisca check ~/tax-2025`).

## 1. Init

```bash
fisca doctor
fisca jurisdictions
fisca init ~/tax-2025
cd ~/tax-2025
fisca setup
```

`fisca init` creates this layout:

```
tax-2025/
  fisca-profile.json
  inputs/
    transactions.csv     (header only)
  workbooks/
  exports/
```

- Keep the workspace **outside** the repository clone, so real files never end up in Git.
- In `fisca setup`, choose your jurisdiction (`CA-QC` or `CA-ON`), the tax year, sales tax registration, home office, and whether you claim CCA. The page opens at `http://127.0.0.1:<port>/#t=<token>`; the token protects the save button from other local programs.
- For scripts and agents, `fisca init DIR --non-interactive --jurisdiction CA-QC --tax-year 2025 --accept-disclaimer` skips the prompts.

## 2. Intake

Fill `inputs/transactions.csv` with one row per invoice, receipt, or annual total. Column definitions are in [examples/README.md](../examples/README.md#transactionscsv).

Good habits:

- Enter amounts **before** sales tax, and the GST, QST, or HST in their own columns.
- Use `kind` `income` or `expense` only, with a category from the list in the examples guide.
- Put computers, furniture, and other equipment in the profile `capital_assets` list, with a CCA class. They are not regular expenses, and the CSV has no capital rows. If you claimed CCA last year, enter last year's closing undepreciated capital cost (UCC) as `opening_ucc`.
- Put home costs (rent, heating, electricity, insurance) for the **whole home** in the profile `home_office_details`, with your office share as `business_share`. fisca applies the share.
- Use the `business_share` column (0 to 1, or a percentage such as `60%`) for mixed items such as a phone or internet plan.
- Give every expense a `receipt` reference. The CRA and Revenu Quebec can ask for receipts for six years.
- Never type a SIN, card number, or account number in a description, note, or receipt.

Open bank or card exports in fisca first, not straight in a spreadsheet app. See [SECURITY_AND_PRIVACY.md](SECURITY_AND_PRIVACY.md).

## 3. Review

```bash
fisca check --json
```

By default, `check` reads `fisca-profile.json` and `inputs/transactions.csv`. Each flag has a severity:

| # | Severity | Meaning | What to do |
|---|---|---|---|
| 1 | `error` | A row or asset was rejected, or an input is invalid (for example a non-numeric amount or a missing `fx_rate`) | Fix it. `fisca check` exits 1 while any `error` flag remains |
| 2 | `warning` | Something looks unusual (for example a missing receipt, a possible duplicate, or sales tax above the usual rate) | Check it and decide if it is right |
| 3 | `info` | A note about how fisca treated something, or a rule it does not model | Read it |

Run `check` again until no `error` flags remain and you have reviewed every `warning`.

## 4. Compute

```bash
fisca compute --json
```

The JSON contains gross income, expenses by T2125 line, CCA, home office, net business income, CPP/CPP2 (or QPP and QPIP in Quebec), estimated federal and provincial tax, net GST/HST/QST, and the full list of form lines. Use `fisca forms --jurisdiction CODE` to read each line's official description.

## 5. Workbook

```bash
fisca workbook --out workbooks/review-2025.xlsx
```

Without `--out`, the workbook goes to `workbooks/review-<tax_year>.xlsx`. Work through the tabs in order. [WORKBOOK_GUIDE.md](WORKBOOK_GUIDE.md) explains each one. The `REVIEW` tab lists every flag with its severity, code, row, field, and message.

## 6. Privacy scan

```bash
fisca privacy-scan workbooks/review-2025.xlsx inputs/transactions.csv
```

Do this before you email the workbook to a CPA, share it with anyone, or show it to a cloud AI model. Exit code 1 means a finding, or an "incomplete" scan that skipped a file it could not read. Either way, something needs your attention.

## 7. Verify and file

1. Download the current official forms and guides. `fisca forms` lists the official URLs.
2. Compare every amount in the `FORM_LINES` tab with the form instructions for your year.
3. Enter the figures in certified tax software or the official filing service, or hand the workbook to your CPA.
4. File sales tax returns (GST34, or FPZ-500 in Quebec) by their own deadlines.
5. Keep the workbook, your CSV, and receipts for at least six years.

## Key dates (verify each year)

| # | Item | Usual deadline |
|---|---|---|
| 1 | Self-employed T1 and TP-1 filing | June 15 |
| 2 | Balance owing, federal and Quebec | April 30 |
| 3 | Annual GST/HST or GST/QST return | Depends on your reporting period; for annual filers with a December 31 year end, usually June 15, with payment by April 30 |

Deadlines move when they fall on a weekend or holiday. Confirm on `canada.ca` and `revenuquebec.ca`.
