#!/usr/bin/env python3
"""Verify the docs, skills, legal files, and examples of fisca-v2-free.

Checks:
  1. Every examples/**/*.json file is valid JSON.
  2. SKILL.md and .cursor/rules/fisca.mdc have valid YAML frontmatter with
     the required keys; CITATION.cff is valid YAML with the CFF 1.2.0 keys.
  3. `harnesses/install.py --dry-run --target all` exits 0.
  4. No em dashes or spaced double-hyphen fake dashes in Markdown files
     (fenced code and inline code are ignored, so CLI flags are fine).
  5. No internal or private strings anywhere in the checked files (plus the
     terms in an optional, untracked .git/info/forbidden-strings file).
  6. Every Markdown table starts with a `#` column.
  7. Example CSVs have the documented header and the expected row counts.

Uses PyYAML when available, otherwise a minimal built-in parser for the
simple frontmatter used here.

Exit code 0 when every check passes, 1 otherwise.
Part of fisca-v2-free by Mr-Godot. PolyForm Noncommercial License 1.0.0.
"""

from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Files written by this layer. The statutory data in fisca_free/data/ and the
# verbatim third-party license texts in LICENSES/ are intentionally excluded
# from the style checks (the CC legal code uses " -- " in its own headings).
SCOPE_GLOBS = [
    "*.md", "LICENSE", "NOTICE", "CITATION.cff",
    ".cursor/rules/*.mdc",
    "docs/**/*.md",
    "harnesses/**/*.py", "harnesses/**/*.md",
    "examples/**/*.md", "examples/**/*.json", "examples/**/*.csv",
    "fisca_free/**/*.py", "fisca_free/**/*.json", "fisca_free/**/*.html", "fisca_free/**/*.css",
    "fisca_free/**/*.js", "tests/**/*.py", "pyproject.toml", ".gitignore",
]
STYLE_EXCLUDE = {"LICENSES"}

FORBIDDEN = [
    "/Users/", "C:\\Users\\", "C:\\", "/home/",
]
FORBIDDEN_CASE_SENSITIVE: list[str] = []
# Optional private denylist kept outside version control, one term per line
# (lines starting with "#" are comments). Prefix a term with "case:" to match
# it case-sensitively.
PRIVATE_DENYLIST = ROOT / ".git" / "info" / "forbidden-strings"


def load_private_denylist() -> None:
    if not PRIVATE_DENYLIST.is_file():
        return
    for raw in PRIVATE_DENYLIST.read_text(encoding="utf-8").splitlines():
        term = raw.strip()
        if not term or term.startswith("#"):
            continue
        if term.startswith("case:"):
            FORBIDDEN_CASE_SENSITIVE.append(term[5:])
        else:
            FORBIDDEN.append(term)

# Same columns, in the same order, as the template that 'fisca init' writes.
CSV_HEADER = ["date", "description", "amount", "kind", "category", "currency", "fx_rate",
              "business_share", "gst", "qst", "hst", "receipt", "notes"]
CSV_ROWS = {"examples/quebec_sole_prop/transactions.csv": 15,
            "examples/ontario_sole_prop/transactions.csv": 10}

results: list[tuple[bool, str]] = []


def check(ok: bool, message: str) -> None:
    results.append((ok, message))


def scoped_files() -> list[Path]:
    files: set[Path] = set()
    for pattern in SCOPE_GLOBS:
        files.update(p for p in ROOT.glob(pattern) if p.is_file())
    return sorted(p for p in files if "__pycache__" not in p.parts and not p.name.endswith(".pyc"))


def load_yaml(text: str):
    try:
        import yaml  # type: ignore
    except ImportError:
        return _mini_yaml(text)
    return yaml.safe_load(text)


def _mini_yaml(text: str) -> dict:
    """Tiny fallback parser for flat 'key: value' and one-level nested maps."""
    data: dict = {}
    parent = None
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip())
        key, _, value = raw.strip().partition(":")
        value = value.strip().strip('"')
        if raw.strip().startswith("- "):
            item = raw.strip()[2:].strip().strip('"')
            target = data[parent] if parent and isinstance(data.get(parent), list) else None
            if target is None:
                data[parent] = target = []
            target.append(item)
            continue
        if indent == 0:
            data[key] = value if value else None
            parent = key
        elif parent:
            if not isinstance(data.get(parent), dict):
                data[parent] = {}
            data[parent][key] = value
    return data


def frontmatter(path: Path) -> dict | None:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None
    return load_yaml(m.group(1))


def strip_code(md: str) -> str:
    md = re.sub(r"^(```|~~~).*?^\1", "", md, flags=re.S | re.M)
    return re.sub(r"`[^`\n]*`", "", md)


