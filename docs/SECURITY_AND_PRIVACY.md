# Security and privacy design

This page is the detailed threat model behind [SECURITY.md](../SECURITY.md) and [PRIVACY.md](../PRIVACY.md). It explains what fisca defends against, how, and how to use AI models safely.

## Assets

| # | Asset | Why it matters |
|---|---|---|
| 1 | Transactions and amounts | Reveal income, clients, and spending |
| 2 | Profile | Reveals jurisdiction, business type, home details |
| 3 | Identifiers (SIN, account and card numbers) | Enable identity theft and fraud; fisca never needs them |
| 4 | Review workbook | Contains everything above in one shareable file |
| 5 | The user's computer | Must not be harmed by a malicious input file |

## Threat model

| # | Threat | Attacker or cause | Impact | Defenses |
|---|---|---|---|---|
| 1 | Formula injection | A CSV with a cell such as `=cmd...` or `=HYPERLINK(...)` | Code or data exfiltration when the workbook opens | The workbook holds literal values only, never formulas; text cells that could start a formula are prefixed with a single quote |
| 2 | Path traversal | A crafted `--out ../../x.xlsx`, `--transactions` path, or symlink | Overwrite or read files outside the workspace | Paths are resolved with symlinks followed, then must sit inside the workspace; the filesystem root is refused as a workspace |
| 3 | PII leakage to people | Sharing a workbook that contains a SIN in a note | Identity theft | Output masking; `pii_masked` review flag; `fisca privacy-scan`; guidance never to store identifiers |
| 4 | PII leakage to AI providers | A harness reads raw files and sends them to a cloud model | Data held under another company's policy | `SKILL.md` rules: ask first, prefer summaries, scan before quoting; local-model and no-AI modes |
| 5 | Untrusted CSV or JSON | Wrong encoding, huge files, absurd amounts | Crashes, wrong numbers | UTF-8 (with BOM handling), a 20 MB file limit, `Decimal` parsing that rejects floats, non-finite values, and amounts beyond 12 integer digits or 12 decimal places; `fisca check` lists every bad row |
| 6 | Tampered data tables | A fork changes a rate silently | Wrong tax figures | Source URL on every table, tests on structure, review rules in `ADD_JURISDICTION.md` |
| 7 | Silent overwrite by installer | Installer replaces a user's own rules file | Lost work | Conflict detection, `--force` keeps `.bak`, `--dry-run` preview |
| 8 | Setup server abuse | A web page, a DNS rebinding attack, or another local user posts to the setup page | Overwritten profile, wrong figures later | Binds to `127.0.0.1` only; rejects foreign `Host` and `Origin` headers; per-session token required on every save; exact `application/json` content type; 10 second socket timeout; JSON errors without tracebacks; no remote assets |
| 9 | Malicious plugin | A prompt, README, or downloaded folder leads someone to run `fisca --plugins DIR` | Arbitrary code runs with your permissions | Plugins load only when you pass `--plugins DIR`; see the plugin section below |

Out of scope: a compromised operating system, malware already on the machine, and a cloud provider's own handling of data you chose to send.

## Plugins are trusted code

`fisca --plugins DIR <command>` imports every plugin file in `DIR` and runs it as ordinary Python with your user permissions. Treat it like running a script you downloaded.

- It is **not a sandbox**. A plugin can read, write, or send anything your account can.
- Only plain lowercase file names (`^[a-z][a-z0-9_]{0,40}\.py$`) under 256 KB load. Symlinks that escape `DIR` are skipped.
- A missing plugin directory is an error, not a silent no-op.
- The built-in codes `CA-FED`, `CA-QC`, and `CA-ON` cannot be replaced. `register()` refuses them, even with `replace=True`. This protects the built-in figures from accidental overrides, but it does not stop a hostile plugin from doing other harm.
- AI harnesses must never pass `--plugins` without your explicit confirmation of the directory (`SKILL.md` section 2.2).

## Formula-injection defense in detail

