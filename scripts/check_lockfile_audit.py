#!/usr/bin/env python3
"""G6 — when lockfiles change, run available audit tools (fail closed if findings).

If no audit tool is installed, warn and exit 0 (do not block offline sandboxes).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import date, datetime, timezone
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


def _load_npm_allowlist(
    repo: Path, today: date | None = None
) -> tuple[set[str], list[str]]:
    allow_path = repo / ".agents" / "audit-allow.json"
    if not allow_path.is_file():
        return set(), []
    try:
        data = json.loads(allow_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return set(), [f"invalid {allow_path}: {exc}"]
    entries = data.get("npm")
    if not isinstance(entries, list):
        return set(), [f"invalid {allow_path}: 'npm' must be a list"]
    ref_day = today or datetime.now(timezone.utc).date()
    allowed: set[str] = set()
    errors: list[str] = []
    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"invalid {allow_path} entry[{idx}]: expected object")
            continue
        ghsa = str(entry.get("ghsa") or "").strip()
        owner = str(entry.get("owner") or "").strip()
        reason = str(entry.get("reason") or "").strip()
        exp_raw = str(entry.get("expires") or "").strip()
        if not (ghsa and owner and reason and exp_raw):
            errors.append(f"invalid {allow_path} entry[{idx}]: missing ghsa/owner/reason/expires")
            continue
        try:
            exp_day = date.fromisoformat(exp_raw)
        except ValueError:
            errors.append(f"invalid {allow_path} entry[{idx}] ({ghsa}): bad expires {exp_raw!r}")
            continue
        if exp_day < ref_day:
            errors.append(f"expired {allow_path} entry ({ghsa}, expired {exp_raw})")
            continue
        allowed.add(ghsa)
    return allowed, errors


def _extract_high_advisories(stdout: str) -> set[str] | None:
    try:
        data = json.loads(stdout)
    except ValueError:
        return None
    vulns = data.get("vulnerabilities")
    if not isinstance(vulns, dict):
        return None
    advisories: set[str] = set()
    for v in vulns.values():
        if not isinstance(v, dict):
            continue
        for item in v.get("via") or []:
            if isinstance(item, dict) and item.get("severity") in {"high", "critical"}:
                url = str(item.get("url") or "")
                ghsa = url.rsplit("/", 1)[-1] if url else str(item.get("source") or "")
                if ghsa:
                    advisories.add(ghsa)
    return advisories


def _audit_npm_dir(repo: Path, lock_dir: Path) -> tuple[bool, list[str]]:
    r = subprocess.run(
        ["npm", "audit", "--audit-level=high", "--json"],
        cwd=str(lock_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    if r.returncode == 0:
        return False, [f"npm audit clean (high+) in {lock_dir}"]
    allowed, allow_errs = _load_npm_allowlist(repo)
    advisories = _extract_high_advisories(r.stdout or "")
    msgs: list[str] = list(allow_errs)
    failed = bool(allow_errs)
    if advisories is None or not advisories:
        return True, [*msgs, f"npm audit reported high+ issues in {lock_dir}"]
    unallowed = sorted(advisories - allowed)
    if unallowed:
        return True, [
            *msgs,
            f"npm audit reported unallowlisted high+ issues in {lock_dir}: {', '.join(unallowed)}",
        ]
    if not allow_errs:
        msgs.append(f"npm audit ok in {lock_dir} (allowlisted: {', '.join(sorted(advisories))})")
    return failed, msgs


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
            dir_failed, dir_msgs = _audit_npm_dir(repo, lock_dir)
            if dir_failed:
                failed = True
            msgs.extend(dir_msgs)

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
