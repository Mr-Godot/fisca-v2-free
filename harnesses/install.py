#!/usr/bin/env python3
"""Install the fisca-v2-free agent skill into an AI model harness.

Zero dependencies (Python 3.11+ standard library only).

Examples:
    python3 harnesses/install.py --target claude --global
    python3 harnesses/install.py --target all --project ~/tax-2025 --dry-run
    python3 harnesses/install.py --target cursor --project . --symlink

Safety:
    * Never overwrites a different existing file unless --force is given,
      and --force always keeps a numbered .bak copy first.
    * Every destination must resolve inside the chosen base directory
      (the project directory or your home directory).
    * --dry-run prints the plan and touches nothing.

Exit codes: 0 success, 1 conflicts or failures, 2 usage or path errors.

Part of fisca-v2-free by Mr-Godot (https://github.com/Mr-Godot/fisca-v2-free).
PolyForm Noncommercial License 1.0.0.
"""

from __future__ import annotations

import argparse
import filecmp
import os
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

SKILL_NAME = "fisca-v2-free"
REPO_ROOT = Path(__file__).resolve().parent.parent
SHARED_SKILL = f".agents/skills/{SKILL_NAME}/SKILL.md"

# target -> {"project": [(source, destination)], "global": [(source, destination)]}
# Sources are relative to the repository root. Destinations are relative to
# the project directory (project mode) or the home directory (global mode).
TARGETS: dict[str, dict[str, list[tuple[str, str]]]] = {
    "claude": {
        "project": [("SKILL.md", f".claude/skills/{SKILL_NAME}/SKILL.md")],
        "global": [("SKILL.md", f".claude/skills/{SKILL_NAME}/SKILL.md")],
    },
    "codex": {
        "project": [("AGENTS.md", "AGENTS.md"), ("SKILL.md", SHARED_SKILL)],
        "global": [("SKILL.md", f".codex/skills/{SKILL_NAME}/SKILL.md")],
    },
    "gemini": {
        "project": [("GEMINI.md", "GEMINI.md"), ("SKILL.md", SHARED_SKILL)],
        "global": [("SKILL.md", f".gemini/skills/{SKILL_NAME}/SKILL.md")],
    },
    "cursor": {
        "project": [(".cursor/rules/fisca.mdc", ".cursor/rules/fisca.mdc"), ("SKILL.md", SHARED_SKILL)],
        "global": [],  # Cursor user rules live in the app settings, not on disk.
    },
    "opencode": {
        "project": [("AGENTS.md", "AGENTS.md"), ("SKILL.md", SHARED_SKILL)],
        "global": [("SKILL.md", f".config/opencode/skills/{SKILL_NAME}/SKILL.md")],
    },
}

GLOBAL_NOTES = {
    "cursor": "Cursor has no on-disk global rules. Paste SKILL.md into Cursor Settings > Rules, "
    "or use --project DIR.",
}


class InstallError(Exception):
    """A path or usage problem that stops the install before any write."""


@dataclass(frozen=True)
class Step:
    target: str
    source: Path
    dest: Path
    base: Path

    @property
    def shown(self) -> str:
        rel = self.dest.relative_to(self.base)
        return f"{'~' if self.base == Path.home().resolve() else '.'}/{rel.as_posix()}"


def _inside(path: Path, base: Path) -> bool:
    try:
        path.relative_to(base)
        return True
    except ValueError:
        return False


def resolve_base(project: str | None, use_global: bool) -> Path:
    if use_global:
        base = Path.home().resolve()
    else:
        raw = Path(project if project is not None else ".").expanduser()
        if not raw.exists():
            raise InstallError(f"project directory does not exist: {raw}")
        if not raw.is_dir():
            raise InstallError(f"project path is not a directory: {raw}")
        base = raw.resolve()
    if base == Path(base.anchor):
        raise InstallError("refusing to install into a filesystem root")
    return base


def build_plan(targets: list[str], base: Path, use_global: bool) -> tuple[list[Step], list[str]]:
    mode = "global" if use_global else "project"
    steps: list[Step] = []
    notes: list[str] = []
    seen: dict[Path, Path] = {}
    for target in targets:
        pairs = TARGETS[target][mode]
        if not pairs and target in GLOBAL_NOTES and use_global:
            notes.append(f"{target}: {GLOBAL_NOTES[target]}")
        for src_rel, dest_rel in pairs:
            source = (REPO_ROOT / src_rel).resolve()
            if not source.is_file():
                raise InstallError(f"missing source file in repository: {src_rel}")
            # Resolve the parent (following any existing symlinks) and keep the
            # final name, so a symlinked folder cannot redirect writes elsewhere.
            dest_unresolved = base / dest_rel
            dest = dest_unresolved.parent.resolve() / dest_unresolved.name
            if not _inside(dest, base):
                raise InstallError(f"destination escapes base directory: {dest_rel}")
            if dest in seen:
                if seen[dest] != source:
                    raise InstallError(f"two different sources map to {dest_rel}")
                continue
            seen[dest] = source
            steps.append(Step(target, source, dest, base))
    return steps, notes


