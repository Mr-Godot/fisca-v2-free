"""Command-line interface: ``fisca``."""

from __future__ import annotations

import argparse
import decimal
import json
import platform
import sys
from pathlib import Path
from typing import Any, Sequence

from fisca_free import DISCLAIMER_SHORT, __version__
from fisca_free.engine.calculator import compute, summary_dict
from fisca_free.intake.importer import ImportError_, import_transactions
from fisca_free.jurisdictions import base as registry
from fisca_free.lawdata import LawDataError, load_forms_catalog
from fisca_free.models import FILING_TYPES, HARNESSES, to_jsonable
from fisca_free.money import MoneyError, to_str
from fisca_free.privacy import load_denylist, mask_sensitive_text, redact_all, scan_paths
from fisca_free.profile import ProfileError, load_profile
from fisca_free.safepath import UnsafePathError, safe_resolve_within

EXIT_OK, EXIT_FINDINGS, EXIT_ERROR = 0, 1, 2
# Default transaction files, tried in order: the 'fisca init' layout first, then
# a flat folder such as the bundled examples.
DEFAULT_TRANSACTIONS = ("inputs/transactions.csv", "transactions.csv", "inputs/transactions.json",
                        "transactions.json")
KNOWN_ERRORS = (ProfileError, UnsafePathError, ImportError_, registry.PluginError, LawDataError, MoneyError,
                ValueError, decimal.DecimalException, OSError)


def _print_json(payload: Any) -> None:
    data = to_jsonable(payload)
    if isinstance(data, dict):
        data.setdefault("disclaimer", DISCLAIMER_SHORT)
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _workspace_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("workspace_pos", nargs="?", default=None, metavar="WORKSPACE",
                   help="workspace folder (same as --workspace)")
    p.add_argument("--workspace", default=".", help="workspace root; all paths must stay inside it")
    p.add_argument("--profile", default="fisca-profile.json", help="profile JSON (inside the workspace)")
    p.add_argument("--transactions", default=None,
                   help="transactions .csv or .json inside the workspace (default: inputs/transactions.csv, "
                        "then transactions.csv)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fisca",
        description="Fisca v2 Free: local-first Canadian tax and bookkeeping engine. " + DISCLAIMER_SHORT,
    )
    parser.add_argument("--version", action="version", version=f"fisca {__version__}")
    parser.add_argument("--plugins", default=None, metavar="DIR",
                        help="load extra jurisdiction plugins from DIR (trusted local Python code only)")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("init", help="interactive intro and profile setup wizard")
    p.add_argument("workspace_pos", nargs="?", default=None, help="optional workspace directory")
    p.add_argument("--workspace", default=".")
    p.add_argument("--non-interactive", action="store_true", help="no prompts; use the flags below")
    p.add_argument("--jurisdiction", default="CA-QC",
                   help="jurisdiction code (built-in or loaded with --plugins); see 'fisca jurisdictions'")
    p.add_argument("--tax-year", type=int, default=2025)
    p.add_argument("--filing-type", choices=list(FILING_TYPES), default="sole_proprietor")
    p.add_argument("--registered", action="store_true", help="registered for GST/HST (and QST)")
    p.add_argument("--home-office", action="store_true")
    p.add_argument("--vehicle", action="store_true")
    p.add_argument("--cca", action="store_true")
    p.add_argument("--multi-currency", action="store_true")
    p.add_argument("--harness", choices=list(HARNESSES), default="standalone-cli")
    p.add_argument("--accept-disclaimer", action="store_true", help="confirm the non-warranty disclaimer")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("setup", help="launch the local 127.0.0.1 browser configurator")
    p.add_argument("workspace_pos", nargs="?", default=None, help="optional workspace directory")
    p.add_argument("--workspace", default=".")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true")

    p = sub.add_parser("jurisdictions", help="list installed jurisdictions")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("forms", help="list official forms, key lines and URLs")
    p.add_argument("--jurisdiction", default=None)
    p.add_argument("--year", type=int, default=None, help="tax year; must be supported by the jurisdiction")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("compute", help="compute tax and form lines")
    _workspace_args(p)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("workbook", help="build the Excel review workbook")
    _workspace_args(p)
    p.add_argument("--out", default=None, help="output .xlsx inside the workspace (default: workbooks/review-YEAR.xlsx)")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("check", help="validate inputs and list review items")
    _workspace_args(p)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("privacy-scan", help="scan files for SINs, cards, secrets (exit 1 on hits or skipped files)")
    p.add_argument("paths", nargs="+", metavar="PATH", help="files or folders to scan")
    p.add_argument("--denylist", default=None, help="file with one private term per line")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("doctor", help="verify the local environment")
    p.add_argument("--json", action="store_true")
    return parser