Spreadsheet apps treat a cell that begins with certain characters as a formula. fisca never writes a formula: every cell is a literal number, date, or text value. Every user-supplied string (descriptions, notes, receipts, categories) is also neutralized: when a value starts with one of `=`, `+`, `-`, `@`, tab, carriage return, or line feed (or a full-width variant, or any of these after leading whitespace or invisible format characters), fisca prefixes a single quote so it stays inert if copied into another sheet. Plain numbers such as `-12.50` are left alone. Numeric columns are parsed to `Decimal` first and written as numbers.

## Path-traversal guards in detail

1. Resolve the workspace folder to an absolute real path.
2. Resolve each input and output path with symlinks followed.
3. Refuse if the result is not inside the workspace.
4. Refuse a filesystem root as the workspace.
5. Refuse paths that contain a NUL byte.
6. Never follow a file name that came from inside a CSV.

`harnesses/install.py` applies the same checks against the project or home folder.

## PII redaction patterns

`fisca privacy-scan` and output masking use these rules:

| # | Pattern | What matches | Masked as |
|---|---|---|---|
| 1 | Social Insurance Number | 9 digits in 3-3-3 groups separated by spaces, hyphens, dots, slashes, underscores, bullets, or Unicode dash and space variants; or 9 bare digits after a keyword (`SIN`, `NAS`, `social insurance number`, `numero d'assurance sociale`), including JSON-quoted values such as `"sin": "NNNNNNNNN"` | `***-***-NNN` (last 3 kept) |
| 2 | Payment card number | 4-4-4-4 groups (optionally followed by 1 to 3 more digits) or 4-6-4/5 groups, with any mix of the separators above; or 13 to 19 bare digits that pass the Luhn check | `****NNNN` (last 4 kept) |
| 3 | Bank account | Transit, institution, and account groups (5-3-7 to 12 digits); or digits after a keyword (`account`, `acct`, `compte`, `folio`, `chequing`, `checking`, `savings`) | Last 4 digits kept |
| 4 | Secrets | PEM private key blocks; AWS, GitHub, Slack, Anthropic, OpenAI, Stripe, and Google API keys; JWTs; generic assignments such as `password=` or `api_key=` | Private key blocks are redacted entirely; other secrets keep at most their first 4 characters |
| 5 | Denylist terms | Each line of the file you pass with `--denylist FILE` (case-insensitive) | First character kept, then `***` |

The formats use `N` for any digit; this page deliberately contains no number that could be a real identifier.

File coverage:

- Any text file (UTF-8, or UTF-16 with a byte order mark) and the cell text of `.xlsx` workbooks (shared strings, worksheets, and document properties), up to 20 MB per file. For `.xlsx`, the 20 MB limit also applies to the decompressed content.
- Other binary files, oversized files, unreadable files, and symlinks that escape the scanned folder are listed as **skipped**. Any skipped file makes the result "incomplete" and the exit code 1.
- OS metadata files (`.DS_Store`, `Thumbs.db`, `desktop.ini`) are ignored.

Detection is heuristic. It does **not** detect names, email addresses, phone numbers, or street addresses. Add those to a denylist file. Pattern matching can also produce false positives and miss unusual formats, so treat a clean scan as helpful, not as proof.

## Safe cloud vs local AI guidelines

| # | Situation | Recommended mode |
|---|---|---|
| 1 | Learning fisca, asking how a command works | Any model, with `examples/` files |
| 2 | Debugging a CSV format error | Any model, with a synthetic row that reproduces the error |
| 3 | Reviewing your real totals | Local model, or a cloud model with `fisca compute --json` output you have read first |
| 4 | Categorizing real transactions row by row | Local model or no AI |
| 5 | Anything with identifiers | No AI; remove identifiers first |

Practical rules:

1. Decide your mode before you start the session, not halfway through.
2. Start each session with "do not read raw files without asking me".
3. Run `fisca privacy-scan` before you paste or attach anything.
4. Prefer harness settings that require approval before reading files or running commands.
5. Check your provider's data retention and training settings, and use the strictest option available to you.
6. Never paste a workbook, a full CSV, or a profile into a web chat.

## Verifying the no-network claim

You can check it yourself:

- Search the package for network modules: `grep -rnE "socket|urllib|http\.client|requests" fisca_free/`. The only expected match is the local `fisca setup` server bound to `127.0.0.1`.
- Run fisca with networking disabled (for example in a container started with `--network none`). Every command except `fisca setup`'s browser launch works the same.
