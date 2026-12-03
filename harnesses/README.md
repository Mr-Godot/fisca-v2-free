# Harness support

fisca-v2-free has one canonical skill, [`SKILL.md`](../SKILL.md). Each harness gets a thin entry file that points to it, so every model follows the same CLI contract, privacy rules, and disclaimer obligation.

## Support matrix

| # | Harness | Entry file | Installer target | Project location | Global location |
|---|---|---|---|---|---|
| 1 | Claude Code | `SKILL.md` (plus `CLAUDE.md` in this repo) | `claude` | `.claude/skills/fisca-v2-free/SKILL.md` | `~/.claude/skills/fisca-v2-free/SKILL.md` |
| 2 | OpenAI Codex | `AGENTS.md` | `codex` | `AGENTS.md` + `.agents/skills/fisca-v2-free/SKILL.md` | `~/.codex/skills/fisca-v2-free/SKILL.md` |
| 3 | Gemini CLI / Antigravity | `GEMINI.md` | `gemini` | `GEMINI.md` + `.agents/skills/fisca-v2-free/SKILL.md` | `~/.gemini/skills/fisca-v2-free/SKILL.md` |
| 4 | Cursor | `.cursor/rules/fisca.mdc` | `cursor` | `.cursor/rules/fisca.mdc` + `.agents/skills/fisca-v2-free/SKILL.md` | Not on disk (paste into Settings > Rules) |
| 5 | OpenCode | `AGENTS.md` | `opencode` | `AGENTS.md` + `.agents/skills/fisca-v2-free/SKILL.md` | `~/.config/opencode/skills/fisca-v2-free/SKILL.md` |
| 6 | Goose, Amp, other AGENTS.md readers | `AGENTS.md` | `codex` or `opencode` | Same as Codex | Harness specific |
| 7 | Windsurf | `AGENTS.md` or a rule that references `SKILL.md` | `codex` | Same as Codex | Harness specific |
| 8 | Aider | `SKILL.md` as a read-only file | none | `aider --read SKILL.md` | `read:` in `.aider.conf.yml` |
| 9 | Ollama / LM Studio / llama.cpp | Through any harness above | any | Same as that harness | Same as that harness |
| 10 | Standalone, no AI | The `fisca` CLI | none | Not needed | Not needed |

Harness skill folders evolve. If your harness version looks somewhere else, copy or symlink the canonical `SKILL.md` there. Step-by-step setup and prompt recipes: [docs/HARNESSES.md](../docs/HARNESSES.md).

## Installer

```bash
python3 harnesses/install.py --target claude|codex|gemini|cursor|opencode|all [--project DIR | --global] [--symlink] [--force] [--dry-run]
```

| # | Option | Meaning |
|---|---|---|
| 1 | `--target` | Harness to install for, or `all` |
| 2 | `--project DIR` | Install into a project or workspace folder (default: current folder) |
| 3 | `--global` | Install into your home folder for every project |
| 4 | `--symlink` | Link to this clone instead of copying, so `git pull` updates the skill |
| 5 | `--force` | Replace a different existing file. The old file is kept as `.bak` (or `.bak.1`, `.bak.2`) |
| 6 | `--dry-run` | Show the plan and change nothing |

Safety guarantees:

- **No silent overwrites.** A different existing file is reported as `CONFLICT` and left alone unless you pass `--force`.
- **Path validation.** Every destination must resolve inside the project folder or your home folder. A symlinked folder that points elsewhere stops the install.
- **Idempotent.** Running it twice reports `already up to date`.
- **Zero dependencies.** Python 3.11+ standard library only.

Exit codes: `0` success, `1` conflicts or write failures, `2` usage or path errors.

Recommended first run:

```bash
python3 harnesses/install.py --target all --project ~/tax-2025 --dry-run
```

## Tests

```bash
python3 -m pytest harnesses/tests
python3 harnesses/verify_repo.py
```
