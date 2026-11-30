"""Regression tests for QA Campaign Group C (BUG-018 through BUG-027)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest import mock

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import context_pack  # noqa: E402
import ops_dashboard  # noqa: E402
import session_context  # noqa: E402
import vault_fs  # noqa: E402
import vault_resolve  # noqa: E402
import vault_writer  # noqa: E402


def test_bug018_ops_dashboard_collect_security_scans_root_and_src(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    prod = tmp_path / "catalyxt-website"
    src_dir = prod / "src"
    src_dir.mkdir(parents=True)
    (src_dir / "Math_Symbol.js").write_text("console.log('ioc');", encoding="utf-8")
    # .git should still be ignored
    git_dir = prod / ".git"
    git_dir.mkdir()
    (git_dir / "setup.mjs").write_text("ignored", encoding="utf-8")

    _, _, failing = ops_dashboard.collect_security(quick=False)
    assert any("Math_Symbol.js" in it.summary for it in failing)
    assert not any("setup.mjs" in it.summary for it in failing)


def test_bug019_vault_writer_rejects_traversal_ended_at(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HERMES_VAULT_ROOT", str(tmp_path))
    with pytest.raises(SystemExit):
        vault_writer.note_path({"run_id": "RUN-123", "ended_at": "../../etc/passwd"})


def test_bug020_vault_writer_rejects_bad_json_and_non_dict(tmp_path: Path) -> None:
    processed = tmp_path / "processed"
    processed.mkdir()
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(SystemExit):
        vault_writer.process(bad_json, processed)

    non_dict = tmp_path / "list.json"
    non_dict.write_text("[1, 2, 3]", encoding="utf-8")
    with pytest.raises(SystemExit):
        vault_writer.process(non_dict, processed)


def test_bug021_vault_writer_archives_revision_separately(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HERMES_VAULT_ROOT", str(tmp_path))
    processed = tmp_path / "processed"
    processed.mkdir()
    ev1 = tmp_path / "RUN-1.json"
    ev1.write_text(
        json.dumps({"run_id": "RUN-1", "verdict": "PASS", "ended_at": "2026-11-28T00:00:00Z"}),
        encoding="utf-8",
    )
    assert vault_writer.process(ev1, processed) == "written"
    assert (processed / "RUN-1.json").is_file()

    # Revision arrives with same filename
    ev1.write_text(
        json.dumps(
            {
                "run_id": "RUN-1",
                "verdict": "FAIL",
                "ended_at": "2026-11-28T00:00:00Z",
                "revision_of": "RUN-1",
            }
        ),
        encoding="utf-8",
    )
    status = vault_writer.process(ev1, processed)
    assert status.startswith("rev")
    assert (processed / f"RUN-1--{status}.json").is_file()


def test_bug022_vault_resolve_strips_comment_before_quotes(tmp_path: Path) -> None:
    cfg_dir = tmp_path / ".agents"
    cfg_dir.mkdir()
    (cfg_dir / "product_plugin.yaml").write_text(
        'vault:\n  enabled: true\n  default_root: "~/my-vault" # inline comment\n',
        encoding="utf-8",
    )
    cfg = vault_resolve.load_vault_config(tmp_path)
    assert cfg["default_root"] == "~/my-vault"


def test_bug023_session_context_and_ops_dashboard_strip_quotes_comments(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_home = tmp_path / "home"
    proj = fake_home / "work" / "demo"
    (proj / ".agents").mkdir(parents=True)
    (proj / ".agents" / "HARNESS_VERSION").write_text("1.5.3\n", encoding="utf-8")

    harness = tmp_path / "harness"
    (harness / "config").mkdir(parents=True)
    (harness / "VERSION").write_text("1.5.3\n", encoding="utf-8")
    (harness / ".agents").mkdir(parents=True)
    (harness / ".agents" / "HARNESS_VERSION").write_text("1.5.3\n", encoding="utf-8")
    (harness / "config" / "night_shift_products.yaml").write_text(
        'demo: "~/work/demo" # local path\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(fake_home))

    with mock.patch.object(session_context, "HARNESS", harness):
        _, lagging = session_context._portfolio_lag()
    assert lagging == []

    with mock.patch.object(ops_dashboard, "HARNESS", harness):
        _, att = ops_dashboard.collect_portfolio()
    assert not any("demo:missing" in it.summary for it in att)


def test_bug024_session_context_json_and_write_creates_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / ".agents" / "artifacts").mkdir(parents=True)
    rc = session_context.main(["--root", str(tmp_path), "--json", "--write"])
    assert rc == 0
    out = capsys.readouterr().out
    data = json.loads(out)
    assert "generated_at" in data
    assert (tmp_path / ".agents" / "artifacts" / "SESSION_CONTEXT.md").is_file()
    assert (tmp_path / ".agents" / "artifacts" / "SESSION_COST.md").is_file()


def test_bug025_ops_dashboard_no_write_skips_snapshot_and_stdout_no_double_print(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dummy = ops_dashboard.Dashboard(
        when_utc="2026-11-28 00:00 UTC",
        when_hkt="2026-11-28 08:00 HKT",
        overall="GREEN",
    )
    with (
        mock.patch.object(ops_dashboard, "HARNESS", tmp_path),
        mock.patch.object(ops_dashboard, "_vault_root", return_value=None),
        mock.patch.object(ops_dashboard, "collect_night", return_value=([], [], [])),
        mock.patch.object(ops_dashboard, "collect_news", return_value=([], [], [], [])),
        mock.patch.object(ops_dashboard, "collect_vault_health", return_value=([], [], [])),
        mock.patch.object(ops_dashboard, "collect_vault_restic", return_value=([], [], [])),
        mock.patch.object(ops_dashboard, "collect_kanban", return_value=([], [])),
        mock.patch.object(ops_dashboard, "collect_security", return_value=([], [], [])),
        mock.patch.object(ops_dashboard, "collect_portfolio", return_value=([], [])),
        mock.patch.object(ops_dashboard, "collect_waivers", return_value=([], [])),
    ):
        rc = ops_dashboard.main(["--no-write"])
    assert rc == 0
    assert not (tmp_path / ".agents" / "artifacts" / "OPS_SNAPSHOTS.jsonl").exists()

    capsys.readouterr()
    with (
        mock.patch.object(ops_dashboard, "_vault_root", return_value=None),
        mock.patch.object(ops_dashboard, "build", return_value=dummy),
        mock.patch.object(ops_dashboard, "render", return_value="# DASH\n"),
    ):
        rc2 = ops_dashboard.main(["--stdout"])
    assert rc2 == 1
    stdout = capsys.readouterr().out
    assert stdout.count("# DASH") == 1


def test_bug026_context_pack_preserves_open_question_containing_none(tmp_path: Path) -> None:
    spec = tmp_path / "SPEC.md"
    spec.write_text(
        "# Spec\n\n## Open questions\n\n- Should we allow None for optional fields?\n",
        encoding="utf-8",
    )
    handoff = context_pack.build_grill_handoff(tmp_path, spec=spec)
    assert "Should we allow None for optional fields?" in handoff


def test_bug027_vault_fs_allowlists_include_schema_entries() -> None:
    assert "instruction-versions" in vault_fs.ROOT_ALLOW
    assert "rules" in vault_fs.ROOT_ALLOW
    assert "INDEX.md" in vault_fs.PROJECT_FILE_ALLOW
    assert "challenges" in vault_fs.PROJECT_DIR_ALLOW
    assert "herm-config" in vault_fs.SPECIAL_PROJECTS
