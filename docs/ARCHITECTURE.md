# Architecture

fisca-v2-free is a small, local Python package with one job: turn a profile and a transactions file into reviewable figures. This page shows how data flows through it, where the plugin boundaries are, and where the trust and privacy boundaries sit.

Module names below describe the design. If a file on your checkout is named differently, the boundaries still apply.

## Data flow

```mermaid
flowchart LR
    subgraph UserMachine["Your computer (trusted)"]
        P["fisca-profile.json"]
        T["transactions.csv"]
        subgraph Fisca["fisca package"]
            CLI["cli.py<br/>argument parsing"]
            IN["intake<br/>CSV and profile validation"]
            ENG["engine<br/>business statement, CCA, home office, sales tax"]
            FED["jurisdictions/ca_federal"]
            PROV["jurisdictions/ca_qc, ca_on, ...<br/>JurisdictionPlugin"]
            DATA[("data/laws/*.json<br/>data/forms/catalog.json")]
            WB["workbook<br/>xlsx writer with text escaping"]
            PRIV["privacy<br/>masking and privacy-scan"]
        end
        OUT["review.xlsx / JSON output"]
    end
    AI["Optional AI harness<br/>(local or cloud model)"]

    P --> CLI
    T --> CLI
    CLI --> IN --> ENG
    ENG --> FED
    ENG --> PROV
    DATA --> FED
    DATA --> PROV
    ENG --> WB --> OUT
    ENG --> PRIV
    PRIV --> OUT
    AI -. "runs fisca commands,<br/>reads JSON summaries" .-> CLI
```

The same flow in plain text:

```
 fisca-profile.json   transactions.csv
          \                 /
           v               v
        +---------------------+
        |  cli.py             |  parse arguments, resolve paths inside workspace
        +---------------------+
                  |
                  v
        +---------------------+
        |  intake             |  strict CSV/JSON parsing, Decimal amounts, size limits
        +---------------------+
                  |
                  v
        +---------------------+        +---------------------------+
        |  engine             | <----> |  jurisdictions/           |
        |  T2125 statement    |        |   ca_federal (always)     |
        |  CCA, home office   |        |   ca_qc / ca_on / ...     |
        |  sales tax          |        |   (JurisdictionPlugin)    |
        +---------------------+        +---------------------------+
                  |                                 ^
                  |                                 |
                  |                      data/laws/*.json, forms/catalog.json
                  v
        +---------------------+
        |  privacy            |  mask SIN / card / account patterns on output
        +---------------------+
             |            |
             v            v
     compute --json   workbook (.xlsx, text-escaped cells)
```

## Components

| # | Component | Responsibility | Never does |
|---|---|---|---|
| 1 | `cli` | Commands: `init`, `setup`, `jurisdictions`, `forms`, `compute`, `workbook`, `check`, `privacy-scan`, `doctor` | Network calls |
| 2 | `intake` | Parse and validate profile and CSV; report bad rows | Guess or drop rows silently |
| 3 | `engine` | Build the business statement, CCA, home office, sales tax, and call plugins | Hard-code rates |
| 4 | `jurisdictions` | Federal and provincial rules behind `JurisdictionPlugin` | Read files or the clock |
| 5 | `data` | Statutory values with source URLs | Contain personal data |
| 6 | `workbook` | Write the seven review tabs | Copy input text into formulas |
| 7 | `privacy` | Mask PII in output; scan files | Send findings anywhere |
| 8 | `setup_ui` | Local configurator served on `127.0.0.1` | Load remote assets |

## Plugin boundary

The engine knows nothing about specific provinces. It asks the selected plugin for:

1. The sales tax regime (`sales_tax_info()`).
2. Provincial tax on the computed taxable income (`compute_provincial_tax(ctx)`), plus form codes and lines (`form_codes()`, `form_lines(summary)`).
3. Optional provincial overrides: `compute_payroll_contributions(tax_year, self_employment_income)` (used by Quebec QPP/QPIP), `business_expense_adjustments(tax_year, figures)` (used by Quebec TP-80 meals and home office), and `federal_abatement_rate` (16.5% for Quebec).

Adding a province means adding a plugin, a data file, and catalog entries (or loading an external module via `--plugins DIR`). The engine does not change. See [ADD_JURISDICTION.md](ADD_JURISDICTION.md).

## Trust and privacy boundaries

```
+----------------------------------------------------------------+
| TRUST ZONE 1: your machine                                      |
|                                                                 |
|   +------------------------------+                              |
|   | Untrusted input              |  CSV exports, profiles from  |
|   | (validated at intake)        |  others, pasted text         |
|   +------------------------------+                              |
|                 |                                               |
|                 v                                               |
|   +------------------------------+                              |
|   | fisca process (trusted code) |  no network, no telemetry    |
|   +------------------------------+                              |
|                 |                                               |
|                 v                                               |
|   +------------------------------+                              |
|   | Your files (sensitive)       |  workspace, workbook, JSON   |
|   +------------------------------+                              |
|                                                                 |
|   +------------------------------+                              |
|   | Local model (optional)       |  Ollama / LM Studio /        |
|   |                              |  llama.cpp: stays in zone 1  |
|   +------------------------------+                              |
+--------------------------|-------------------------------------+
                           |  BOUNDARY: anything a harness sends
                           v  to a cloud model leaves your control
+----------------------------------------------------------------+
| TRUST ZONE 2: cloud model provider (optional)                   |
|   Governed by the provider's terms and retention policy.        |
|   Send summaries or schema questions only. See PRIVACY.md.      |
+----------------------------------------------------------------+
```

| # | Boundary | Crossing | Control |
|---|---|---|---|
| 1 | Input files into fisca | CSV and JSON parsing | Strict validation, `Decimal`, size limits |
| 2 | fisca to disk | Workbook and JSON output | Paths confined to the workspace; formula-safe cells; PII masking |
| 3 | Your machine to a cloud model | Prompts and files a harness reads | Your choice of mode; `SKILL.md` privacy rules; `fisca privacy-scan` |
| 4 | Skill files into a harness | `harnesses/install.py` | No silent overwrite; destinations confined to the base folder |

## Design principles

- **Local first:** no network code paths in the package.
- **Exact money:** `Decimal` everywhere, rounding only where the forms round.
- **Data, not code, for statutes:** every rate lives in JSON with a source URL.
- **Fail loud:** unsupported years and bad rows produce clear errors, never silent defaults.
- **Explainable:** every computed amount traces back to rows and a form line.
