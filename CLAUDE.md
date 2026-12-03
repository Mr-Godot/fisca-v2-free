# CLAUDE.md

Instructions for Claude Code in this repository.

## Read first

@SKILL.md

`SKILL.md` is the canonical skill. Follow its rules, CLI contract, workflow, and review checklist exactly. If this file and `SKILL.md` ever disagree, `SKILL.md` wins.

To use the skill from any folder, install it with:

```bash
python3 harnesses/install.py --target claude --global
```

That places it at `~/.claude/skills/fisca-v2-free/SKILL.md`. Use `--project DIR` instead of `--global` to install it into one workspace.

## Local-first privacy guardrails

- Your prompts and any file you read go to the configured model provider. Read as little real tax data as possible.
- Ask before reading a real `transactions.csv`, `fisca-profile.json`, or `.xlsx`. Prefer `fisca compute --json` and `fisca check --json`.
- Run `fisca privacy-scan PATH` before quoting file content.
- Never echo SINs, card numbers, or bank account numbers.
- Do not use web fetch or search tools with the person's data in the query.
- Never pass `--plugins DIR` without explicit user confirmation of the directory. Plugins run as local Python code.
- If the person wants zero data sent to any model, point them to `PRIVACY.md` section 3 (standalone CLI or local models).

## Disclaimer

Before the first numeric answer in a session, state that this is a preparation aid, not tax advice, and that every number must be verified against official CRA / Revenu Quebec / provincial forms or with a CPA.

## Development notes

- Install: `python3 -m pip install -e ".[dev]"`. Tests: `python3 -m pytest`.
- Money uses `Decimal`. Statutory values live in `fisca_free/data/` and need a primary-source URL for every change.
- New provinces: `docs/ADD_JURISDICTION.md`.
- Docs style: active voice, no em dashes, every Markdown table starts with a `#` column, synthetic persona "Alex Example" only.

---
Part of fisca-v2-free by Mr-Godot (https://github.com/Mr-Godot/fisca-v2-free), CC BY-NC-SA 4.0. Not tax, accounting, or legal advice.
