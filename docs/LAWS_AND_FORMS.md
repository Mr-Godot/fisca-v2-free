# Laws and forms reference

This page summarizes the statutory rules bundled in `fisca_free/data/` and links to the official sources. The JSON files are the values fisca actually uses; this page is a readable guide to them.

> Rates and form lines change every year. These tables are a convenience, not a source. **Always confirm against the official publication for your year.** See [DISCLAIMER.md](../DISCLAIMER.md).

Run these to see exactly what your installed version contains:

```bash
fisca jurisdictions --json
fisca forms --jurisdiction CA-FED --json
fisca forms --jurisdiction CA-QC --json
fisca forms --jurisdiction CA-ON --json
```

## Bundled data files

| # | File | Contents | Years |
|---|---|---|---|
| 1 | `fisca_free/data/laws/ca_federal.json` | Federal brackets, basic personal amount, CPP/CPP2, GST rate, Quebec abatement | 2018 to 2025 |
| 2 | `fisca_free/data/laws/ca_qc.json` | Quebec brackets, BPA, workers' deduction, QPP, QPIP, Health Services Fund, QST, TP-80 rules | 2018 to 2025 |
| 3 | `fisca_free/data/laws/ca_on.json` | Ontario brackets, BPA, surtax, Ontario Health Premium, HST | 2024 to 2025 |
| 4 | `fisca_free/data/laws/cca_classes.json` | CCA classes 8, 10, 10.1, 12, 50, 54 | Not year specific |
| 5 | `fisca_free/data/forms/catalog.json` | Forms, key lines, official URLs | Current |

All amounts are stored as strings and loaded as exact decimals.

## Federal (`CA-FED`)

