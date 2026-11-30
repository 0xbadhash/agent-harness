#!/usr/bin/env python3
"""G6 — when lockfiles change, run available audit tools (fail closed if findings).

If no audit tool is installed, warn and exit 0 (do not block offline sandboxes).
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

LOCK_NAMES = {
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "requirements.txt",
    "requirements-lock.txt",
    "Pipfile.lock",
    "poetry.lock",
    "uv.lock",
    "Cargo.lock",
}


def _changed(repo: Path, base: str, head: str) -> list[str]:
    last_err = ""
    for sep in ("...", ".."):
        r = subprocess.run(
            ["git", "diff", "--name-only", "--diff-filter=ACMR", f"{base}{sep}{head}"],
            cwd=str(repo),
            capture_output=True,
            text=True,
            check=False,
        )
        if r.returncode == 0:
            return [ln.strip() for ln in (r.stdout or "").splitlines() if ln.strip()]
        last_err = (r.stderr or "").strip() or f"exit {r.returncode}"
    raise RuntimeError(f"git diff failed for {base}..{head}: {last_err}")


def _is_git_repo(repo: Path) -> bool:
    chk = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--is-inside-work-tree"],
        capture_output=True,
        text=True,
        check=False,
    )
    return chk.returncode == 0 and "true" in (chk.stdout or "")


def check(repo: Path, base: str, head: str) -> tuple[bool, list[str]]:
    repo = repo.resolve()
    try:
        changed = _changed(repo, base, head)
    except RuntimeError as exc:
        if not _is_git_repo(repo):
            return True, ["ok: not a git repo"]
        return False, [f"fail: {exc}"]
    locks = [c for c in changed if Path(c).name in LOCK_NAMES]
    if not locks:
        return True, ["ok: no lockfile changes"]

    msgs: list[str] = [f"lockfiles: {', '.join(locks)}"]
    ran = False
    failed = False

    npm_locks = [c for c in locks if Path(c).name in {"package-lock.json", "pnpm-lock.yaml", "yarn.lock"}]
    if npm_locks and shutil.which("npm"):
        seen_dirs: set[Path] = set()
        for c in npm_locks:
            lock_dir = (repo / c).parent
            if lock_dir in seen_dirs or not (lock_dir / "package.json").is_file():
                continue
            seen_dirs.add(lock_dir)
            ran = True
            r = subprocess.run(
                ["npm", "audit", "--audit-level=high"],
                cwd=str(lock_dir),
                capture_output=True,
                text=True,
                check=False,
            )
            if r.returncode != 0:
                failed = True
                msgs.append(f"npm audit reported high+ issues in {lock_dir}")
            else:
                msgs.append(f"npm audit clean (high+) in {lock_dir}")

    py_locks = any(
        Path(c).name in {"requirements.txt", "requirements-lock.txt", "Pipfile.lock", "poetry.lock", "uv.lock"}
        for c in locks
    )
    if py_locks:
        pip_audit = shutil.which("pip-audit")
        if pip_audit:
            ran = True
            r = subprocess.run(
                [pip_audit],
                cwd=str(repo),
                capture_output=True,
                text=True,
                check=False,
            )
            if r.returncode != 0:
                failed = True
                msgs.append("pip-audit reported issues")
            else:
                msgs.append("pip-audit clean")

    cargo_locks = [c for c in locks if Path(c).name == "Cargo.lock"]
    if cargo_locks:
        cargo_audit = shutil.which("cargo-audit")
        if cargo_audit:
            seen_cargo: set[Path] = set()
            for c in cargo_locks:
                lock_dir = (repo / c).parent
                if lock_dir in seen_cargo:
                    continue
                seen_cargo.add(lock_dir)
                ran = True
                r = subprocess.run(
                    [cargo_audit, "audit"],
                    cwd=str(lock_dir),
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if r.returncode != 0:
                    failed = True
                    msgs.append(f"cargo-audit reported issues in {lock_dir}")
                else:
                    msgs.append(f"cargo-audit clean in {lock_dir}")

    if not ran:
        strict = os.environ.get("SCANNER_STRICT", "").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
        if strict:
            msgs.append(
                "fail: SCANNER_STRICT set but no audit tool available "
                "(install npm, pip-audit, or cargo-audit)"
            )
            return False, msgs
        msgs.append(
            "warn: no audit tool available — skipped "
            "(install npm or pip-audit for fail-closed; set SCANNER_STRICT=1 to fail)"
        )
        return True, msgs
    if failed:
        return False, msgs
    return True, msgs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", type=Path, default=Path("."))
    ap.add_argument("--base", default="HEAD~1")
    ap.add_argument("--head", default="HEAD")
    args = ap.parse_args(argv)
    ok, msgs = check(args.repo.resolve(), args.base, args.head)
    for m in msgs:
        print(("✅ " if ok else "❌ ") + m)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
