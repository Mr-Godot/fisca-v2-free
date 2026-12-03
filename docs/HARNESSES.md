# Using fisca with AI harnesses

fisca works with any AI model harness, and fully without one. Every harness reads the same [SKILL.md](../SKILL.md), so the rules, CLI contract, and disclaimer are identical everywhere.

> **Privacy first.** A cloud model receives your prompts and any file content the harness reads. Read [PRIVACY.md](../PRIVACY.md) section 3 before you point a cloud model at real tax data.

## Pick a mode

| # | Mode | Data leaves your machine? | Best for |
|---|---|---|---|
| 1 | No AI (CLI only) | No | Maximum privacy |
| 2 | Local model (Ollama, LM Studio, llama.cpp) | No | Help with privacy |
| 3 | Cloud model with summaries only | Only `fisca compute --json` output you approve | Convenience with care |
| 4 | Cloud model, schema questions only | Only code and synthetic examples | Developing fisca |

## Install the skill

```bash
python3 harnesses/install.py --target <harness> --project ~/tax-2025 --dry-run   # preview
python3 harnesses/install.py --target <harness> --project ~/tax-2025             # install
```

Use `--global` instead of `--project` to make the skill available everywhere. Details: [harnesses/README.md](../harnesses/README.md).

## Claude Code

1. Install: `python3 harnesses/install.py --target claude --global` (or `--project DIR`).
2. Start Claude Code in your workspace: `cd ~/tax-2025 && claude`.
3. The skill loads when your request matches its description. You can also ask for it by name.

Prompt recipes:

```text
Use the fisca-v2-free skill. Run fisca doctor and fisca jurisdictions, then tell me what I need for a 2025 Quebec sole-proprietor return.
```

```text
Run fisca check --json on my workspace and explain each flag in plain words. Do not open inputs/transactions.csv unless you ask me first.
```

Inside this repository, `CLAUDE.md` loads automatically and imports `SKILL.md`.

## OpenAI Codex

1. Install: `python3 harnesses/install.py --target codex --project ~/tax-2025`. This adds `AGENTS.md` and `.agents/skills/fisca-v2-free/SKILL.md`.
2. Run `codex` in the workspace. Codex reads `AGENTS.md` automatically.
3. Keep Codex in a sandboxed, approval-required mode so it asks before running commands.

Prompt recipe:

```text
Follow AGENTS.md. Compute my 2025 figures with fisca compute --json and summarize the totals by T2125 and TP-80 line. Do not read raw CSV rows.
```

## Gemini CLI and Antigravity

1. Install: `python3 harnesses/install.py --target gemini --project ~/tax-2025`. This adds `GEMINI.md` and the shared skill.
2. Run `gemini` in the workspace. `GEMINI.md` loads as context. In Antigravity, open the workspace folder; the agent picks up `GEMINI.md` and `AGENTS.md`.

Prompt recipe:

```text
Read GEMINI.md and SKILL.md. Build my review workbook with fisca workbook and tell me which tabs to check first. Do not use web search with my data.
```

## Cursor

1. Install: `python3 harnesses/install.py --target cursor --project ~/tax-2025`. This adds `.cursor/rules/fisca.mdc` (applied when you work on fisca files) and the shared skill.
2. Add real tax files to `.cursorignore` if you do not want them indexed.
3. In Agent mode, mention `@fisca` or open a matching file to attach the rule.

Prompt recipe:

```text
@fisca Run fisca check --json and help me fix the error flags, then walk me through each warning.
```

## OpenCode, Goose, Amp

1. Install: `python3 harnesses/install.py --target opencode --project ~/tax-2025` (OpenCode), or `--target codex` for any other harness that reads `AGENTS.md`.
2. Start the harness in the workspace.

OpenCode can use a local model provider, which keeps everything offline. See the local model section below.

## Windsurf

Windsurf reads `AGENTS.md` and its own rules. Install with `--target codex`, or create a workspace rule that says "Follow SKILL.md in .agents/skills/fisca-v2-free/".

## Aider

Aider does not need an installer. Load the skill as read-only context:

```bash
aider --read SKILL.md
```

Or add it to `.aider.conf.yml` in your workspace:

```yaml
read:
  - SKILL.md
```

Copy `SKILL.md` into the workspace first, or point `read` at the path inside your clone.

## Local models: Ollama, LM Studio, llama.cpp

Running a local model keeps prompts and file content on your machine.

1. Start a local server:
   - Ollama: `ollama serve`, then `ollama pull` a capable instruction model with tool calling.
   - LM Studio: load a model and start the local server from the Developer tab.
   - llama.cpp: `llama-server -m MODEL.gguf --port 8080`.
2. Point an OpenAI-compatible harness at it (for example Aider with `--openai-api-base http://127.0.0.1:11434/v1`, or an OpenCode provider entry with a local base URL).
3. Load the skill as for that harness.

Smaller local models follow long instructions less reliably. Keep prompts short, ask for one CLI command at a time, and always check the output yourself.

## No-AI CLI mode

Every feature works without a model:

```bash
fisca doctor
fisca init ~/tax-2025 && cd ~/tax-2025
fisca setup
fisca check --transactions inputs/transactions.csv --json
fisca compute --json
fisca workbook --out workbooks/review-2025.xlsx
fisca privacy-scan workbooks/review-2025.xlsx inputs/transactions.csv
```

Inside the workspace, `--transactions` already defaults to `inputs/transactions.csv` and `--out` defaults to `workbooks/review-<tax_year>.xlsx`. Follow [WORKFLOW.md](WORKFLOW.md) for the full process.

## Safe prompt habits (any harness)

- Say "do not open raw files without asking me" at the start of a session.
- Ask for summaries from `fisca compute --json` rather than row-by-row analysis.
- Run `fisca privacy-scan` before you paste anything.
- Use the synthetic files in `examples/` when you report a bug or ask a "how do I" question.
- Never let a harness run `fisca --plugins DIR` unless you have reviewed `DIR` and confirmed it yourself. Plugins run as local Python code.
- Treat every answer as unverified until you check it against official forms.
