# FAQ

## Is fisca free?

Yes, for personal, educational, and other noncommercial use. That includes preparing your **own** personal return and your **own** sole-proprietor business figures. See [LICENSE](../LICENSE).

## Can I use it in my accounting practice or a paid service?

Not under the free license. Accounting or bookkeeping practices serving clients, paid tax preparation, paid SaaS or hosted services, and paid redistribution all need a separate commercial license. Open an issue on the repository to ask. Preparing returns for friends or family for free is also outside the Additional Permission, which covers only your own filings, so ask first.

## Do I have to credit the project?

Yes. Keep `LICENSE` and `NOTICE` in any copy or fork, and cite the project in articles and derived skills. Exact wording is in [NOTICE](../NOTICE), and machine-readable metadata is in [CITATION.cff](../CITATION.cff).

## Is this tax advice? Can I file straight from the output?

No and no. fisca prepares figures for review. Compare every number with the official forms for your year, then file through certified tax software or the official channels, or hand the workbook to a CPA. See [DISCLAIMER.md](../DISCLAIMER.md).

## Does fisca file my return or connect to CRA NETFILE or Revenu Quebec?

No. NETFILE (CRA) and Revenu Quebec's online filing accept returns only from certified software. fisca is a preparation and review workbook, not certified filing software. It produces numbers you enter yourself or give to your preparer.

## Does it work offline?

Yes, completely. The CLI makes no network calls. `fisca setup` runs a local page on `127.0.0.1`. You can also pair it with a local model through Ollama, LM Studio, or llama.cpp. See [PRIVACY.md](../PRIVACY.md).

## Do I need an AI model?

No. Every feature works from the command line. AI harnesses are optional helpers. See [HARNESSES.md](HARNESSES.md#no-ai-cli-mode).

## Which AI tools are supported?

Claude Code, OpenAI Codex, Gemini CLI and Antigravity, Cursor, OpenCode, Goose, Amp, Windsurf, Aider, and local models. They all read the same `SKILL.md`. See [harnesses/README.md](../harnesses/README.md).

## Is it safe to give my tax files to a cloud AI model?

That depends on the provider's policy and your comfort level. Whatever you send is governed by that provider's terms, not ours. The safest options are no AI, a local model, or sending only `fisca compute --json` summaries you have read first. See [SECURITY_AND_PRIVACY.md](SECURITY_AND_PRIVACY.md#safe-cloud-vs-local-ai-guidelines).

## Which provinces and years are supported?

Federal and Quebec for 2018 to 2025, and Ontario for 2024 and 2025. Run `fisca jurisdictions` for the exact list in your version.

## How do I add British Columbia, Alberta, or another province?

Follow [ADD_JURISDICTION.md](ADD_JURISDICTION.md). It has a complete British Columbia example, notes for Alberta and Nova Scotia, the required tests, and a pull request checklist.

## How are rates updated for a new tax year?

A contributor adds the new year to each JSON table under `fisca_free/data/laws/`, copying values from the official publication and recording the source URL, then adds tests. Update with `git pull` and reinstall. Until a year is added, fisca refuses to compute it rather than guessing. See [LAWS_AND_FORMS.md](LAWS_AND_FORMS.md#updating-for-a-new-tax-year).

## Can I use it for a corporation, partnership, or rental income?

Not yet. fisca covers sole proprietors and self-employed individuals. Corporations (T2 and CO-17), trusts, partnerships, and rental statements are out of scope.

## I live in Quebec. Why are some expenses lower on TP-80 than on T2125?

Quebec limits some home office costs to 50% and caps meals and entertainment based on your sales. The `HOME_OFFICE` and `TRANSACTIONS` tabs show both amounts. See [LAWS_AND_FORMS.md](LAWS_AND_FORMS.md#t2125-vs-tp-80-what-quebec-does-differently).

## I found a wrong rate. What should I do?

Open an issue with the year, the value, and a link to the official source (for example on `canada.ca` or `revenuquebec.ca`). Do not include any personal tax data.

## Where should I keep my real files?

In a workspace created with `fisca init`, outside the repository clone. Back it up somewhere private and keep records for at least six years.
