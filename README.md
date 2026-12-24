# fisca-v2-free

**Local-first Canadian bookkeeping and tax preparation review for sole proprietors.** One small CLI, an Excel review workbook, verified statutory tables for Canada (federal), Quebec, and Ontario, and one agent skill that works with any AI model harness, or with no AI at all.

[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/code-PolyForm%20Noncommercial%201.0.0-blue)](LICENSE)
[![License: CC BY-NC-SA 4.0](https://img.shields.io/badge/docs%20%26%20data-CC%20BY--NC--SA%204.0-lightgrey)](LICENSES/CC-BY-NC-SA-4.0.txt)
[![Not tax advice](https://img.shields.io/badge/disclaimer-not%20tax%20advice-red)](DISCLAIMER.md)
[![Local first](https://img.shields.io/badge/privacy-local%20first-green)](PRIVACY.md)

> **Disclaimer.** fisca-v2-free is a preparation and review aid. It is **not** tax, accounting, or legal advice, and its authors are not CPAs, accountants, or lawyers. Rates and form lines change every year. **You must verify every number** against official CRA, Revenu Quebec, and provincial publications, or with a qualified CPA. Read [DISCLAIMER.md](DISCLAIMER.md).
>
> **License.** Free for personal, educational, and noncommercial use, including preparing your own return. Commercial use (accounting practices, paid tax preparation, paid SaaS, paid redistribution) needs a separate license. Attribution is required. See [LICENSE](LICENSE) and [NOTICE](NOTICE).

**Estimator only:** this package estimates tax. It does not prepare a complete return, so do not file from its figures.

## What it does

- Turns a simple transactions CSV and a profile into categorized income, expenses, capital cost allowance (CCA), home office, and GST/HST/QST totals.
- Estimates federal, Quebec, and Ontario income tax, CPP/QPP, and QPIP from bundled statutory tables, with an official source link on every table.
- Maps amounts to the lines of T2125, T1, Schedule 8, GST34, TP-80, TP-1, FPZ-500, and ON428.
- Builds an Excel review workbook so you (or your CPA) can check every number.
- Scans files for personal information before you share them.

It never files anything and never sends your data anywhere.

## Quickstart

Install in 3 commands (Python 3.11 or newer):

```bash
git clone https://github.com/Mr-Godot/fisca-v2-free.git
cd fisca-v2-free
python3 -m pip install -e .
```

Then run either:

```bash
fisca          # intro screen with next steps
fisca setup    # local browser configurator on 127.0.0.1
```

Try the synthetic example in under a minute:

```bash
fisca check examples/quebec_sole_prop
fisca workbook examples/quebec_sole_prop --out quebec-review.xlsx
```

The workbook lands inside the example folder, at `examples/quebec_sole_prop/quebec-review.xlsx`, because every output path stays inside its workspace. Delete it when you are done; do not commit it.

Full walkthrough: [docs/QUICKSTART.md](docs/QUICKSTART.md).

## The CLI at a glance

| # | Command | What it does |
|---|---|---|
| 1 | `fisca init DIR` | Create a private workspace: `fisca-profile.json`, `inputs/transactions.csv`, `workbooks/`, `exports/` |
| 2 | `fisca setup DIR` | Fill in your profile in a local browser page |
| 3 | `fisca jurisdictions` | List supported jurisdictions and years |
| 4 | `fisca forms --jurisdiction CA-QC --year 2025` | Show official forms, key lines, and links |
| 5 | `fisca check [WORKSPACE] --json` | Validate inputs and list review flags (`error`, `warning`, `info`) |
| 6 | `fisca compute [WORKSPACE] --json` | Compute totals and estimates |
| 7 | `fisca workbook [WORKSPACE] --out workbooks/review-2025.xlsx` | Build the review workbook |
| 8 | `fisca privacy-scan PATH [PATH ...]` | Find identifiers and secrets before sharing |
| 9 | `fisca doctor` | Check your installation |

`WORKSPACE` defaults to the current folder. Inside a workspace, `--transactions` defaults to `inputs/transactions.csv`. The full contract is in [SKILL.md](SKILL.md) section 3.

## Supported jurisdictions

| # | Code | Jurisdiction | Tax years | Forms |
|---|---|---|---|---|
| 1 | `CA-FED` | Canada, federal (CRA) | 2018 to 2025 | T1, T2125, Schedule 8, GST34 |
| 2 | `CA-QC` | Quebec (Revenu Quebec) | 2018 to 2025 | TP-1, TP-80, FPZ-500 |
| 3 | `CA-ON` | Ontario (CRA ON428) | 2024 to 2025 | ON428 |

Want British Columbia, Alberta, Nova Scotia, or another province or territory? Follow [docs/ADD_JURISDICTION.md](docs/ADD_JURISDICTION.md). Reference for every bundled rule: [docs/LAWS_AND_FORMS.md](docs/LAWS_AND_FORMS.md).

## Works with any AI harness, or none

| # | Harness | Entry file | Install |
|---|---|---|---|
| 1 | Claude Code | `CLAUDE.md`, `SKILL.md` | `python3 harnesses/install.py --target claude --global` |
| 2 | OpenAI Codex | `AGENTS.md` | `python3 harnesses/install.py --target codex --project DIR` |
| 3 | Gemini CLI / Antigravity | `GEMINI.md` | `python3 harnesses/install.py --target gemini --project DIR` |
| 4 | Cursor | `.cursor/rules/fisca.mdc` | `python3 harnesses/install.py --target cursor --project DIR` |
| 5 | OpenCode, Goose, Amp | `AGENTS.md` | `python3 harnesses/install.py --target opencode --project DIR` |
| 6 | Windsurf, Aider | `AGENTS.md` / `SKILL.md` | See [docs/HARNESSES.md](docs/HARNESSES.md) |
| 7 | Local models (Ollama, LM Studio, llama.cpp) | Any of the above | See [docs/HARNESSES.md](docs/HARNESSES.md) |
| 8 | No AI at all | The CLI | Every feature works standalone |

Every entry file points to the same [SKILL.md](SKILL.md), so behaviour and safety rules are identical everywhere. Details: [harnesses/README.md](harnesses/README.md).

## Privacy-first guarantee

- Zero analytics, zero telemetry, zero crash reporting, zero outbound network calls by default.
- Your files stay in folders you choose. There are no accounts.
- Built-in masking of SIN, card, and bank account numbers, plus `fisca privacy-scan`.
- Workbooks contain literal values only, never formulas.
- If you use a cloud AI model, what you send it follows that provider's policy. You can stay fully offline with the standalone CLI or a local model.

Read [PRIVACY.md](PRIVACY.md), [SECURITY.md](SECURITY.md), and [DISCLAIMER.md](DISCLAIMER.md).

## Documentation

| # | Guide | For |
|---|---|---|
| 1 | [QUICKSTART](docs/QUICKSTART.md) | Your first workbook in 5 minutes |
| 2 | [WORKFLOW](docs/WORKFLOW.md) | The full yearly process |
| 3 | [WORKBOOK_GUIDE](docs/WORKBOOK_GUIDE.md) | Every tab of the review workbook |
| 4 | [HARNESSES](docs/HARNESSES.md) | Setup and prompt recipes per AI harness |
| 5 | [LAWS_AND_FORMS](docs/LAWS_AND_FORMS.md) | Bundled rules and official links |
| 6 | [ADD_JURISDICTION](docs/ADD_JURISDICTION.md) | Adding a province or territory |
| 7 | [ARCHITECTURE](docs/ARCHITECTURE.md) | Data flow and trust boundaries |
| 8 | [SECURITY_AND_PRIVACY](docs/SECURITY_AND_PRIVACY.md) | Threat model and safe AI use |
| 9 | [FAQ](docs/FAQ.md) | Common questions |
| 10 | [examples/](examples/README.md) | Synthetic Quebec and Ontario examples |

## How to cite

Cite with [CITATION.cff](CITATION.cff) (GitHub shows a "Cite this repository" button), or use:

> Mr-Godot. *fisca-v2-free* (Version 2.0.0) [Computer software]. https://github.com/Mr-Godot/fisca-v2-free

Attribution formats for forks, articles, and AI skills are in [NOTICE](NOTICE).

## Contributing

Issues and pull requests are welcome. Please use only synthetic data (the "Alex Example" persona), cite a primary source for every statutory number, and never include real tax information.
