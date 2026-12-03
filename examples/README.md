# Synthetic examples

Everything in this folder is **100% fictional**. "Alex Example" is not a real person, every client and vendor is named "Example ...", every receipt number is synthetic (`REC-2025-001`, `REC-2025-002`, ...), and every amount is a round synthetic number. Use these files to learn the workflow, to report bugs, and to show an AI model a problem without sharing real data.

| # | Folder | Jurisdiction | Year | Profile highlights | CSV rows |
|---|---|---|---|---|---|
| 1 | `quebec_sole_prop/` | `CA-QC` | 2025 | GST and QST registered, home office at 10%, CCA enabled with one laptop | 15 |
| 2 | `ontario_sole_prop/` | `CA-ON` | 2025 | HST registered, home office at 10%, CCA not enabled | 10 |

Each folder is a complete workspace: `fisca-profile.json` plus `transactions.csv` at the folder root. A workspace made with `fisca init` keeps its CSV at `inputs/transactions.csv` instead; fisca looks there first and falls back to the root file.

## Run the Quebec example end to end

From the repository root:

```bash
fisca doctor
fisca jurisdictions
fisca forms --jurisdiction CA-QC --year 2025

fisca check examples/quebec_sole_prop
fisca compute examples/quebec_sole_prop --json
fisca workbook examples/quebec_sole_prop --out quebec-review.xlsx

fisca privacy-scan examples/quebec_sole_prop examples/ontario_sole_prop
```

## Run the Ontario example end to end

```bash
fisca forms --jurisdiction CA-ON --year 2025

fisca check examples/ontario_sole_prop
fisca compute examples/ontario_sole_prop --json
fisca workbook examples/ontario_sole_prop --out ontario-review.xlsx
```

`fisca check` on either example reports 0 `error` and 0 `warning` flags. It lists only `info` flags, such as credits that fisca does not model.

Output paths stay inside the workspace, so the workbooks land at `examples/quebec_sole_prop/quebec-review.xlsx` and `examples/ontario_sole_prop/ontario-review.xlsx`. Delete them when you are done, and do not commit them.

## What the examples exercise

| # | Feature | Quebec | Ontario |
|---|---|---|---|
| 1 | Consulting revenue with sales tax collected | 5 invoices, $60,000 total, GST 5% and QST 9.975% | 4 invoices, $70,000 total, HST 13% |
| 2 | Ordinary expenses with input tax credits | 10 expense rows, $4,510 total: supplies, software, hosting, fees, office, advertising | 6 expense rows, $2,980 total: software, supplies, fees |
| 3 | Mixed personal and business use (`business_share`) | Internet at 50%, phone at 80% | Internet at 60% |
| 4 | Meals and entertainment limits | 50% plus the TP-80 sales-based cap | 50% |
| 5 | Tax-exempt purchase | $500 insurance premium, no GST or QST | $450 insurance premium, no HST |
| 6 | Home office (profile `home_office_details`, 10% share) | Heating $600, electricity $1,200, insurance $600, rent $18,000 | Heating $800, electricity $1,000, rent $24,000 |
| 7 | Capital asset (profile `capital_assets`) | Laptop, class 50, $2,000, acquired 2025-02-10 | None (`cca_enabled` is `false`) |

Home office amounts are whole-home annual totals; fisca applies the 10% share. Quebec workbooks also show the TP-80 50% limit on costs other than heating and electricity.

## File formats

### `fisca-profile.json`

A flat JSON object (schema version 1). Write amounts as strings, for example `"600.00"`, so they load as exact decimals.