def check_json() -> None:
    files = sorted(ROOT.glob("examples/**/*.json"))
    check(bool(files), f"found {len(files)} example JSON file(s)")
    for f in files:
        try:
            json.loads(f.read_text(encoding="utf-8"))
            check(True, f"valid JSON: {f.relative_to(ROOT)}")
        except json.JSONDecodeError as exc:
            check(False, f"invalid JSON: {f.relative_to(ROOT)}: {exc}")


def check_frontmatter() -> None:
    skill = frontmatter(ROOT / "SKILL.md")
    ok = isinstance(skill, dict) and skill.get("name") == "fisca-v2-free" and bool(skill.get("description"))
    check(ok, "SKILL.md frontmatter has name: fisca-v2-free and a description")
    if isinstance(skill, dict):
        name = str(skill.get("name", ""))
        check(bool(re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name)) and len(name) <= 64,
              "SKILL.md name follows the Agent Skills naming rule")
        check(len(str(skill.get("description", ""))) <= 1024, "SKILL.md description is at most 1024 characters")

    mdc = frontmatter(ROOT / ".cursor/rules/fisca.mdc")
    ok = (isinstance(mdc, dict) and bool(mdc.get("description")) and bool(mdc.get("globs"))
          and mdc.get("alwaysApply") in (False, "false"))
    check(ok, ".cursor/rules/fisca.mdc frontmatter has description, globs, alwaysApply: false")

    cff = load_yaml((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    required = ["cff-version", "message", "title", "authors"]
    ok = isinstance(cff, dict) and all(k in cff for k in required)
    ok = ok and str(cff.get("cff-version")) == "1.2.0" and str(cff.get("version")) == "2.0.0"
    ok = ok and cff.get("repository-code") == "https://github.com/Mr-Godot/fisca-v2-free"
    check(ok, "CITATION.cff is valid YAML with cff-version 1.2.0, version 2.0.0, and the repository URL")


def check_installer() -> None:
    proc = subprocess.run(
        [sys.executable, str(ROOT / "harnesses/install.py"), "--dry-run", "--target", "all"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    check(proc.returncode == 0, f"install.py --dry-run --target all exits 0 (got {proc.returncode})")


def check_style_and_strings(files: list[Path]) -> None:
    md_files = [f for f in files if f.suffix in {".md", ".mdc"}
                and not STYLE_EXCLUDE.intersection(f.relative_to(ROOT).parts)]
    for f in md_files:
        rel = f.relative_to(ROOT)
        text = f.read_text(encoding="utf-8")
        check("\u2014" not in text, f"no em dash: {rel}")
        prose = strip_code(text)
        prose = _no_links(prose)
        check(" -- " not in prose and not re.search(r"\w--\w", prose),
              f"no fake double-hyphen dash: {rel}")
        check_tables(rel, text)

    for f in files:
        rel = f.relative_to(ROOT)
        text = f.read_text(encoding="utf-8")
        if f.name == "verify_repo.py":
            continue  # this file lists the forbidden strings on purpose
        hits = [s for s in FORBIDDEN if s.lower() in text.lower()]
        hits += [s for s in FORBIDDEN_CASE_SENSITIVE if s in text]
        # Never echo private denylist terms; report only how many matched.
        check(not hits, f"no private or internal strings: {rel}" + (f" ({len(hits)} match(es))" if hits else ""))
        if f.suffix not in {".md", ".mdc"}:
            check("\u2014" not in text, f"no em dash: {rel}")


def _no_links(prose: str) -> str:
    # Badge URLs escape dashes as "--" (for example shields.io); ignore URLs.
    return re.sub(r"https?://\S+", "", prose)


def check_tables(rel: Path, text: str) -> None:
    in_fence = False
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if line.lstrip().startswith("|") and re.match(r"^\s*\|[\s:|-]+\|\s*$", nxt):
            first = line.strip().strip("|").split("|")[0].strip()
            check(first == "#", f"table starts with # column: {rel}:{i + 1}")


def check_csv() -> None:
    for rel, expected in CSV_ROWS.items():
        with open(ROOT / rel, newline="", encoding="utf-8") as fh:
            rows = list(csv.reader(fh))
        check(rows[0] == CSV_HEADER, f"documented CSV header: {rel}")
        check(len(rows) - 1 == expected, f"{expected} synthetic rows: {rel} (found {len(rows) - 1})")
        bad = [r for r in rows[1:] if r[0][:4] != "2025"]
        check(not bad, f"all rows dated 2025: {rel}")


def main() -> int:
    load_private_denylist()
    files = scoped_files()
    check_json()
    check_frontmatter()
    check_installer()
    check_style_and_strings(files)
    check_csv()

    failed = [m for ok, m in results if not ok]
    for ok, message in results:
        if not ok or "-v" in sys.argv:
            print(f"{'PASS' if ok else 'FAIL'}  {message}")
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed across {len(files)} files.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