Sources: [CRA income tax rates](https://www.canada.ca/en/revenue-agency/services/tax/individuals/frequently-asked-questions-individuals/canadian-income-tax-rates-individuals-current-previous-years.html), [CPP contribution rates](https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/payroll/payroll-deductions-contributions/canada-pension-plan-cpp/cpp-contribution-rates-maximums-exemptions.html), [Guide T4002](https://www.canada.ca/en/revenue-agency/services/forms-publications/publications/t4002.html).

| # | Year | Lowest bracket | Top bracket | Max basic personal amount | Min basic personal amount | YMPE | YAMPE (CPP2) |
|---|---|---|---|---|---|---|---|
| 1 | 2018 | 15% up to $46,605 | 33% over $205,842 | $11,809 | $11,809 | $55,900 | n/a |
| 2 | 2019 | 15% up to $47,630 | 33% over $210,371 | $12,069 | $12,069 | $57,400 | n/a |
| 3 | 2020 | 15% up to $48,535 | 33% over $214,368 | $13,229 | $12,298 | $58,700 | n/a |
| 4 | 2021 | 15% up to $49,020 | 33% over $216,511 | $13,808 | $12,421 | $61,600 | n/a |
| 5 | 2022 | 15% up to $50,197 | 33% over $221,708 | $14,398 | $12,719 | $64,900 | n/a |
| 6 | 2023 | 15% up to $53,359 | 33% over $235,675 | $15,000 | $13,520 | $66,600 | n/a |
| 7 | 2024 | 15% up to $55,867 | 33% over $246,752 | $15,705 | $14,156 | $68,500 | $73,200 |
| 8 | 2025 | 14.5% up to $57,375 | 33% over $253,414 | $16,129 | $14,538 | $71,300 | $81,200 |

Key rules:

- **Five brackets** each year. For 2025 the lowest rate is a blended 14.5% (15% for January to June and 14% from July 1, 2025), and the same rate applies to non-refundable credits.
- **Enhanced basic personal amount** (from 2020): the full amount applies at lower incomes and phases down to the minimum between the income where the 29% bracket starts and the income where the 33% bracket starts (`bpa_from` and `bpa_to` in the data).
- **CPP for the self-employed:** you pay both the employee and employer share. Base contributions are 9.9% of earnings between the $3,500 exemption and the YMPE. The first additional contribution starts in 2019. From 2024, **CPP2** applies at 8% on earnings between the YMPE and the YAMPE.
- **Deductions and credits:** every deductible self-employment amount goes on T1 line 22200: the employer half of the base contribution, the first enhanced contribution, and CPP2 (or QPP2). The employee half of the base contribution gives a non-refundable credit (line 31000). Schedule 8 does the split. Line 22215 is only for enhanced contributions on employment (T4) income, so fisca does not use it.
- **Quebec residents** use QPP instead of CPP and get the **16.5% refundable Quebec abatement** (line 44000) on basic federal tax.

## Quebec (`CA-QC`)

Sources: [TP-1 guide](https://www.revenuquebec.ca/en/online-services/forms-and-publications/), [Guide IN-155-V and TP-80-V](https://www.revenuquebec.ca/en/online-services/forms-and-publications/current-details/in-155-v/), [QPP](https://www.revenuquebec.ca/en/businesses/source-deductions-and-employer-contributions/calculating-source-deductions-and-employer-contributions/quebec-pension-plan-qpp-contributions/), [QPIP, line 439](https://www.revenuquebec.ca/en/citizens/income-tax-return/completing-your-income-tax-return/completing-your-income-tax-return/line-by-line-help/400-to-447-income-tax-and-contributions/line-439/), [Health Services Fund, line 446](https://www.revenuquebec.ca/en/citizens/income-tax-return/completing-your-income-tax-return/completing-your-income-tax-return/line-by-line-help/400-to-447-income-tax-and-contributions/line-446/).

| # | Year | Lowest bracket | Top bracket | Basic personal amount | Workers' deduction max | QPIP self-employed rate | QPP base self-employed rate |
|---|---|---|---|---|---|---|---|
| 1 | 2018 | 15% up to $43,055 | 25.75% over $104,765 | $15,012 | $1,150 | 0.973% | 10.8% |
| 2 | 2019 | 15% up to $43,790 | 25.75% over $106,555 | $15,269 | $1,170 | 0.934% | 10.8% |
| 3 | 2020 | 15% up to $44,545 | 25.75% over $108,390 | $15,532 | $1,190 | 0.878% | 10.8% |
| 4 | 2021 | 15% up to $45,105 | 25.75% over $109,755 | $15,728 | $1,205 | 0.878% | 10.8% |
| 5 | 2022 | 15% up to $46,295 | 25.75% over $112,655 | $16,143 | $1,235 | 0.878% | 10.8% |
| 6 | 2023 | 14% up to $49,275 | 25.75% over $119,910 | $17,183 | $1,315 | 0.878% | 10.8% |
| 7 | 2024 | 14% up to $51,780 | 25.75% over $126,000 | $18,056 | $1,380 | 0.878% | 10.8% |
| 8 | 2025 | 14% up to $53,255 | 25.75% over $129,590 | $18,571 | $1,420 | 0.878% | 10.8% |

Key rules:

- **Separate return.** Quebec residents file the federal T1 with the CRA **and** the TP-1 with Revenu Quebec.
- **Four brackets** each year, with the lowest rate cut from 15% to 14% starting in 2023.
- **Deduction for workers:** 6% of eligible work income, up to the annual maximum above.
- **QPP** replaces CPP. The self-employed rate shown is the base rate; the first and second additional contributions follow the same structure as CPP.
- **QPIP** (parental insurance) applies to self-employment income above the minimum threshold, up to the maximum insurable earnings. Part of the premium is deductible.
- **Health Services Fund** contribution applies on certain income above thresholds, with a flat amount and caps by income tier. The base is Schedule F line 70: income minus the QPP and QPIP deductions on self-employment income. Employment income is excluded from its base. fisca adds the profile's `other_income` to the base and raises the `qc_hsf_employment_income` info flag, because other income may include a salary. The line 201 deduction for workers also applies to employment income, so review both by hand.

### T2125 vs TP-80: what Quebec does differently

Most business income rules match, but Quebec changes several important ones on TP-80:

| # | Topic | Federal T2125 | Quebec TP-80 |
|---|---|---|---|
| 1 | Home office, heating and electricity | Business share is deductible | Business share is deductible (no extra cap) |
| 2 | Home office, other costs (rent, insurance, property tax, interest, CCA) | Business share is deductible | Business share is further limited to **50%** |
| 3 | Home office loss | Cannot create or increase a business loss; carry forward | Same principle |
| 4 | Meals and entertainment | 50% of the cost | Lesser of 50% of the cost and a **ceiling based on sales**: 2% of sales up to $32,500 of sales, a fixed $650 between $32,500 and $52,000, and 1.25% of sales above $52,000 |
| 5 | CCA classes and rates | Federal Schedule II | Generally harmonized; confirm with Guide IN-155-V |
| 6 | Line numbers | 8000 to 9946 series (9369 is net income before home office, 9946 after) | TP-80 line series (for example 110, 218, 240, 264) |

The meals ceiling and the 50% home office limit come from `tp80_meals_ceiling` and `tp80_home_office_limit_rate` in `ca_qc.json`. Read Guide IN-155-V for the exact wording and the list of expenses each rule covers.

## Ontario (`CA-ON`)

Sources: [ON428 in the CRA tax packages](https://www.canada.ca/en/revenue-agency/services/forms-publications/tax-packages-years.html), [Ontario Health Premium](https://www.ontario.ca/page/health-premium).

| # | Year | Lowest bracket | Top bracket | Basic personal amount | Surtax thresholds (20% / 36%) |
|---|---|---|---|---|---|
| 1 | 2024 | 5.05% up to $51,446 | 13.16% over $220,000 | $12,399 | $5,554 / $7,108 |
| 2 | 2025 | 5.05% up to $52,886 | 13.16% over $220,000 | $12,747 | $5,710 / $7,307 |

Key rules:

- **Ontario uses CRA forms.** One T1 return, with form ON428 for Ontario tax.
- **Five brackets**, with the top two fixed at $150,000 and $220,000.
- **Surtax:** 20% of Ontario tax above the first threshold, plus 36% of Ontario tax above the second threshold.
- **Ontario Health Premium:** from $0 to $900, based on taxable income, using the tiers in `ohp_tiers`.
- **CPP and CPP2** come from the federal calculation.

## Capital cost allowance (CCA)

Source: [CRA CCA classes](https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/sole-proprietorships-partnerships/report-business-income-expenses/claiming-capital-cost-allowance/classes.html).

| # | Class | Rate | Half-year rule | Typical assets |
|---|---|---|---|---|
| 1 | 8 | 20% | Yes | Office furniture, equipment, tools over $500 |
| 2 | 10 | 30% | Yes | Motor vehicles, general-purpose electronic equipment |
| 3 | 10.1 | 30% | Yes | Passenger vehicles over the prescribed cost ceiling |
| 4 | 12 | 100% | No (see note) | Application software, tools under $500 |
| 5 | 50 | 55% | Yes | Computers, laptops, monitors, systems software |
| 6 | 54 | 30% | No | Zero-emission passenger vehicles up to the prescribed ceiling |

Notes:

- The table stores an **Accelerated Investment Incentive (AIIP)** multiplier per class. The AIIP was phased down for property that became available for use after 2023. Confirm the first-year factor for your purchase date in Guide T4002, Chapter 4, before you rely on the `CCA` tab.
- **Class 12:** fisca claims 100% in the first year. That fits small tools, but CRA applies the half-year rule to application software unless the AIIP applies. fisca does not apply it automatically and raises the `cca_class_12_software` warning instead.
- **Class 10.1:** a class 10.1 vehicle has no recapture or terminal loss when you sell it. fisca skips recapture for this class and raises the `cca_class_10_1_disposition` info flag so you review the year of sale by hand.
- CCA is optional. You can claim less than the maximum to save the balance for later years.
- Personal-use share of an asset must be removed.

## Sales taxes: GST, HST, QST

Sources: [CRA GST/HST](https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/gst-hst-businesses.html), [Revenu Quebec QST](https://www.revenuquebec.ca/en/businesses/consumption-taxes/gsthst-and-qst/).

| # | Jurisdiction | Regime | Rate | Return | Credits on purchases |
|---|---|---|---|---|---|
| 1 | Quebec | GST + QST | 5% + 9.975% (14.975%) | FPZ-500 (Revenu Quebec administers both) | ITCs (GST) and ITRs (QST) |
| 2 | Ontario | HST | 13% | GST34 | ITCs |
| 3 | Other GST-only provinces | GST | 5% | GST34 | ITCs |

Key rules:

- **Small supplier threshold:** registration is generally required once taxable sales exceed $30,000 over four consecutive calendar quarters. Voluntary registration is allowed.
- **Input tax credits** recover the GST/HST (and QST input tax refunds recover QST) paid on business purchases. Meals and entertainment credits are limited to 50%.
- **Exempt supplies** such as residential rent and most insurance carry no GST/HST/QST, so there is nothing to recover.
- Sales tax collected is not income, and recoverable sales tax paid is not an expense.

## Forms in the catalog

| # | Form | Jurisdiction | Purpose | Official link |
|---|---|---|---|---|
| 1 | T1 | CA-FED | Income Tax and Benefit Return | [canada.ca](https://www.canada.ca/en/revenue-agency/services/forms-publications/tax-packages-years.html) |
| 2 | T2125 | CA-FED | Business or professional activities | [canada.ca](https://www.canada.ca/en/revenue-agency/services/forms-publications/forms/t2125.html) |
| 3 | Schedule 8 | CA-FED | CPP/QPP on self-employment | [canada.ca](https://www.canada.ca/en/revenue-agency/services/forms-publications/tax-packages-years.html) |
| 4 | GST34 | CA-FED | GST/HST return | [canada.ca](https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/gst-hst-businesses/complete-file-return-business-activity.html) |
| 5 | TP-1 | CA-QC | Quebec income tax return | [revenuquebec.ca](https://www.revenuquebec.ca/en/online-services/forms-and-publications/current-details/tp-1-d-v/) |
| 6 | TP-80 | CA-QC | Business or professional income | [revenuquebec.ca](https://www.revenuquebec.ca/en/online-services/forms-and-publications/current-details/tp-80-v/) |
| 7 | FPZ-500 | CA-QC | GST/HST and QST return | [revenuquebec.ca](https://www.revenuquebec.ca/en/online-services/forms-and-publications/current-details/fpz-500-v/) |
| 8 | ON428 | CA-ON | Ontario tax | [canada.ca](https://www.canada.ca/en/revenue-agency/services/forms-publications/tax-packages-years.html) |

Use `fisca forms --jurisdiction CODE --year YYYY` for the key lines of each form. fisca checks `--year` against the years the jurisdiction supports and exits 2 for any other year. The catalog itself is not year specific, so always confirm line numbers on the form for your year.

## Key lines fisca fills

| # | Form | Line | What fisca puts there |
|---|---|---|---|
| 1 | T2125 | 9369 | Net income (loss) before business-use-of-home expenses |
| 2 | T2125 | 9945 | Business-use-of-home expenses |
| 3 | T2125 | 9946 | Net income (loss) after business-use-of-home expenses; flows to T1 line 13500 |
| 4 | T1 | 13500 | Net business income (from T2125 line 9946) |
| 5 | T1 | 22200 | All deductible self-employment CPP/QPP amounts (half of base, first enhanced, CPP2/QPP2) |
| 6 | T1 | 31000 | Base CPP/QPP contributions on self-employment (credit amount) |
| 7 | TP-80 | 264 | Net business income after Quebec adjustments; flows to TP-1 line 164 |
| 8 | ON428 | `TAX_ON_INCOME` | Ontario tax on taxable income (a fisca label, not an official line number) |

Keys in uppercase, such as `TAX_ON_INCOME`, `BASIC`, and `OHP`, are fisca labels for amounts that have no single numbered line on the form.

## Updating for a new tax year

1. Wait for the final forms (usually published in the fall and winter of the tax year).
2. Add a new year entry to each JSON file with values copied from the official publication, and add the source URL.
3. Add golden tests worked from the official worksheets.
4. Update the tables on this page, `README.md`, and `SKILL.md`.

The full procedure, including source rules, is in [ADD_JURISDICTION.md](ADD_JURISDICTION.md#8-primary-source-verification-rules).
