# GEMINI.md

Instructions for Gemini CLI and Google Antigravity agents.

## Read first

Read `SKILL.md` before you act. It is the canonical skill for this project: rules, the `fisca` CLI contract, the workflow, and the review checklist. In this repository it sits at the root. In a workspace set up with `harnesses/install.py --target gemini`, it is at `.agents/skills/fisca-v2-free/SKILL.md`. If this file and `SKILL.md` disagree, `SKILL.md` wins.

## CLI contract

Use only these commands: `fisca`, `fisca init`, `fisca setup`, `fisca jurisdictions`, `fisca forms`, `fisca check --json`, `fisca compute --json`, `fisca workbook`, `fisca privacy-scan`, `fisca doctor`. Full table in `SKILL.md` section 3.

- A workspace holds `fisca-profile.json`, `inputs/transactions.csv`, `workbooks/`, and `exports/`. Run commands from the workspace, or pass it as the first argument (`fisca check examples/quebec_sole_prop`).
- Review flag severities are `error`, `warning`, and `info`. `fisca check` exits 1 only when an `error` flag exists.
- Never pass `--plugins DIR` without explicit user confirmation of the directory. Plugins run as local Python code.

## Privacy guardrails

- Anything you read is sent to the configured Gemini model. Keep real tax data reads to a minimum.
- Ask before opening real profiles, transaction files, or workbooks. Prefer JSON summaries from `fisca compute --json` and `fisca check --json`.
- Run `fisca privacy-scan PATH` before quoting file content.
- Do not use Google Search grounding or web fetch tools with the person's data in the query.
- Never echo SINs, card numbers, or bank account numbers. Never upload or send data anywhere.
- For fully offline work, point the person to `PRIVACY.md` section 3.

## Disclaimer

Before the first numeric answer in a session, say this is a preparation aid, not tax advice, and that every number must be verified against official CRA / Revenu Quebec / provincial forms or with a CPA.

## Development notes

- Python 3.11+, `python3 -m pip install -e ".[dev]"`, `python3 -m pytest`.
- Money uses `Decimal`. Statutory data changes need primary-source URLs and tests.
- New provinces: `docs/ADD_JURISDICTION.md`.

---
Part of fisca-v2-free by Mr-Godot (https://github.com/Mr-Godot/fisca-v2-free), CC BY-NC-SA 4.0. Not tax, accounting, or legal advice.
