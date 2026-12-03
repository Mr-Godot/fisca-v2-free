# Privacy Policy

**Short version:** fisca-v2-free runs on your computer, keeps your files on your computer, and never phones home. The only way your tax data leaves your machine is if you send it somewhere yourself, for example by pasting it into a cloud AI model.

## 1. What the software does with your data

| # | Topic | What happens |
|---|---|---|
| 1 | Storage | Your profile (`fisca-profile.json`), transactions, and workbooks stay in folders you choose on your own disk. |
| 2 | Analytics | None. Zero usage analytics. |
| 3 | Telemetry | None. Zero telemetry or "anonymous statistics". |
| 4 | Crash reporting | None. Errors print to your terminal and nowhere else. |
| 5 | Network calls | None by default. The CLI makes zero outbound network calls. |
| 6 | Setup configurator | `fisca setup` serves a local page on `127.0.0.1` only. It is not reachable from other machines, loads no remote scripts, fonts, or trackers, and accepts a save only with the per-session token from its own URL. |
| 7 | Accounts | There are no accounts, sign-ins, or license keys. |
| 8 | Official forms | The docs link to `canada.ca`, `revenuquebec.ca`, and `ontario.ca`. Your browser contacts those sites only if you click a link. |

The project maintainers never receive your data, so there is nothing for us to sell, share, or delete.

## 2. Built-in PII protection

- **Masking:** when the CLI prints or exports values that look like a Social Insurance Number (SIN), payment card number, or bank account number, it masks them. A SIN becomes `***-***-789`, a card becomes `****1111`, and a bank account keeps only its last 4 digits. `fisca check` raises a `pii_masked` warning when it masks a number in a description, note, or receipt column.
- **Pre-flight scan:** run `fisca privacy-scan PATH [PATH ...]` before you share any file, open an issue, or send anything to an AI model. It flags likely SINs, card numbers, bank account numbers, secrets (private keys, API keys, tokens, passwords), and any term from your own `--denylist FILE`. It reads text files and the cell text of `.xlsx` workbooks, up to 20 MB per file. It exits with code 1 when it finds something, and also when it had to skip a file (the result is then "incomplete" and lists the skipped files).
- **What it does not detect:** names, email addresses, phone numbers, and street addresses. Put those in a denylist file (one term per line) and pass `--denylist FILE`.
- **Workbook hygiene:** the review workbook contains your numbers and categories. It does not need your SIN, date of birth, or banking details, so do not add them.

Masking and scanning are safety nets based on patterns. They can miss things. You remain responsible for what you share. The exact rules are in [docs/SECURITY_AND_PRIVACY.md](docs/SECURITY_AND_PRIVACY.md#pii-redaction-patterns).

## 3. AI and model harness privacy

fisca-v2-free ships instruction files for many AI harnesses (Claude Code, OpenAI Codex, Gemini CLI, Antigravity, Cursor, OpenCode, Aider, and others). **The skill itself sends nothing anywhere.** But when you run an AI harness, the harness sends your prompt, and any file content the model reads, to whichever model you configured.

- If that model is a **cloud service** (Anthropic, OpenAI, Google, Cursor, or any other provider), what you send is governed by **that provider's** terms, data retention, and training policies. Read them. This project has no control over them.
- Some providers keep prompts for abuse monitoring or let you opt out of training. Settings vary by plan and change over time.

### How to keep your tax data strictly offline

| # | Mode | What leaves your machine | How |
|---|---|---|---|
| 1 | Standalone CLI (no AI) | Nothing | Use `fisca` commands directly. Every feature works without a model. See [docs/HARNESSES.md](docs/HARNESSES.md#no-ai-cli-mode). |
| 2 | Local model | Nothing | Run a local model with Ollama, LM Studio, or llama.cpp and point your harness at it (for example Aider or OpenCode with a local endpoint). |
| 3 | Schema-only questions to a cloud model | Only code or structure | Ask about the CSV format, the JSON schema, or a CLI error. Do not attach your real profile, transactions, or workbook. Use the synthetic files in `examples/` to demonstrate a problem. |

### Rules the skill asks every model to follow

The [SKILL.md](SKILL.md) instructions tell any model to:

1. Ask before reading raw transaction files, and prefer `fisca compute --json` summaries over raw rows.
2. Run `fisca privacy-scan` before quoting file content.
3. Never repeat a SIN, full account number, or card number back to you.
4. Never upload, post, or send data to any network service.

These are instructions to a model, not technical guarantees. A model can ignore them, so pick your mode based on what you are comfortable sending.

## 4. Contact

Questions about this policy: open an issue at [github.com/Mr-Godot/fisca-v2-free/issues](https://github.com/Mr-Godot/fisca-v2-free/issues). Never include real tax data in an issue.
