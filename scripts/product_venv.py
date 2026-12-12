#!/usr/bin/env python3
"""Locate product virtualenv interpreters without collapsing Unix venv symlinks.

On Linux/macOS, ``.venv/bin/python`` is often a symlink to the base system
interpreter. ``Path.resolve()`` follows that link to e.g. ``/usr/bin/python3``,
which **drops venv site-packages** (``pytest`` missing). Night-shift smoke then
fails with ``No module named pytest`` even when ``.venv`` has pytest installed.

Use an absolute path that still lives under ``.venv`` / ``venv``:
- Windows: prefer ``.venv\\Scripts\\python.exe``
- POSIX: prefer ``.venv/bin/python`` then ``python3``

Shared by ``product_smoke``, ``night_shift_readiness``, and
``night_shift_all_products`` (SoT in agent-harness; installed into products).
"""
from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path


def _main_worktree_root(root: Path) -> Path | None:
    """Return the main checkout root when *root* is a linked git worktree."""
    git_entry = root / ".git"
    if not git_entry.is_file():
        return None
    try:
        raw = git_entry.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    gitdir_str = ""
    for line in raw.splitlines():
        if line.startswith("gitdir:"):
            gitdir_str = line.split(":", 1)[1].strip()
            break
    if not gitdir_str:
        return None
    gitdir = Path(gitdir_str)
    if not gitdir.is_absolute():
        gitdir = (root / gitdir).resolve()
    else:
        gitdir = gitdir.resolve()
    commondir_file = gitdir / "commondir"
    common_dir: Path | None = None
    if commondir_file.is_file():
        try:
            cd_text = commondir_file.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            cd_text = ""
        if cd_text:
            cd_path = Path(cd_text)
            common_dir = (gitdir / cd_path).resolve() if not cd_path.is_absolute() else cd_path.resolve()
    elif gitdir.parent.name == "worktrees":
        common_dir = gitdir.parent.parent.resolve()
    if common_dir is None or common_dir.name != ".git":
        return None
    main_root = common_dir.parent
    if not main_root.is_dir() or main_root == root.resolve():
        return None
    return main_root


def _find_venv_in_root(root: Path, candidates: Sequence[Path]) -> Path | None:
    for rel in candidates:
        cand = root / rel
        try:
            if not cand.is_file():
                continue
        except OSError:
            continue
        # absolute() does not resolve symlinks (unlike resolve()).
        return cand.absolute()
    return None


def product_venv_python(product_root: Path) -> Path | None:
    """Return path to product venv interpreter, or None if missing."""
    root = product_root.expanduser()
    if not root.is_absolute():
        root = root.absolute()

    if sys.platform == "win32":
        candidates: list[Path] = [
            Path(".venv") / "Scripts" / "python.exe",
            Path("venv") / "Scripts" / "python.exe",
            Path(".venv") / "bin" / "python.exe",
            Path(".venv") / "bin" / "python",
            Path(".venv") / "bin" / "python3",
        ]
    else:
        candidates = [
            Path(".venv") / "bin" / "python",
            Path(".venv") / "bin" / "python3",
            Path("venv") / "bin" / "python",
            Path("venv") / "bin" / "python3",
            Path(".venv") / "Scripts" / "python.exe",
            Path("venv") / "Scripts" / "python.exe",
        ]

    found = _find_venv_in_root(root, candidates)
    if found is not None:
        return found
    main_root = _main_worktree_root(root)
    if main_root is not None:
        return _find_venv_in_root(main_root, candidates)
    return None


def rewrite_smoke_python(cmd: Sequence[str], product_root: Path) -> list[str]:
    """Replace bare python/python3/py with product venv interpreter when present."""
    if not cmd or cmd[0] not in ("python", "python3", "py"):
        return list(cmd)
    vpy = product_venv_python(product_root)
    if vpy is None:
        return list(cmd)
    out = list(cmd)
    out[0] = str(vpy)
    return out