def classify(step: Step) -> str:
    """Return create, same-file, up-to-date, conflict, or blocked."""
    dest = step.dest
    if dest.is_symlink() or dest.exists():
        if dest.exists() and dest.resolve() == step.source:
            return "same-file" if not dest.is_symlink() else "up-to-date"
        if dest.is_dir():
            return "blocked"
        if dest.is_file() and filecmp.cmp(dest, step.source, shallow=False):
            return "up-to-date"
        return "conflict"
    for parent in dest.parents:
        if parent == step.base:
            break
        if parent.exists() and not parent.is_dir():
            return "blocked"
    return "create"


def backup_path(dest: Path) -> Path:
    candidate = dest.with_name(dest.name + ".bak")
    n = 1
    while candidate.exists() or candidate.is_symlink():
        candidate = dest.with_name(f"{dest.name}.bak.{n}")
        n += 1
    return candidate


def write(step: Step, symlink: bool) -> None:
    step.dest.parent.mkdir(parents=True, exist_ok=True)
    if symlink:
        step.dest.symlink_to(step.source)
        return
    fd, tmp = tempfile.mkstemp(prefix=".fisca-install-", dir=step.dest.parent)
    os.close(fd)
    try:
        shutil.copyfile(step.source, tmp)
        shutil.copymode(step.source, tmp)
        os.replace(tmp, step.dest)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def run(args: argparse.Namespace) -> int:
    targets = list(TARGETS) if args.target == "all" else [args.target]
    base = resolve_base(args.project, args.use_global)
    steps, notes = build_plan(targets, base, args.use_global)

    prefix = "[dry-run] " if args.dry_run else ""
    mode = "global (home directory)" if args.use_global else f"project ({base})"
    print(f"{prefix}fisca-v2-free skill installer: target={args.target}, mode={mode}")
    for note in notes:
        print(f"{prefix}note     {note}")

    problems = 0
    for step in steps:
        state = classify(step)
        label = f"{step.shown}  <-  {step.source.relative_to(REPO_ROOT).as_posix()}"
        if state == "same-file":
            print(f"{prefix}skip     {label} (destination is the source file)")
        elif state == "up-to-date":
            print(f"{prefix}skip     {label} (already up to date)")
        elif state == "blocked":
            print(f"{prefix}ERROR    {label} (a directory or file is in the way)")
            problems += 1
        elif state == "conflict" and not args.force:
            print(f"{prefix}CONFLICT {label} (exists with different content; rerun with --force to replace it, a .bak copy is kept)")
            problems += 1
        else:
            verb = "replace " if state == "conflict" else "create  "
            how = "symlink" if args.symlink else "copy"
            if args.dry_run:
                print(f"{prefix}{verb} {label} ({how})")
                continue
            try:
                if state == "conflict":
                    bak = backup_path(step.dest)
                    step.dest.rename(bak)
                    print(f"backup   {step.shown} -> {bak.name}")
                write(step, args.symlink)
                print(f"{verb} {label} ({how})")
            except OSError as exc:
                print(f"ERROR    {label} ({exc})")
                problems += 1

    if problems:
        print(f"{prefix}{problems} problem(s). Nothing was overwritten.")
        return 1
    if not steps:
        print(f"{prefix}nothing to install for this target and mode.")
    print(f"{prefix}done. Next: run `fisca doctor`, then read SKILL.md section 4.")
    return 0


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="install.py",
        description="Install the fisca-v2-free skill for an AI model harness.",
    )
    parser.add_argument("--target", required=True, choices=[*TARGETS, "all"], help="harness to install for")
    where = parser.add_mutually_exclusive_group()
    where.add_argument("--project", metavar="DIR", help="install into this project directory (default: current directory)")
    where.add_argument("--global", dest="use_global", action="store_true", help="install into your home directory")
    parser.add_argument("--symlink", action="store_true", help="symlink to this repository instead of copying")
    parser.add_argument("--force", action="store_true", help="replace different existing files (keeps a .bak copy)")
    parser.add_argument("--dry-run", action="store_true", help="print the plan without changing anything")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        return run(args)
    except InstallError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
