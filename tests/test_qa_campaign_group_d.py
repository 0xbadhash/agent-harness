"""Regression tests for QA Campaign Group D (BUG-028 through BUG-039)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import check_edit_guard  # noqa: E402
import check_hardcodes  # noqa: E402
import check_lockfile_audit  # noqa: E402
import check_outer_loop  # noqa: E402
import check_secrets_diff  # noqa: E402
import check_security_paths  # noqa: E402
import compliance_engine  # noqa: E402
import hard_gates  # noqa: E402
import harness_shared_gates  # noqa: E402
import security_root_ioc_scan  # noqa: E402


def test_bug028_029_check_hardcodes_allow_and_win_home() -> None:
    assert not check_hardcodes._allowed_rel("src/latest_keys.py")
    assert check_hardcodes._allowed_rel("tests/test_something.py")
    assert check_hardcodes._allowed_rel("scripts/test_helper.py")
    assert check_hardcodes.WIN_HOME.search(r"C:\Users\alice\proj")
    assert check_hardcodes.WIN_HOME.search(r"C:\\Users\\alice\\proj")


def test_bug030_check_outer_loop_rejects_sibling_prefix_traversal(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    sibling = tmp_path / "repo-evil"
    root.mkdir()
    sibling.mkdir()
    (sibling / "secret.md").write_text("oops", encoding="utf-8")
    assert check_outer_loop._resolve(root, "../repo-evil/secret.md") is None


def test_bug031_032_check_edit_guard_root_dotenv_and_diff_fail_closed(tmp_path: Path) -> None:
    assert check_edit_guard._is_protected(".env.production")
    assert check_edit_guard._is_protected(".env.staging")
    assert check_edit_guard._is_protected("sub/.env.local")

    # git diff failure must fail closed rather than falling back to --cached
    fail_proc = subprocess.CompletedProcess(["git"], 128, "", "fatal: bad revision")
    with (
        mock.patch.object(check_edit_guard, "_is_git_repo", return_value=True),
        mock.patch.object(check_edit_guard.subprocess, "run", return_value=fail_proc),
    ):
        ok, msgs = check_edit_guard.check(tmp_path, base="bad", head="HEAD")
    assert not ok
    assert any("git diff failed" in m for m in msgs)


def test_bug033_034_security_paths_and_lockfile_audit(tmp_path: Path) -> None:
    (tmp_path / ".agents").mkdir()
    (tmp_path / ".agents" / "product_plugin.yaml").write_text(
        "security_paths:\n  - auth/\n", encoding="utf-8"
    )
    fail_proc = subprocess.CompletedProcess(["git"], 128, "", "bad rev")
    with (
        mock.patch.object(check_security_paths, "_is_git_repo", return_value=True),
        mock.patch.object(check_security_paths.subprocess, "run", return_value=fail_proc),
    ):
        ok, msgs = check_security_paths.check(tmp_path, "bad", "HEAD")
    assert not ok
    assert any("git diff failed" in m for m in msgs)

    with (
        mock.patch.object(check_lockfile_audit, "_is_git_repo", return_value=True),
        mock.patch.object(check_lockfile_audit.subprocess, "run", return_value=fail_proc),
    ):
        ok2, msgs2 = check_lockfile_audit.check(tmp_path, "bad", "HEAD")
    assert not ok2
    assert any("git diff failed" in m for m in msgs2)

    # Subdir package-lock.json runs npm audit in subdir; Cargo.lock runs cargo-audit
    web_dir = tmp_path / "web"
    web_dir.mkdir()
    (web_dir / "package.json").write_text("{}", encoding="utf-8")
    (web_dir / "package-lock.json").write_text("{}", encoding="utf-8")
    (tmp_path / "Cargo.lock").write_text("", encoding="utf-8")

    audit_cwds: list[str] = []

    def fake_run(cmd: list[str], cwd: str, **kwargs: object) -> subprocess.CompletedProcess[str]:
        audit_cwds.append(f"{cmd[0]}@{cwd}")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    with (
        mock.patch.object(
            check_lockfile_audit,
            "_changed",
            return_value=["web/package-lock.json", "Cargo.lock"],
        ),
        mock.patch.object(
            check_lockfile_audit.shutil,
            "which",
            side_effect=lambda name: f"/usr/bin/{name}" if name in {"npm", "cargo-audit"} else None,
        ),
        mock.patch.object(check_lockfile_audit.subprocess, "run", side_effect=fake_run),
    ):
        ok3, msgs3 = check_lockfile_audit.check(tmp_path, "HEAD~1", "HEAD")
    assert ok3
    assert any(str(web_dir) in c and "npm" in c for c in audit_cwds)
    assert any("cargo-audit" in c for c in audit_cwds)
    assert any("cargo-audit clean" in m for m in msgs3)


def test_bug035_check_secrets_diff_does_not_skip_src_fixture_loader() -> None:
    assert not check_secrets_diff._skip_secret_path("src/fixture_loader.py")
    assert not check_secrets_diff._skip_secret_path("src/testdata_helper.py")
    assert check_secrets_diff._skip_secret_path("tests/fixtures/sample.py")
    assert check_secrets_diff._skip_secret_path("testdata/keys.json")


def test_bug036_compliance_engine_fails_on_git_diff_error(tmp_path: Path) -> None:
    fail_proc = subprocess.CompletedProcess(["git"], 128, "", "fatal: bad diff")
    with (
        mock.patch.object(compliance_engine, "ROOT", tmp_path),
        mock.patch.object(compliance_engine.subprocess, "run", return_value=fail_proc),
    ):
        with pytest.raises(RuntimeError):
            compliance_engine._changed_files("bad..HEAD")


def test_bug037_hard_gates_secrets_ok_fails_closed_and_handles_empty_base(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir()
    (scripts_dir / "check_secrets_diff.py").write_text("", encoding="utf-8")

    seen_cmds: list[list[str]] = []

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen_cmds.append(cmd)
        if "rev-parse" in cmd:
            return subprocess.CompletedProcess(cmd, 0, "true\n", "")
        raise subprocess.TimeoutExpired(cmd, 120)

    with (
        mock.patch.object(hard_gates, "SCRIPTS", scripts_dir),
        mock.patch.object(hard_gates.subprocess, "run", side_effect=fake_run),
    ):
        ok = hard_gates._secrets_ok(tmp_path, "..HEAD")
    assert ok is False
    secret_cmd = [c for c in seen_cmds if "check_secrets_diff.py" in " ".join(c)][0]
    base_idx = secret_cmd.index("--base")
    assert secret_cmd[base_idx + 1] == "HEAD~1"


def test_bug038_security_root_ioc_scan_lockfile_handles_list_and_nested_v1(tmp_path: Path) -> None:
    arr_lock = tmp_path / "arr.json"
    arr_lock.write_text("[]", encoding="utf-8")
    assert security_root_ioc_scan.scan_lockfile(arr_lock) == []

    bad_pkg, bad_ver = next(iter(security_root_ioc_scan.MAL_SEED.items()))
    v1_lock = tmp_path / "package-lock.json"
    v1_lock.write_text(
        json.dumps(
            {
                "dependencies": {
                    "top-pkg": {
                        "version": "1.0.0",
                        "dependencies": {
                            bad_pkg: {"version": bad_ver},
                        },
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    hits = security_root_ioc_scan.scan_lockfile(v1_lock)
    assert any(f"{bad_pkg}@{bad_ver}" in h for h in hits)


def test_bug039_harness_shared_gates_null_jsonl_schema_zero_and_traversal(tmp_path: Path) -> None:
    jsonl = tmp_path / "runs.jsonl"
    jsonl.write_text('null\n{"run_id": "r1", "schema_version": 0}\n[]\n', encoding="utf-8")
    rows = harness_shared_gates.read_rows(jsonl)
    assert len(rows) == 1
    assert rows[0]["schema_version"] == 0

    outside = tmp_path.parent / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    report = harness_shared_gates.verify_evidence_chain(
        [{"step": "s1", "evidence_path": "../outside.txt", "evidence_sha256": "abc"}],
        root=tmp_path,
    )
    assert not report.ok
    assert any("escapes root" in f.reason for f in report.failures)
