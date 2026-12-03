"""Tests for harnesses/install.py. Run with: python3 -m pytest harnesses/tests"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
INSTALLER = HERE.parent / "install.py"
REPO = HERE.parent.parent

spec = importlib.util.spec_from_file_location("fisca_install", INSTALLER)
install = importlib.util.module_from_spec(spec)
sys.modules["fisca_install"] = install
spec.loader.exec_module(install)


def run(*args: str, home: Path | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    if home is not None:
        env["HOME"] = str(home)
    return subprocess.run(
        [sys.executable, str(INSTALLER), *args], capture_output=True, text=True, env=env, check=False
    )


def tree(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*"))


def test_dry_run_all_in_repo_exits_zero_and_writes_nothing():
    before = tree(REPO)
    result = run("--target", "all", "--dry-run", "--project", str(REPO))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run]" in result.stdout
    assert tree(REPO) == before


def test_dry_run_into_empty_project_writes_nothing(tmp_path):
    result = run("--target", "all", "--dry-run", "--project", str(tmp_path))
    assert result.returncode == 0
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "target, expected",
    [
        ("claude", [".claude/skills/fisca-v2-free/SKILL.md"]),
        ("codex", ["AGENTS.md", ".agents/skills/fisca-v2-free/SKILL.md"]),
        ("gemini", ["GEMINI.md", ".agents/skills/fisca-v2-free/SKILL.md"]),
        ("cursor", [".cursor/rules/fisca.mdc", ".agents/skills/fisca-v2-free/SKILL.md"]),
        ("opencode", ["AGENTS.md", ".agents/skills/fisca-v2-free/SKILL.md"]),
    ],
)
def test_project_install_per_target(tmp_path, target, expected):
    result = run("--target", target, "--project", str(tmp_path))
    assert result.returncode == 0, result.stdout
    for rel in expected:
        dest = tmp_path / rel
        assert dest.is_file(), rel
        assert dest.read_text() == (REPO / install.TARGETS[target]["project"][
            [d for _, d in install.TARGETS[target]["project"]].index(rel)
        ][0]).read_text()


def test_rerun_is_idempotent(tmp_path):
    assert run("--target", "all", "--project", str(tmp_path)).returncode == 0
    again = run("--target", "all", "--project", str(tmp_path))
    assert again.returncode == 0
    assert "already up to date" in again.stdout
    assert "create" not in again.stdout


def test_no_silent_overwrite(tmp_path):
    (tmp_path / "AGENTS.md").write_text("my own agent rules\n")
    result = run("--target", "codex", "--project", str(tmp_path))
    assert result.returncode == 1
    assert "CONFLICT" in result.stdout
    assert (tmp_path / "AGENTS.md").read_text() == "my own agent rules\n"


def test_force_keeps_backup(tmp_path):
    (tmp_path / "AGENTS.md").write_text("mine\n")
    (tmp_path / "AGENTS.md.bak").write_text("older backup\n")
    result = run("--target", "codex", "--project", str(tmp_path), "--force")
    assert result.returncode == 0, result.stdout
    assert (tmp_path / "AGENTS.md").read_text() == (REPO / "AGENTS.md").read_text()
    assert (tmp_path / "AGENTS.md.bak").read_text() == "older backup\n"
    assert (tmp_path / "AGENTS.md.bak.1").read_text() == "mine\n"


def test_symlink_mode(tmp_path):
    result = run("--target", "claude", "--project", str(tmp_path), "--symlink")
    assert result.returncode == 0
    link = tmp_path / ".claude/skills/fisca-v2-free/SKILL.md"
    assert link.is_symlink()
    assert link.resolve() == (REPO / "SKILL.md").resolve()
    assert "already up to date" in run("--target", "claude", "--project", str(tmp_path), "--symlink").stdout


def test_global_install_uses_home(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    result = run("--target", "all", "--global", home=home)
    assert result.returncode == 0, result.stdout
    for rel in [
        ".claude/skills/fisca-v2-free/SKILL.md",
        ".codex/skills/fisca-v2-free/SKILL.md",
        ".gemini/skills/fisca-v2-free/SKILL.md",
        ".config/opencode/skills/fisca-v2-free/SKILL.md",
    ]:
        assert (home / rel).is_file(), rel
    assert "Cursor has no on-disk global rules" in result.stdout


def test_missing_project_dir_is_usage_error(tmp_path):
    result = run("--target", "claude", "--project", str(tmp_path / "missing"))
    assert result.returncode == 2
    assert "does not exist" in result.stderr


def test_project_must_be_directory(tmp_path):
    f = tmp_path / "file.txt"
    f.write_text("x")
    assert run("--target", "claude", "--project", str(f)).returncode == 2


def test_symlinked_folder_cannot_escape_base(tmp_path):
    project = tmp_path / "project"
    outside = tmp_path / "outside"
    project.mkdir()
    outside.mkdir()
    (project / ".claude").symlink_to(outside, target_is_directory=True)
    result = run("--target", "claude", "--project", str(project))
    assert result.returncode == 2
    assert "escapes base directory" in result.stderr
    assert list(outside.iterdir()) == []


def test_project_and_global_are_exclusive(tmp_path):
    assert run("--target", "claude", "--project", str(tmp_path), "--global").returncode == 2


def test_blocked_by_directory(tmp_path):
    (tmp_path / "AGENTS.md").mkdir()
    result = run("--target", "codex", "--project", str(tmp_path))
    assert result.returncode == 1
    assert "in the way" in result.stdout


def test_copied_file_is_readable(tmp_path):
    run("--target", "claude", "--project", str(tmp_path))
    dest = tmp_path / ".claude/skills/fisca-v2-free/SKILL.md"
    assert dest.stat().st_mode & 0o444 == (REPO / "SKILL.md").stat().st_mode & 0o444