| # | Key | Meaning |
|---|---|---|
| 1 | `schema_version` | Profile format version: `1` |
| 2 | `jurisdiction` | Jurisdiction code, for example `CA-QC` or `CA-ON` (see `fisca jurisdictions`) |
| 3 | `tax_year` | Tax year; must be a year that jurisdiction supports |
| 4 | `filing_type` | `sole_proprietor` or `individual` |
| 5 | `gst_hst_qst_registered` | `true` when registered for GST/HST (and QST in Quebec) |
| 6 | `home_office` | `true` to claim business use of home |
| 7 | `vehicle` | `true` when you claim vehicle expenses |
| 8 | `cca_enabled` | `true` to claim capital cost allowance on `capital_assets` |
| 9 | `multi_currency` | `true` when some rows are in a foreign currency |
| 10 | `harness` | `claude`, `codex`, `gemini`, `cursor`, `opencode`, `local-ollama`, or `standalone-cli` |
| 11 | `disclaimer_accepted` | `true` once you accept the disclaimer |
| 12 | `created_at` | Date or timestamp the profile was created |
| 13 | `other_income` | Optional. Other income for the year (amount string) |
| 14 | `instalments_paid` | Optional. Tax instalments already paid (amount string) |
| 15 | `home_office_details` | Optional object: `business_share` (0 to 1) plus whole-home annual `heating`, `electricity`, `insurance`, `maintenance`, `rent`, `mortgage_interest`, `property_taxes`, `condo_fees`, `other` |
| 16 | `capital_assets` | Optional list. Each asset has `description`, `cca_class` (`8`, `10`, `10.1`, `12`, `50`, or `54`), `cost`, `opening_ucc`, `disposal_proceeds`, `business_share` (0 to 1), `acquisition_date` (`YYYY-MM-DD`), and `aiip` (`true` or `false`) |

The profile never needs a SIN, birth date, address, or bank details. Do not add them.

### `transactions.csv`

One row per invoice, receipt, or annual total. The examples use exactly this header, in this order:

```
date,description,amount,kind,category,currency,fx_rate,business_share,gst,qst,hst,receipt,notes
```

| # | Column | Meaning |
|---|---|---|
| 1 | `date` | Date, `YYYY-MM-DD` (or `YYYY/MM/DD`). Rows outside the profile's tax year are excluded with a warning |
| 2 | `description` | Plain description. Never put a SIN, card, or account number here |
| 3 | `amount` | Amount **before** sales tax, as a plain decimal. Zero is rejected; a negative amount is treated as a refund |
| 4 | `kind` | `income` or `expense` |
| 5 | `category` | A category key from the table below |
| 6 | `currency` | Three-letter code; blank means `CAD` |
| 7 | `fx_rate` | Rate to CAD. Required for non-CAD rows; ignored for CAD rows |
| 8 | `business_share` | Business-use share, 0 to 1 (or a percentage such as `60%`). Blank means 1 |
| 9 | `gst`, `qst`, `hst` | Sales tax charged or paid on the row (`0.00` if none) |
| 10 | `receipt` | Receipt or invoice reference. An expense without one gets a `missing_receipt` warning |
| 11 | `notes` | Optional free text for your reviewer |

Categories and the T2125 line each one maps to:

| # | Category | Kind | T2125 line |
|---|---|---|---|
| 1 | `sales`, `fees`, `other_income` | `income` | 8000 |
| 2 | `advertising` | `expense` | 8521 |
| 3 | `meals` | `expense` | 8523 (50% limit) |
| 4 | `insurance` | `expense` | 8690 |
| 5 | `office` | `expense` | 8810 |
| 6 | `supplies` | `expense` | 8811 |
| 7 | `professional_fees` | `expense` | 8860 |
| 8 | `rent` | `expense` | 8910 |
| 9 | `utilities`, `telephone`, `internet` | `expense` | 9220 |
| 10 | `software`, `other` | `expense` | 9270 |
| 11 | `vehicle` | `expense` | 9281 |

An unknown category becomes `other` (or `other_income`) with a warning. There are no `capital` or `home_office` rows: capital assets go in the profile `capital_assets` list, and home costs go in `home_office_details`.

fisca also reads a `.json` transactions file: a list of objects with the same keys, or an object with a `transactions` list.
