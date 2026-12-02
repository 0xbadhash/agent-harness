"""Regression tests for QA campaign fixes (BUG-045 .. BUG-053)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def test_bug045_night_fail_remediate_reads_report_table(tmp_path: Path) -> None:
    import night_fail_remediate as nfr

    art = tmp_path / ".agents" / "artifacts"
    art.mkdir(parents=True)
    (art / "NIGHT_SHIFT_TODO.md").write_text(
        "# Night shift TODO\n**Overall:** FAIL\n- [ ] fix something\n",
        encoding="utf-8",
    )
    (art / "NIGHT_SHIFT_REPORT.md").write_text(
        "# Night shift readiness\n**Overall:** FAIL (1/3 gates)\n\n"
        "| Gate | Result | Exit | When else |\n"
        "|------|--------|------|-----------|\n"
        "| repo_hygiene | ✅ | 0 | x |\n"
        "| validate_full | ❌ | 1 | x |\n"
        "| product_smoke | ❌ | 2 | x |\n",
        encoding="utf-8",
    )
    overall, gates = nfr._status(tmp_path)
    assert overall == "FAIL"
    assert gates == ["validate_full", "product_smoke"]


def test_bug046_night_shift_readiness_maps_night_mode(tmp_path: Path, monkeypatch) -> None:
    import night_shift_readiness as nsr

    recorded: list[list[str]] = []

    def fake_run(name: str, cmd: list[str], *, timeout: int = 120) -> dict:
        recorded.append(cmd)
        return {"name": name, "cmd": cmd, "exit": 0, "ok": True, "stdout_tail": "", "stderr_tail": ""}

    fake_scripts = tmp_path / "scripts"
    fake_scripts.mkdir()
    (fake_scripts / "validate.py").write_text("# stub\n", encoding="utf-8")
    monkeypatch.setattr(nsr, "SCRIPTS", fake_scripts)
    monkeypatch.setattr(nsr, "ROOT", tmp_path)
    monkeypatch.setattr(nsr, "_run", fake_run)

    nsr.run_gates(quick=False, skip_live=True, plugin={"night_shift": {"validate_mode": "night"}})
    assert recorded
    assert "--skip-hardcodes" in recorded[0]


def test_bug047_run_ship_chain_failures_and_stop_at_shipped(tmp_path: Path, monkeypatch) -> None:
    import run_ship_chain as rsc

    (tmp_path / ".agents" / "artifacts").mkdir(parents=True)
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "pr_validator.py").write_text("# stub\n", encoding="utf-8")
    (tmp_path / "scripts" / "pipeline_state.py").write_text("# stub\n", encoding="utf-8")
    (tmp_path / "scripts" / "product_smoke.py").write_text("# stub\n", encoding="utf-8")
    (tmp_path / "scripts" / "finish_ship.py").write_text("# stub\n", encoding="utf-8")

    monkeypatch.setattr(rsc, "SCRIPTS", tmp_path / "scripts")
    (tmp_path / "scripts" / "check_harness_manifest.py").write_text("# stub\n", encoding="utf-8")

    # 1) self gate failure must return 1
    monkeypatch.setattr(rsc, "_is_harness_root", lambda _r: True)
    monkeypatch.setattr(rsc, "_phase", lambda _r: "approved")
    monkeypatch.setattr(
        rsc.subprocess,
        "run",
        lambda cmd, **_kw: SimpleNamespace(
            returncode=1 if "check_harness_manifest.py" in " ".join(str(x) for x in cmd) else 0,
            stdout="",
            stderr="",
        ),
    )
    rc = rsc.run_chain(tmp_path, base="HEAD~1", head="HEAD", push=False, stop_at=None, ship_self=True, portfolio=False)
    assert rc == 1

    # 2) --stop-at shipped must stop without calling set init / finish_ship
    calls: list[str] = []

    def fake_ok(cmd, **_kw):
        calls.append(" ".join(str(x) for x in cmd))
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(rsc.subprocess, "run", fake_ok)
    rc = rsc.run_chain(tmp_path, base="HEAD~1", head="HEAD", push=False, stop_at="shipped", portfolio=False)
    assert rc == 0
    assert any("set-phase shipped" in c for c in calls)
    assert not any("set-phase init" in c for c in calls)
    assert not any("finish_ship.py" in c for c in calls)

    # 3) git push failure must return 1
    monkeypatch.setattr(
        rsc.subprocess,
        "run",
        lambda cmd, **_kw: SimpleNamespace(
            returncode=1 if cmd[:2] == ["git", "push"] else 0, stdout="", stderr=""
        ),
    )
    assert rsc.run_chain(tmp_path, base="HEAD~1", head="HEAD", push=True, stop_at=None, portfolio=False) == 1

    # 4) finish_ship failure must return 1
    monkeypatch.setattr(
        rsc.subprocess,
        "run",
        lambda cmd, **_kw: SimpleNamespace(
            returncode=1 if "finish_ship.py" in " ".join(str(x) for x in cmd) else 0,
            stdout="",
            stderr="",
        ),
    )
    assert rsc.run_chain(tmp_path, base="HEAD~1", head="HEAD", push=False, stop_at=None, portfolio=False) == 1


def test_bug048_comment_audit_ignores_non_source_diff_files() -> None:
    import check_comment_audit as cca

    diff = (
        "diff --git a/README.md b/README.md\n"
        "+++ b/README.md\n"
        "+# TODO: markdown heading\n"
        "+* TODO list item\n"
        "diff --git a/app.py b/app.py\n"
        "+++ b/app.py\n"
        "+# TODO fix me later\n"
    )
    findings = cca._findings_from_diff(diff)
    assert len(findings) == 1
    assert findings[0].startswith("app.py: todo:")


def test_bug049_ops_dashboard_detects_root_ioc_payload(tmp_path: Path, monkeypatch) -> None:
    import ops_dashboard as od

    prod = tmp_path / "catalyxt-website"
    prod.mkdir()
    (prod / "Math_Symbol.js").write_text("bad", encoding="utf-8")
    monkeypatch.setattr(od.Path, "home", staticmethod(lambda: tmp_path))

    _well, _att, fail = od.collect_security(quick=False)
    assert any("Math_Symbol.js" in item.summary for item in fail)


def test_bug050_ops_dashboard_restic_passes_utc_to_journalctl(monkeypatch) -> None:
    import ops_dashboard as od

    seen: list[list[str]] = []

    def fake_run(cmd, **_kw):
        seen.append(cmd)
        if cmd[0] == "journalctl":
            return subprocess.CompletedProcess(cmd, 0, stdout="vault-restic-night: OK\n", stderr="")
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")

    monkeypatch.setattr(od.subprocess, "run", fake_run)
    od.collect_vault_restic(None)
    jcmd = next(c for c in seen if c[0] == "journalctl")
    since_val = jcmd[jcmd.index("--since") + 1]
    assert since_val.endswith(" UTC")


def test_bug051_module_coverage_zero_fail_under_and_normalized_key() -> None:
    import check_module_coverage as cmc

    data = {
        "totals": {"percent_covered": 0.0},
        "files": {"scripts/foo.py": {"summary": {"percent_covered": 50.0}}},
    }
    cfg = {
        "default": 80,
        "fail_under": 0,
        "modules": {"./scripts/": 40},
        "exclude": [],
        "per_file": False,
    }
    ok, msgs = cmc.enforce_coverage_json(data, cfg)
    assert ok, msgs
    assert any("fail_under 0.0%" in m for m in msgs)
    assert any("module scripts/ avg 50.0% ≥ 40.0%" in m for m in msgs)


def test_bug052_hard_gates_unprefixed_failure_sets_ok_false(tmp_path: Path, monkeypatch) -> None:
    import check_repo_hygiene
    import hard_gates

    (tmp_path / ".agents" / "artifacts").mkdir(parents=True)
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")

    monkeypatch.setattr(
        check_repo_hygiene,
        "check",
        lambda *_a, **_kw: (False, ["unprefixed failure message"]),
    )
    pr_draft = tmp_path / "PR_DRAFT.md"
    pr_draft.write_text("# PR\n", encoding="utf-8")
    res = hard_gates.evaluate(tmp_path, pr_draft)
    assert res.ok is False
    assert any("unprefixed failure message" in v for v in res.violations)


def test_bug053_night_shift_all_only_skips_fleet_overwrite(tmp_path: Path, monkeypatch) -> None:
    import night_shift_all_lib as nsa

    vault = tmp_path / "vault"
    (vault / "01-Projects").mkdir(parents=True)
    (vault / "agent-tasks").mkdir(parents=True)
    prod = tmp_path / "prod1"
    prod.mkdir()

    pf = tmp_path / "products.yaml"
    pf.write_text(f"prod1: {prod}\n", encoding="utf-8")
    rf = tmp_path / "runtime.yaml"
    rf.write_text("# empty\n", encoding="utf-8")

    summary_calls: list[bool] = []
    learn_calls: list[bool] = []

    def _fake_write_summary(_v: object, _w: object, _r: object, dry_run: bool, **_kw: object) -> list[object]:
        summary_calls.append(dry_run)
        return []

    monkeypatch.setattr(nsa, "run_one", lambda name, root, **_kw: {"name": name, "root": str(root), "ok": True, "exit": 0})
    monkeypatch.setattr(nsa, "write_summary", _fake_write_summary)
    monkeypatch.setattr(
        nsa,
        "refresh_fail_learning",
        lambda *_a, **_kw: learn_calls.append(True),
    )

    nsa.run(
        [
            "--vault",
            str(vault),
            "--products-file",
            str(pf),
            "--runtime-file",
            str(rf),
            "--only",
            "prod1",
        ]
    )
    assert summary_calls == [True]
    assert learn_calls == []