# Commands ----------------------------------------------------------------

def cmd_init(args: argparse.Namespace) -> int:
    from fisca_free.intro import WizardAborted, run_intro_wizard, run_non_interactive

    ws = args.workspace_pos or args.workspace
    try:
        if args.non_interactive:
            profile = run_non_interactive(
                ws, jurisdiction=args.jurisdiction, tax_year=args.tax_year,
                filing_type=args.filing_type, registered=args.registered, home_office=args.home_office,
                vehicle=args.vehicle, cca=args.cca, multi_currency=args.multi_currency, harness=args.harness,
                accept_disclaimer=args.accept_disclaimer, out=sys.stderr if args.json else sys.stdout)
        else:
            profile = run_intro_wizard(ws)
    except WizardAborted as exc:
        print(f"fisca init: {exc}", file=sys.stderr)
        return EXIT_ERROR
    if args.json:
        from fisca_free.profile import profile_to_dict

        _print_json({"ok": True, "profile": profile_to_dict(profile), "disclaimer": DISCLAIMER_SHORT})
    return EXIT_OK


def cmd_setup(args: argparse.Namespace) -> int:
    from fisca_free.setup_server import serve

    serve(args.workspace_pos or args.workspace, args.port, open_browser=not args.no_browser)
    return EXIT_OK


def cmd_jurisdictions(args: argparse.Namespace) -> int:
    items = [p.describe() for p in registry.list_all()]
    if args.json:
        _print_json({"jurisdictions": items})
        return EXIT_OK
    for item in items:
        years = item["supported_years"]
        st = item["sales_tax"]
        print(f"{item['code']:<7} {item['name']:<28} {years[0]}-{years[-1]}  "
              f"{st['type']} {st['combined_rate']}  forms: {', '.join(item['forms'])}")
    return EXIT_OK


def cmd_forms(args: argparse.Namespace) -> int:
    forms = load_forms_catalog()["forms"]
    code = args.jurisdiction.strip().upper() if args.jurisdiction else None
    if args.year is not None:
        registry.get("CA-FED").check_year(args.year)
        if code:
            registry.get(code).check_year(args.year)
    if code:
        forms = [f for f in forms if f["jurisdiction"] in (code, "CA-FED")]
    if args.json:
        payload: dict[str, Any] = {"forms": forms}
        if args.year is not None:
            payload["year"] = args.year
        _print_json(payload)
        return EXIT_OK
    if args.year is not None:
        print(f"Tax year {args.year}: supported. Line numbers below are the ones fisca maps for this year.")
    for form in forms:
        print(f"{form['code']} ({form['jurisdiction']}, {form['authority']}): {form['title']}")
        print(f"  {form['official_url']}")
        for line, label in form["key_lines"].items():
            print(f"    {line:<8} {label}")
    return EXIT_OK


def _workspace(args: argparse.Namespace) -> Path:
    return Path(args.workspace_pos or args.workspace)


def _transactions_path(root: Path, explicit: str | None) -> str:
    if explicit:
        return explicit
    for candidate in DEFAULT_TRANSACTIONS:
        if safe_resolve_within(root, candidate).is_file():
            return candidate
    raise ImportError_("no transactions file found; pass --transactions (looked for "
                       + ", ".join(DEFAULT_TRANSACTIONS) + ")")


def _load_inputs(args: argparse.Namespace):
    root = _workspace(args)
    profile = load_profile(root, args.profile)
    imported = import_transactions(root, _transactions_path(root, args.transactions), tax_year=profile.tax_year,
                                   multi_currency=profile.multi_currency)
    return root, profile, imported


def cmd_compute(args: argparse.Namespace) -> int:
    _, profile, imported = _load_inputs(args)
    result = compute(profile, imported.transactions, imported.flags)
    if args.json:
        _print_json(result)
        return EXIT_OK
    print(f"Fisca estimate: {result.jurisdiction} {result.tax_year}")
    print(DISCLAIMER_SHORT)
    print()
    for label, amount in summary_dict(result).items():
        print(f"  {label:<40} {to_str(amount):>14}")
    print(f"  {'Effective rate':<40} {result.effective_rate:>14}")
    print(f"  {'Marginal rate':<40} {result.marginal_rate:>14}")
    if result.review_flags:
        print(f"\n{len(result.review_flags)} review item(s); run 'fisca check' for details.")
    return EXIT_OK


def cmd_workbook(args: argparse.Namespace) -> int:
    from fisca_free.workbook.builder import write_workbook

    root, profile, imported = _load_inputs(args)
    result = compute(profile, imported.transactions, imported.flags)
    out = args.out or f"workbooks/review-{profile.tax_year}.xlsx"
    path = write_workbook(root, out, profile, imported.transactions, result)
    rel = path.relative_to(Path(root).resolve()).as_posix()
    if args.json:
        _print_json({"ok": True, "workbook": rel, "review_items": len(result.review_flags),
                     "disclaimer": DISCLAIMER_SHORT})
    else:
        print(f"Workbook written: {rel}")
    return EXIT_OK


