"""Path-traversal protection for every workspace, import and export path."""

from __future__ import annotations

import os
from pathlib import Path


class UnsafePathError(ValueError):
    """Raised when a path escapes its allowed root or is otherwise unsafe."""


def safe_resolve_within(root: str | os.PathLike[str], candidate: str | os.PathLike[str]) -> Path:
    """Resolve ``candidate`` and guarantee it stays inside ``root``.

    Relative candidates are joined to ``root``. Absolute candidates are
    accepted only when they already live inside ``root``. Symlinks are
    resolved before the containment check, so a link pointing outside the
    root is rejected as well. NUL bytes are always rejected.
    """
    raw = os.fspath(candidate)
    if "\x00" in raw:
        raise UnsafePathError("path contains a NUL byte")
    if not raw.strip():
        raise UnsafePathError("empty path")
    root_path = Path(root).expanduser().resolve()
    if root_path == Path(root_path.anchor):
        raise UnsafePathError("the workspace cannot be the filesystem root")
    cand = Path(raw).expanduser()
    if not cand.is_absolute():
        cand = root_path / cand
    resolved = cand.resolve()
    if resolved != root_path and root_path not in resolved.parents:
        raise UnsafePathError("path escapes the allowed workspace directory")
    return resolved
