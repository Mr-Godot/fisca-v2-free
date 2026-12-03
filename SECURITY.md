# Security Policy

## Reporting a vulnerability

Please report security problems privately so they can be fixed before they are public.

1. Use GitHub's **private vulnerability reporting** on the repository: **Security** tab, then **Report a vulnerability**.
2. If that is unavailable, open a minimal public issue that says only "security report, please enable a private channel". Do not include details.
3. Include the version, your operating system, steps to reproduce, and the impact you expect.
4. **Never include real tax data, SINs, or financial records.** Reproduce with the synthetic files in `examples/`.

We aim to acknowledge reports within 7 days and to share a fix plan within 30 days. This is a volunteer, noncommercial project, so timelines are goals, not guarantees.

## Supported versions

| # | Version | Supported |
|---|---|---|
| 1 | 2.0.x | Yes |
| 2 | Earlier | No |

## Threat model summary

The full model lives in [docs/SECURITY_AND_PRIVACY.md](docs/SECURITY_AND_PRIVACY.md). In short:

| # | Threat | Example | Defense |
|---|---|---|---|
| 1 | Spreadsheet formula injection | A CSV description such as `=HYPERLINK("http://bad.example","Click")` becomes a live formula in Excel | The workbook contains literal values only, never formulas. Every text cell that starts with `=`, `+`, `-`, `@`, tab, carriage return, or line feed (also after leading whitespace, and their full-width forms) gets a leading single quote so it stays inert text. |
| 2 | Path traversal | A crafted `--out ../../somewhere.xlsx` or a symlinked file writes outside the workspace | Every input and output path is resolved (symlinks included) and must stay inside the workspace. Installer destinations must stay inside the chosen base directory. |
| 3 | PII leakage | A SIN pasted into a transaction note ends up in a shared workbook or an AI prompt | Masking on output, a `pii_masked` review flag, `fisca privacy-scan` before sharing, and skill rules that forbid echoing identifiers. |
| 4 | Untrusted CSV or JSON input | Huge files, wrong encodings, non-numeric or absurd amounts | UTF-8 parsing, a 20 MB file limit, `Decimal` amounts (amounts with more than 12 integer digits or more than 12 decimal places are rejected), and clear errors. Invalid rows are reported by `fisca check`, never silently dropped. |
| 5 | Silent overwrite | Installer replaces an existing `AGENTS.md` | `harnesses/install.py` never overwrites without `--force`, and `--force` keeps a `.bak` copy. |
| 6 | Local setup server abuse | Another web page or another local user posts a profile to the setup page | `fisca setup` binds to `127.0.0.1` only, rejects foreign `Host` and `Origin` headers, requires the per-session token (`X-Fisca-Token`, from the `#t=` part of its URL) on every save, accepts only `application/json`, times out idle sockets after 10 seconds, and returns JSON errors without tracebacks. |
| 7 | Plugin code execution | A README or prompt tells you (or an AI harness) to run `fisca --plugins ./somewhere` | `--plugins DIR` is trusted-code execution: it runs every plugin file in `DIR` as Python with your permissions. It is not a sandbox. Built-in codes `CA-FED`, `CA-QC`, and `CA-ON` cannot be replaced, and a missing plugin directory is an error. Only load directories you wrote or reviewed. |

## Safe usage rules

1. Keep real tax files outside this repository clone, in a workspace created by `fisca init`.
2. Run `fisca privacy-scan` before sharing any file with anyone, including an AI model.
3. Open CSVs from banks or other people in fisca first, not directly in a spreadsheet app.
4. Install only from the official repository and review `harnesses/install.py --dry-run` output before installing skills.
5. Keep Python and `openpyxl` up to date.
6. Never commit `fisca-profile.json`, real `transactions.csv` files, or generated `.xlsx` workbooks. The `.gitignore` already ignores all three everywhere except under `examples/`.
7. Never pass `--plugins DIR` for a directory you have not reviewed. Never let an AI harness pick that directory for you.
8. Treat a `fisca privacy-scan` result of "incomplete" as not clean: it lists files the scanner could not read.