def cmd_check(args: argparse.Namespace) -> int:
    _, profile, imported = _load_inputs(args)
    result = compute(profile, imported.transactions, imported.flags, include_marginal=False)
    flags = result.review_flags
    errors = [f for f in flags if f.severity == "error"]
    if args.json:
        _print_json({"ok": not errors, "transactions": len(imported.transactions), "rejected": imported.rejected,
                     "flags": flags, "disclaimer": DISCLAIMER_SHORT})
    else:
        print(f"{len(imported.transactions)} transaction(s) accepted, {imported.rejected} rejected.")
        for f in flags:
            where = f" row {f.row}" if f.row else ""
            print(f"  [{f.severity}] {f.code}{where}: {f.message}")
        if not flags:
            print("  No review items.")
    return EXIT_FINDINGS if errors else EXIT_OK


def cmd_privacy_scan(args: argparse.Namespace) -> int:
    terms = load_denylist(args.denylist) if args.denylist else []
    result = scan_paths(args.paths, terms)
    findings, skipped = result.findings, result.skipped
    if args.json:
        _print_json({"clean": result.clean, "complete": result.complete, "files_scanned": result.scanned,
                     "findings": [f.__dict__ for f in findings], "skipped": [s.__dict__ for s in skipped]})
        return EXIT_OK if result.clean else EXIT_FINDINGS
    for f in findings:
        print(f"{f.file}:{f.line}: [{f.rule}] {f.snippet}")
    for s in skipped:
        print(f"{s.file}: [skipped] {s.reason}")
    if findings:
        print(f"\nprivacy-scan: {len(findings)} finding(s). Remove or mask them before sharing.")
    if skipped:
        print(f"privacy-scan: incomplete: {len(skipped)} file(s) were not scanned. Check them by hand "
              "or convert them to a supported format before sharing.")
    if result.clean:
        print(f"privacy-scan: clean ({result.scanned} file(s) scanned; no SINs, cards, account numbers, "
              "secrets or denylisted terms found)")
    return EXIT_OK if result.clean else EXIT_FINDINGS


def cmd_doctor(args: argparse.Namespace) -> int:
    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str) -> None:
        checks.append({"check": name, "ok": ok, "detail": detail})

    add("python", sys.version_info >= (3, 11), platform.python_version())
    try:
        import openpyxl

        add("openpyxl", True, openpyxl.__version__)
    except ImportError:
        add("openpyxl", False, "not installed")
    try:
        plugins = registry.list_all()
        add("jurisdictions", True, ", ".join(p.code for p in plugins))
        for p in plugins:
            for year in p.supported_years:
                if hasattr(p, "year"):
                    p.year(year)
        add("law_tables", True, "all supported years load")
    except Exception as exc:  # noqa: BLE001
        add("law_tables", False, type(exc).__name__)
    # Built at runtime so the source file itself stays free of sample numbers.
    sin, card = "-".join(("123", "456", "789")), " ".join(("4111",) * 4)
    masked = mask_sensitive_text(f"SIN {sin} card {card}")
    add("privacy_masking", sin not in masked and card not in masked, masked)
    add("network", True, "offline by design: no outbound calls")
    ok = all(c["ok"] for c in checks)
    if args.json:
        _print_json({"ok": ok, "version": __version__, "checks": checks})
    else:
        for c in checks:
            print(f"  [{'ok' if c['ok'] else 'FAIL'}] {c['check']}: {c['detail']}")
    return EXIT_OK if ok else EXIT_ERROR


COMMANDS = {
    "init": cmd_init,
    "setup": cmd_setup,
    "jurisdictions": cmd_jurisdictions,
    "forms": cmd_forms,
    "compute": cmd_compute,
    "workbook": cmd_workbook,
    "check": cmd_check,
    "privacy-scan": cmd_privacy_scan,
    "doctor": cmd_doctor,
}


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        if sys.stdin.isatty() and sys.stdout.isatty():
            from fisca_free.intro import WizardAborted, run_intro_wizard

            try:
                run_intro_wizard(".")
            except WizardAborted as exc:
                print(f"fisca: {exc}", file=sys.stderr)
                return EXIT_ERROR
            return EXIT_OK
        parser.print_help()
        return EXIT_OK
    try:
        if args.plugins:
            registry.load_external_plugins(args.plugins)
        return COMMANDS[args.command](args)
    except KNOWN_ERRORS as exc:
        print(f"fisca {args.command}: error: {redact_all(str(exc))}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
