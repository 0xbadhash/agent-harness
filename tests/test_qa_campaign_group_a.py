"""Regression tests for QA Campaign Group A (BUG-001 through BUG-005)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import github_daytime_status  # noqa: E402
import night_fail_remediate  # noqa: E402
import night_shift_log  # noqa: E402
import night_shift_morning_triage  # noqa: E402
import night_shift_taxonomy  # noqa: E402
import ops_dashboard  # noqa: E402
import promote_night_fails  # noqa: E402
import rotate_night_shift_logs  # noqa: E402


def test_bug001_night_fail_remediate_reads_report_before_todo(tmp_path: Path) -> None:
    art = tmp_path / ".agents" / "artifacts"
    art.mkdir(parents=True)
    (art / "NIGHT_SHIFT_TODO.md").write_text(
        "# TODO\n\n_Auto-updated at **2026-11-28 01:00 UTC**. Overall: **FAIL**._\n"
        "- [ ] `unit` (exit 1)\n",
        encoding="utf-8",
    )
    (art / "NIGHT_SHIFT_REPORT.md").write_text(
        "**Overall:** FAIL (1/2 gates)\n\n"
        "| Gate | Result | Exit | When else |\n"
        "|------|--------|------|-----------|\n"
        "| unit | ❌ | 1 | ci |\n",
        encoding="utf-8",
    )
    overall, gates = night_fail_remediate._status(tmp_path)
    assert overall == "FAIL"
    assert gates == ["unit"]


def test_bug002_rotate_summary_parses_bold_timestamp(tmp_path: Path) -> None:
    proj = tmp_path / "01-Projects" / "demo"
    proj.mkdir(parents=True)
    (proj / "TODO.md").write_text(
        "# demo TODO\n\n_Auto-updated by harness `night_shift_readiness.py` at "
        "**2026-11-28 02:15 UTC · 2026-11-28 10:15 HKT**. Overall: **PASS**._\n",
        encoding="utf-8",
    )
    msg = rotate_night_shift_logs.rebuild_multi_summary(tmp_path, dry_run=False)
    assert "1 projects" in msg
    summary = (tmp_path / "agent-tasks" / "night-shift" / "SUMMARY.md").read_text(encoding="utf-8")
    assert "2026-11-28 02:15 UTC" in summary
    assert "| demo | ✅ PASS | 2026-11-28 02:15 UTC |" in summary


@pytest.mark.parametrize("verdict,tag", [("DEGRADED", "🟡"), ("RED_SUITE", "❌")])
def test_bug003_consumers_handle_degraded_and_red_suite(
    tmp_path: Path, verdict: str, tag: str
) -> None:
    art = tmp_path / ".agents" / "artifacts"
    art.mkdir(parents=True)
    report_text = (
        f"# Night shift readiness — demo — 2026-11-28 02:00 UTC · 2026-11-28 10:00 HKT\n\n"
        f"**Overall:** {verdict} (1/2 gates) · mode=`full` · product=`demo`\n\n"
        "| Gate | Result | Exit | When else |\n"
        "|------|--------|------|-----------|\n"
        f"| product_smoke ({verdict}) | {tag} | 2 | ci |\n"
    )
    report_path = art / "NIGHT_SHIFT_REPORT.md"
    report_path.write_text(report_text, encoding="utf-8")

    # 1. night_fail_remediate
    ov, gates = night_fail_remediate._status(tmp_path)
    assert ov == verdict
    assert gates == ["product_smoke"]

    # 2. night_shift_morning_triage
    ov2, gates2 = night_shift_morning_triage._read_overall(tmp_path)
    assert ov2 == verdict
    assert gates2 == ["product_smoke"]

    # 3. night_shift_taxonomy
    assert night_shift_taxonomy.scan_report(report_path) == ["product_smoke"]

    # 4. night_shift_log
    reps = night_shift_log.parse_reports(report_text)
    assert reps and reps[0]["overall"] == verdict
    tl = night_shift_log.parse_timeline_rows(
        f"## Timeline\n\n| When | Result |\n|---|---|\n| 2026-11-28 02:00 UTC | {verdict} |\n\n---\n"
    )
    assert tl == [("2026-11-28 02:00 UTC", verdict)]

    # 5. promote_night_fails
    assert promote_night_fails._scan_root("demo", tmp_path) == ["product_smoke"]

    # 6. rotate_night_shift_logs
    proj = tmp_path / "01-Projects" / "demo"
    proj.mkdir(parents=True)
    (proj / "TODO.md").write_text(
        f"_Auto-updated at **2026-11-28 02:00 UTC**. Overall: **{verdict}**._\n",
        encoding="utf-8",
    )
    rotate_night_shift_logs.rebuild_multi_summary(tmp_path, dry_run=False)
    summary = (tmp_path / "agent-tasks" / "night-shift" / "SUMMARY.md").read_text(encoding="utf-8")
    assert f"{tag} {verdict}" in summary

    # 7. ops_dashboard.parse_night_all_report
    all_rep = (
        f"**Overall:** {verdict} (1/2 products)\n\n"
        "| Product | Result | Exit |\n|---|---|---|\n"
        f"| `demo` | {tag} {verdict} | 2 |\n"
    )
    p_ov, _, _, rows = ops_dashboard.parse_night_all_report(all_rep)
    assert p_ov == verdict
    assert rows == [("demo", 2, True)]


def test_bug004_github_daytime_status_handles_timeout_and_oserror() -> None:
    with mock.patch("shutil.which", return_value="/usr/bin/gh"):
        with mock.patch(
            "subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd=["gh"], timeout=45),
        ):
            res = github_daytime_status._gh_latest_workflow("owner/repo")
            assert res["status"] == "error"
            assert "timed out" in res["detail"].lower()

        with mock.patch("subprocess.run", side_effect=OSError("exec failed")):
            res2 = github_daytime_status._gh_latest_workflow("owner/repo")
            assert res2["status"] == "error"
            assert "exec failed" in res2["detail"]


def test_bug005_morning_triage_reads_report_before_todo(tmp_path: Path) -> None:
    art = tmp_path / ".agents" / "artifacts"
    art.mkdir(parents=True)
    (art / "NIGHT_SHIFT_TODO.md").write_text(
        "# TODO\n\nOverall: **PASS**\n\n## Human backlog\n\n- [ ] `unrelated_backlog`\n",
        encoding="utf-8",
    )
    (art / "NIGHT_SHIFT_REPORT.md").write_text(
        "**Overall:** PASS (1/2 gates)\n\n"
        "| Gate | Result | Exit |\n|---|---|---|\n"
        "| hardcodes | ❌ | 1 |\n",
        encoding="utf-8",
    )
    overall, gates = night_shift_morning_triage._read_overall(tmp_path)
    assert overall == "FAIL"
    assert gates == ["hardcodes"]
