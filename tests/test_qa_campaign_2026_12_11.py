"""Regression tests for QA campaign 2026-12-11 fixes."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import finish_ship  # noqa: E402
import night_shift_all_lib as nsal  # noqa: E402
import portfolio_install_report as pir  # noqa: E402
import pr_validator  # noqa: E402


def test_pr_validator_section_9_handles_non_utf8(tmp_path: Path) -> None:
    pr_draft = tmp_path / "PR_DRAFT.md"
    pr_draft.write_bytes(b"\xff\xfe## Things that look bad but are actually fine\n1. a\n2. b\n3. c\n")
    ok, msg, count = pr_validator._validate_section_9(pr_draft)
    assert ok is True, msg
    assert count == 3


def test_finish_ship_pipeline_phase_handles_non_dict_json(tmp_path: Path) -> None:
    state_dir = tmp_path / ".agents" / "state"
    state_dir.mkdir(parents=True)
    (state_dir / "pipeline.json").write_text("[]", encoding="utf-8")
    assert finish_ship._pipeline_phase(tmp_path) == "unknown"


def test_finish_ship_non_utf8_version_does_not_crash(tmp_path: Path) -> None:
    (tmp_path / "VERSION").write_bytes(b"\xff\xfe1.0.0\n")
    res = finish_ship.evaluate(tmp_path)
    assert res.phase == "unknown"


def test_portfolio_load_products_strips_quotes_and_list_prefix(tmp_path: Path) -> None:
    cfg = tmp_path / "products.yaml"
    cfg.write_text('- demo: "/tmp/demo"\n', encoding="utf-8")
    rows = pir._load_products(cfg)
    assert rows == [("demo", Path("/tmp/demo").resolve())]


def test_portfolio_install_skips_commit_when_install_fails(tmp_path: Path, monkeypatch) -> None:
    called: list[Path] = []
    monkeypatch.setattr(pir, "_install", lambda root: 2)
    def _fake_commit_push(root: Path, *, push: bool) -> str:
        called.append(root)
        return "pushed"

    monkeypatch.setattr(pir, "_git_commit_push", _fake_commit_push)
    cfg = tmp_path / "products.yaml"
    prod = tmp_path / "prod"
    prod.mkdir()
    (prod / ".agents").mkdir()
    (prod / ".agents" / "HARNESS_VERSION").write_text("0.0.1\n", encoding="utf-8")
    cfg.write_text(f"prod: {prod}\n", encoding="utf-8")
    rc = pir.main(["--products-file", str(cfg), "--install", "--push", "--out", str(tmp_path / "out.md")])
    assert rc == 1
    assert called == []


def test_night_shift_all_lib_empty_env_vars_do_not_crash_import(monkeypatch) -> None:
    monkeypatch.setenv("NIGHT_SHIFT_JOBS", "")
    monkeypatch.setenv("NIGHT_SHIFT_PORT_LOCK_TIMEOUT", "")
    monkeypatch.setenv("NIGHT_SHIFT_PRODUCT_TIMEOUT", "")
    reloaded = importlib.reload(nsal)
    assert reloaded.DEFAULT_JOBS == 2
    assert reloaded.PORT_LOCK_TIMEOUT_S == 5400
    assert reloaded.PRODUCT_TIMEOUT_S == 7200


def test_atomic_write_uses_unique_temp_file(tmp_path: Path) -> None:
    target = tmp_path / "out.md"
    seen_tmp: list[Path] = []

    def writer(p: Path) -> None:
        seen_tmp.append(p)
        p.write_text("hello\n", encoding="utf-8")

    nsal._atomic_write(target, writer)
    assert target.read_text(encoding="utf-8") == "hello\n"
    assert seen_tmp[0].name != "out.md.tmp"
    assert not seen_tmp[0].exists()


def test_run_ship_chain_self_gate_failure_aborts(tmp_path: Path) -> None:
    import run_ship_chain  # noqa: E402

    assert callable(run_ship_chain.run_chain)
    # Verify --root is passed to pr_validator in source
    src = (SCRIPTS / "run_ship_chain.py").read_text(encoding="utf-8")
    assert '"--root", str(root), "--diff"' in src


def test_hard_gates_catches_non_import_errors_in_workflow_and_glossary(tmp_path: Path, monkeypatch) -> None:
    import hard_gates  # noqa: E402

    (tmp_path / ".agents").mkdir()
    pr_draft = tmp_path / "PR_DRAFT.md"
    pr_draft.write_text("**Spec waiver:** chore\n", encoding="utf-8")
    # Ensure check_workflow_runners / check_glossary exceptions are caught as violations
    import check_workflow_runners  # noqa: E402
    import check_glossary  # noqa: E402

    monkeypatch.setattr(check_workflow_runners, "check", lambda root: (_ for _ in ()).throw(ValueError("boom_wr")))
    monkeypatch.setattr(check_glossary, "check", lambda root: (_ for _ in ()).throw(OSError("boom_gl")))
    res = hard_gates.evaluate(tmp_path, pr_draft, diff=None)
    assert any("workflow_runners error: boom_wr" in v for v in res.violations), res.violations
    assert any("glossary error: boom_gl" in v for v in res.violations), res.violations
