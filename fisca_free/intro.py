"""Interactive terminal intro screen and setup wizard.

ANSI styling is used only when stdout is a TTY and ``NO_COLOR`` is unset.
Every prompt can be bypassed with ``--non-interactive`` flags so agents and
scripts can run setup without a TTY.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence, TextIO

from fisca_free import DISCLAIMER_LONG, __version__
from fisca_free.intake.csv_safe import write_csv
from fisca_free.jurisdictions import base as registry
from fisca_free.models import FILING_TYPES, HARNESSES, JURISDICTION_CODES, TaxProfile
from fisca_free.profile import PROFILE_FILENAME, save_profile
from fisca_free.safepath import safe_resolve_within

WORKSPACE_DIRS = ("inputs", "workbooks", "exports")
TRANSACTION_TEMPLATE_HEADER = ["date", "description", "amount", "kind", "category", "currency", "fx_rate",
                               "business_share", "gst", "qst", "hst", "receipt", "notes"]

BANNER = r"""
  _____ _                        ____    _____
 |  ___(_)___  ___ __ _  __   __|___ \  |  ___| __ ___  ___
 | |_  | / __|/ __/ _` | \ \ / /  __) | | |_ | '__/ _ \/ _ \
 |  _| | \__ \ (_| (_| |  \ V /  / __/  |  _|| | |  __/  __/
 |_|   |_|___/\___\__,_|   \_/  |_____| |_|  |_|  \___|\___|
"""

HARNESS_HINTS = {
    "claude": "Open this folder in Claude Code and ask it to run the commands below.",
    "codex": "Open this folder with the Codex CLI and ask it to run the commands below.",
    "gemini": "Open this folder with the Gemini CLI and ask it to run the commands below.",
    "cursor": "Open this folder in Cursor and run the commands below in its terminal.",
    "opencode": "Open this folder with opencode and ask it to run the commands below.",
    "local-ollama": "Keep everything offline: pair a local Ollama model with the commands below.",
    "standalone-cli": "Run the commands below directly in your terminal.",
}


class WizardAborted(RuntimeError):
    """Raised when the user declines the disclaimer or input ends early."""


@dataclass
class Style:
    enabled: bool

    def _wrap(self, code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.enabled else text

    def bold(self, text: str) -> str:
        return self._wrap("1", text)

    def accent(self, text: str) -> str:
        return self._wrap("36", text)

    def warn(self, text: str) -> str:
        return self._wrap("33", text)

    def ok(self, text: str) -> str:
        return self._wrap("32", text)


def use_color(stream: TextIO) -> bool:
    if os.environ.get("NO_COLOR") is not None:
        return False
    isatty = getattr(stream, "isatty", None)
    return bool(isatty and isatty())


def render_intro(style: Style) -> str:
    lines = [style.accent(BANNER.rstrip("\n")), "",
             style.bold(f"Fisca v2 Free {__version__}: local-first Canadian tax and bookkeeping"), "",
             style.warn("IMPORTANT DISCLAIMER"), DISCLAIMER_LONG, ""]
    return "\n".join(lines)


def next_commands(harness: str, tax_year: int) -> list[str]:
    return [
        "fisca check --profile fisca-profile.json --transactions inputs/transactions.csv",
        "fisca compute --profile fisca-profile.json --transactions inputs/transactions.csv --json",
        f"fisca workbook --profile fisca-profile.json --transactions inputs/transactions.csv "
        f"--out workbooks/review-{tax_year}.xlsx",
        "fisca privacy-scan . (before sharing any file with an AI harness)",
    ]


def create_workspace(root: str | os.PathLike[str], profile: TaxProfile) -> Path:
    root_path = Path(root).expanduser().resolve()
    root_path.mkdir(parents=True, exist_ok=True)
    for name in WORKSPACE_DIRS:
        safe_resolve_within(root_path, name).mkdir(exist_ok=True)
    template = safe_resolve_within(root_path, "inputs/transactions.csv")
    if not template.exists():
        write_csv(root_path, "inputs/transactions.csv", TRANSACTION_TEMPLATE_HEADER, [])
    return save_profile(root_path, profile, PROFILE_FILENAME)


def finish_text(profile: TaxProfile, path: Path, style: Style) -> str:
    out = [style.ok(f"Profile written: {path.name}"),
           f"Workspace folders: {', '.join(d + '/' for d in WORKSPACE_DIRS)}", "",
           style.bold(f"Next steps ({profile.harness})"), HARNESS_HINTS[profile.harness]]
    out += [f"  {cmd}" for cmd in next_commands(profile.harness, profile.tax_year)]
    return "\n".join(out) + "\n"


class _Prompter:
    def __init__(self, input_fn: Callable[[str], str], out: TextIO, style: Style) -> None:
        self.input_fn = input_fn
        self.out = out
        self.style = style

    def ask(self, prompt: str) -> str:
        try:
            return self.input_fn(prompt).strip()
        except EOFError as exc:
            raise WizardAborted("input ended before setup finished") from exc

    def choice(self, title: str, options: Sequence[str], default: str) -> str:
        self.out.write(self.style.bold(title) + "\n")
        for i, opt in enumerate(options, start=1):
            marker = " (default)" if opt == default else ""
            self.out.write(f"  {i}) {opt}{marker}\n")
        for _ in range(5):
            raw = self.ask("> ")
            if not raw:
                return default
            if raw.isdigit() and 1 <= int(raw) <= len(options):
                return options[int(raw) - 1]
            for opt in options:
                if raw.lower() == opt.lower():
                    return opt
            self.out.write(self.style.warn("Please pick one of the listed options.") + "\n")
        raise WizardAborted("too many invalid answers")

    def yes_no(self, question: str, default: bool = False) -> bool:
        suffix = "[Y/n]" if default else "[y/N]"
        for _ in range(5):
            raw = self.ask(f"{question} {suffix} ").lower()
            if not raw:
                return default
            if raw in ("y", "yes", "o", "oui"):
                return True
            if raw in ("n", "no", "non"):
                return False
            self.out.write(self.style.warn("Please answer y or n.") + "\n")
        raise WizardAborted("too many invalid answers")

    def year(self, years: Sequence[int], default: int) -> int:
        for _ in range(5):
            raw = self.ask(f"Tax year {min(years)}-{max(years)} [{default}]: ")
            if not raw:
                return default
            if raw.isdigit() and int(raw) in years:
                return int(raw)
            self.out.write(self.style.warn("Unsupported tax year for this jurisdiction.") + "\n")
        raise WizardAborted("too many invalid answers")


def run_intro_wizard(workspace: str | os.PathLike[str] = ".",
                     input_fn: Callable[[str], str] = input,
                     out: TextIO | None = None,
                     color: bool | None = None) -> TaxProfile:
    """Run the interactive wizard. Raises ``WizardAborted`` if declined."""
    out = out or sys.stdout
    style = Style(use_color(out) if color is None else color)
    p = _Prompter(input_fn, out, style)
    out.write(render_intro(style) + "\n")
    accepted = p.ask("Type 'y' to confirm you understand this is not professional advice: ").lower()
    if accepted not in ("y", "yes"):
        out.write(style.warn("Disclaimer not accepted. Nothing was written.") + "\n")
        raise WizardAborted("disclaimer not accepted")

    installed = [pl.code for pl in registry.list_all()]
    codes = [c for c in JURISDICTION_CODES if c in installed] + [c for c in installed if c not in JURISDICTION_CODES]
    jurisdiction = p.choice("Jurisdiction", codes, "CA-QC")
    years = registry.get(jurisdiction).supported_years
    tax_year = p.year(years, max(years))
    filing = p.choice("Filing type", list(FILING_TYPES), "sole_proprietor")
    tax_label = {"CA-QC": "GST/QST", "CA-ON": "GST/HST"}.get(jurisdiction, "GST")
    profile = TaxProfile(
        jurisdiction=jurisdiction,
        tax_year=tax_year,
        filing_type=filing,
        gst_hst_qst_registered=p.yes_no(f"Registered for {tax_label}?"),
        home_office=p.yes_no("Claim a home office?"),
        vehicle=p.yes_no("Claim vehicle expenses?"),
        cca_enabled=p.yes_no("Track capital assets (CCA)?"),
        multi_currency=p.yes_no("Any income or expenses in foreign currency?"),
        disclaimer_accepted=True,
    )
    profile.harness = p.choice("Model harness", list(HARNESSES), "standalone-cli")
    path = create_workspace(workspace, profile)
    out.write("\n" + finish_text(profile, path, style))
    return profile


def run_non_interactive(workspace: str | os.PathLike[str], *, jurisdiction: str, tax_year: int,
                        filing_type: str = "sole_proprietor", registered: bool = False,
                        home_office: bool = False, vehicle: bool = False, cca: bool = False,
                        multi_currency: bool = False, harness: str = "standalone-cli",
                        accept_disclaimer: bool = False, out: TextIO | None = None) -> TaxProfile:
    """Flag-driven setup for agents and scripts (no prompts)."""
    out = out or sys.stdout
    if not accept_disclaimer:
        raise WizardAborted("pass --accept-disclaimer to confirm you read the non-warranty disclaimer")
    jurisdiction = jurisdiction.upper()
    plugin = registry.get(jurisdiction)
    plugin.check_year(tax_year)
    if filing_type not in FILING_TYPES:
        raise ValueError(f"filing_type must be one of {', '.join(FILING_TYPES)}")
    if harness not in HARNESSES:
        raise ValueError(f"harness must be one of {', '.join(HARNESSES)}")
    profile = TaxProfile(jurisdiction=jurisdiction, tax_year=tax_year, filing_type=filing_type,
                         gst_hst_qst_registered=registered, home_office=home_office, vehicle=vehicle,
                         cca_enabled=cca, multi_currency=multi_currency, harness=harness,
                         disclaimer_accepted=True)
    path = create_workspace(workspace, profile)
    out.write(finish_text(profile, path, Style(False)))
    return profile
