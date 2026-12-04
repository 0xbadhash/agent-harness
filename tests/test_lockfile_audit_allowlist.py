"""Tests for expiring GHSA allowlist support in check_lockfile_audit."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_lockfile_audit as cla


def _setup_repo(tmp_path: Path, allow_entries: list[dict] | None = None) -> Path:
    (tmp_path / "app").mkdir(parents=True)
    (tmp_path / "app" / "package.json").write_text('{"name":"app"}\n', encoding="utf-8")
    (tmp_path / "app" / "package-lock.json").write_text("{}\n", encoding="utf-8")
    if allow_entries is not None:
        (tmp_path / ".agents").mkdir(parents=True)
        (tmp_path / ".agents" / "audit-allow.json").write_text(
            json.dumps({"npm": allow_entries}), encoding="utf-8"
        )
    return tmp_path


def _audit_payload(*ghsas: tuple[str, str]) -> str:
    vulns = {
        f"pkg-{i}": {
            "severity": sev,
            "via": [{"severity": sev, "url": f"https://github.com/advisories/{ghsa}"}],
        }
        for i, (ghsa, sev) in enumerate(ghsas)
    }
    return json.dumps({"vulnerabilities": vulns})


def test_clean_npm_audit_passes(tmp_path: Path, monkeypatch) -> None:
    repo = _setup_repo(tmp_path)
    monkeypatch.setattr(cla, "_changed", lambda *a: ["app/package-lock.json"])
    monkeypatch.setattr(cla.shutil, "which", lambda n: "/usr/bin/npm" if n == "npm" else None)
    monkeypatch.setattr(
        cla.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(returncode=0, stdout="{}", stderr=""),
    )
    ok, msgs = cla.check(repo, "a", "b")
    assert ok is True
    assert any("clean" in m for m in msgs)


def test_unallowlisted_high_fails_closed(tmp_path: Path, monkeypatch) -> None:
    repo = _setup_repo(tmp_path)
    monkeypatch.setattr(cla, "_changed", lambda *a: ["app/package-lock.json"])
    monkeypatch.setattr(cla.shutil, "which", lambda n: "/usr/bin/npm" if n == "npm" else None)
    monkeypatch.setattr(
        cla.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(
            returncode=1, stdout=_audit_payload(("GHSA-1111-2222-3333", "high")), stderr=""
        ),
    )
    ok, msgs = cla.check(repo, "a", "b")
    assert ok is False
    assert any("GHSA-1111-2222-3333" in m for m in msgs)


def test_unexpired_allowlisted_ghsa_passes(tmp_path: Path, monkeypatch) -> None:
    repo = _setup_repo(
        tmp_path,
        [
            {
                "ghsa": "GHSA-3gc7-fjrx-p6mg",
                "owner": "team",
                "reason": "upstream pending",
                "expires": "2099-01-01",
            }
        ],
    )
    monkeypatch.setattr(cla, "_changed", lambda *a: ["app/package-lock.json"])
    monkeypatch.setattr(cla.shutil, "which", lambda n: "/usr/bin/npm" if n == "npm" else None)
    monkeypatch.setattr(
        cla.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(
            returncode=1, stdout=_audit_payload(("GHSA-3gc7-fjrx-p6mg", "high")), stderr=""
        ),
    )
    ok, msgs = cla.check(repo, "a", "b")
    assert ok is True
    assert any("allowlisted: GHSA-3gc7-fjrx-p6mg" in m for m in msgs)


def test_expired_allowlist_entry_fails_closed(tmp_path: Path, monkeypatch) -> None:
    repo = _setup_repo(
        tmp_path,
        [
            {
                "ghsa": "GHSA-3gc7-fjrx-p6mg",
                "owner": "team",
                "reason": "upstream pending",
                "expires": "2020-01-01",
            }
        ],
    )
    monkeypatch.setattr(cla, "_changed", lambda *a: ["app/package-lock.json"])
    monkeypatch.setattr(cla.shutil, "which", lambda n: "/usr/bin/npm" if n == "npm" else None)
    monkeypatch.setattr(
        cla.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(
            returncode=1, stdout=_audit_payload(("GHSA-3gc7-fjrx-p6mg", "high")), stderr=""
        ),
    )
    ok, msgs = cla.check(repo, "a", "b")
    assert ok is False
    assert any("expired" in m for m in msgs)


def test_invalid_json_audit_output_fails_closed(tmp_path: Path, monkeypatch) -> None:
    repo = _setup_repo(tmp_path)
    monkeypatch.setattr(cla, "_changed", lambda *a: ["app/package-lock.json"])
    monkeypatch.setattr(cla.shutil, "which", lambda n: "/usr/bin/npm" if n == "npm" else None)
    monkeypatch.setattr(
        cla.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(returncode=1, stdout="not-json", stderr=""),
    )
    ok, _ = cla.check(repo, "a", "b")
    assert ok is False
