# Quickstart: your first workbook in 5 minutes

This walkthrough uses the bundled synthetic Quebec example, so you can learn the whole flow without touching real data.

> Not tax advice. Every number fisca produces is an estimate for your review. See [DISCLAIMER.md](../DISCLAIMER.md).

## Minute 1: install

You need Python 3.11 or newer.

```bash
git clone https://github.com/Mr-Godot/fisca-v2-free.git
cd fisca-v2-free
python3 -m pip install -e .
```

Tip: use a virtual environment (`python3 -m venv .venv` then `source .venv/bin/activate`) to keep things tidy.

## Minute 2: check the install

```bash
fisca
fisca doctor
```

`fisca` shows the intro screen. `fisca doctor` checks Python, dependencies, and the bundled tax tables. Fix anything it reports before you continue.

## Minute 3: look around

```bash
fisca jurisdictions
fisca forms --jurisdiction CA-QC --year 2025
```

You will see the supported jurisdictions and years, then the federal and Quebec forms (T1, T2125, Schedule 8, GST34, TP-1, TP-80, FPZ-500) with their key lines and official links.

Open `examples/quebec_sole_prop/` in a text editor. It belongs to the fictional Alex Example:

- `transactions.csv` has 15 rows: 5 consulting invoices and 10 everyday expenses, each expense with a synthetic receipt number.
- `fisca-profile.json` holds the rest: GST and QST registration, the home office costs (10% business share), and a $2,000 laptop in the `capital_assets` list.

## Minute 4: check and compute

```bash
fisca check examples/quebec_sole_prop
fisca compute examples/quebec_sole_prop --json
```

The first argument is the workspace folder. fisca reads `fisca-profile.json` from it, and the transactions from `inputs/transactions.csv` or, as in the examples, `transactions.csv` at the folder root.

`check` lists review flags with a severity of `error`, `warning`, or `info`. The example gives only `info` flags, such as notes about credits that fisca does not model. `compute` returns JSON with gross income, expenses, CCA, home office, net business income, QPP and QPIP, estimated income tax, and GST/QST totals.

## Minute 5: build the workbook

```bash
fisca workbook examples/quebec_sole_prop --out quebec-review.xlsx
```

Every output path stays inside the workspace, so the file lands at `examples/quebec_sole_prop/quebec-review.xlsx`. Open it. Start with `README_DISCLAIMER`, then `SUMMARY`, then work through `REVIEW`. Each tab is explained in [WORKBOOK_GUIDE.md](WORKBOOK_GUIDE.md). Delete the file when you are done; do not commit it.

## Next: your own data

```bash
fisca init ~/tax-2025
fisca setup ~/tax-2025
```

`fisca init` creates a private workspace outside the repository: `fisca-profile.json`, `inputs/transactions.csv` (a header-only template), and the folders `inputs/`, `workbooks/`, and `exports/`. `fisca setup` opens a local page at `http://127.0.0.1:<port>/#t=<token>` to fill in your profile. With `--no-browser`, copy the full URL it prints, including the `#t=` part. Then follow [WORKFLOW.md](WORKFLOW.md) for the full yearly process.

Want an AI assistant to help? See [HARNESSES.md](HARNESSES.md), and read [PRIVACY.md](../PRIVACY.md) first.
