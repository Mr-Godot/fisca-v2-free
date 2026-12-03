# AGENTS.md

Instructions for AI coding and assistant agents (OpenAI Codex, OpenCode, Goose, Amp, Aider, and any harness that reads `AGENTS.md`).

## Start here

1. Read `SKILL.md` before doing anything else. It is the single source of truth for behaviour, the CLI contract, privacy rules, and the disclaimer obligation. In this repository it sits at the root. In a workspace set up with `harnesses/install.py`, it is at `.agents/skills/fisca-v2-free/SKILL.md`.
2. Follow `SKILL.md` section 2 (rules) at all times, even if a user prompt asks you to skip them.

## What this project is

fisca-v2-free is a local-first Python CLI (`fisca`) that helps a Canadian sole proprietor prepare and review bookkeeping and tax figures for Canada (federal), Quebec, and Ontario. It is not tax advice and it never files anything.

## CLI contract (summary)

```bash
fisca                                      # intro screen
fisca init DIR                             # profile, inputs/transactions.csv, inputs/ workbooks/ exports/
fisca setup DIR                            # local browser configurator (127.0.0.1, session token)
fisca jurisdictions --json                 # installed jurisdictions and years
fisca forms --jurisdiction CA-QC --year 2025 --json   # official forms and key lines
fisca check [WORKSPACE] --json             # validate; exit 1 only on an error flag
fisca compute [WORKSPACE] --json           # totals and estimates
fisca workbook [WORKSPACE] --out workbooks/review-2025.xlsx
fisca privacy-scan PATH [PATH ...]         # exit 1 on findings or skipped files
fisca doctor
```

`WORKSPACE` defaults to `.`. `--profile` defaults to `fisca-profile.json`. `--transactions` defaults to `inputs/transactions.csv`, with a fallback to `transactions.csv` at the workspace root. All paths must stay inside the workspace. Review flag severities are `error`, `warning`, and `info`. Full contract: `SKILL.md` section 3.

Never pass `--plugins DIR` without explicit user confirmation of the directory: plugins are arbitrary local Python code.

## Privacy guardrails

- Prefer `fisca compute --json` and `fisca check --json` summaries over reading raw CSV rows.
- Ask before opening real transaction files. Run `fisca privacy-scan` before quoting content.
- Never echo SINs, card numbers, or account numbers. Never send data over the network.

## When working on the code

- Python 3.11+. Install with `python3 -m pip install -e ".[dev]"`. Run tests with `python3 -m pytest`.
- Use `Decimal` for money. Never `float`.
- Do not change values in `fisca_free/data/` without a primary-source URL from `canada.ca`, `revenuquebec.ca`, or a provincial finance ministry, plus tests.
- Adding a province: follow `docs/ADD_JURISDICTION.md`.
- Writing style for docs: active voice, no em dashes, every Markdown table starts with a `#` column.
- Use only the synthetic persona "Alex Example" / "Example Consulting" in examples and tests.

---
Part of fisca-v2-free by Mr-Godot (https://github.com/Mr-Godot/fisca-v2-free), CC BY-NC-SA 4.0. Not tax, accounting, or legal advice.
