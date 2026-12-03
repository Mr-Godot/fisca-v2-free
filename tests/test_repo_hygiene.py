"""Public-code hygiene: no em dashes, fake double-hyphen dashes, local paths or PII."""

from pathlib import Path

import pytest

from fisca_free.privacy import scan_directory

ROOT = Path(__file__).resolve().parent.parent
EM_DASH = chr(0x2014)
DOUBLE_HYPHEN = " " + "-" * 2 + " "
LOCAL_PATHS = ("/Use" + "rs/", "C:" + "\\", "/ho" + "me/")
TEXT_SUFFIXES = {".py", ".json", ".md", ".toml", ".html", ".txt", ".cfg", ".css", ".js", ".csv", ".mdc", ".cff"}


def repo_files():
    skip_dirs = {".git", ".venv", "__pycache__", ".pytest_cache", "LICENSES", ".plans"}
    skip_files = {"harnesses/verify_repo.py", "tests/test_repo_hygiene.py"}
    for path in ROOT.rglob("*"):
        if any(part in skip_dirs or part.endswith(".egg-info") for part in path.parts):
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel in skip_files:
            continue
        if path.is_file() and path.suffix in TEXT_SUFFIXES:
            yield path


@pytest.mark.parametrize("needle", [EM_DASH, DOUBLE_HYPHEN, *LOCAL_PATHS])
def test_no_forbidden_strings(needle):
    offenders = [p.relative_to(ROOT).as_posix() for p in repo_files() if needle in p.read_text(encoding="utf-8")]
    assert offenders == []


def test_package_data_passes_privacy_scan():
    assert scan_directory(ROOT / "fisca_free") == []


def test_no_network_modules_imported_by_package():
    banned = ("import requests", "import urllib.request", "from urllib.request", "import httpx", "socket.connect")
    for path in (ROOT / "fisca_free").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for b in banned:
            assert b not in text, (path.name, b)
