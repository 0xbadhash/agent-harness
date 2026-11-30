"""Regression tests for QA Campaign Group B (BUG-006 through BUG-017)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import cross_review_gate  # noqa: E402
import finish_ship  # noqa: E402
import fork_sync_bot  # noqa: E402
import merge_stack  # noqa: E402
import next_skill  # noqa: E402
import openweb_chromium_launch  # noqa: E402
import run_ship_chain  # noqa: E402
import run_tickets  # noqa: E402
import spec_gate  # noqa: E402


def test_bug006_007_008_run_ship_chain_checks_rc_passes_root_and_respects_portfolio(
    tmp_path: Path,
) -> None:
    # Product repo (not harness) without local pipeline_state.py
    (tmp_path / ".agents" / "artifacts").mkdir(parents=True)
    (tmp_path / "pipeline.json").write_text(json.dumps({"phase": "approved"}), encoding="utf-8")

    calls: list[list[str]] = []

    def fake_run(cmd: list[str], cwd: Path) -> tuple[int, str]:
        calls.append(cmd)
        # Fail on git push to verify BUG-006
        if cmd[:2] == ["git", "push"]:
            return 1, "push rejected"
        return 0, ""

    with (
        mock.patch.object(run_ship_chain, "_run", side_effect=fake_run),
        mock.patch.object(run_ship_chain, "_phase", return_value="approved"),
        mock.patch.object(run_ship_chain, "_ensure_pr_draft"),
        mock.patch.object(run_ship_chain, "_ensure_artifact"),
    ):
        rc = run_ship_chain.run_chain(
            tmp_path,
            base="HEAD~1",
            head="HEAD",
            push=True,
            portfolio=False,
            stop_at=None,
        )
    assert rc == 1
    # BUG-007: fallback pipeline_state.py must receive --root <tmp_path>
    ps_calls = [c for c in calls if any("pipeline_state.py" in a for a in c)]
    assert ps_calls
    for c in ps_calls:
        assert "--root" in c
        assert str(tmp_path.resolve()) in c

    # BUG-008: --no-portfolio on harness skips portfolio_install; --portfolio on non-harness runs it
    calls.clear()
    with (
        mock.patch.object(run_ship_chain, "_run", side_effect=fake_run),
        mock.patch.object(run_ship_chain, "_phase", return_value="approved"),
        mock.patch.object(run_ship_chain, "_is_harness_root", return_value=True),
        mock.patch.object(run_ship_chain, "_ensure_pr_draft"),
        mock.patch.object(run_ship_chain, "_ensure_artifact"),
    ):
        rc2 = run_ship_chain.run_chain(
            tmp_path, base="HEAD~1", head="HEAD", push=False, portfolio=False, stop_at=None
        )
    assert rc2 == 0
    assert not any("portfolio_install_report.py" in " ".join(c) for c in calls)

    calls.clear()
    with (
        mock.patch.object(run_ship_chain, "_run", side_effect=fake_run),
        mock.patch.object(run_ship_chain, "_phase", return_value="approved"),
        mock.patch.object(run_ship_chain, "_is_harness_root", return_value=False),
        mock.patch.object(run_ship_chain, "_ensure_pr_draft"),
        mock.patch.object(run_ship_chain, "_ensure_artifact"),
    ):
        rc3 = run_ship_chain.run_chain(
            tmp_path, base="HEAD~1", head="HEAD", push=False, portfolio=True, stop_at=None
        )
    assert rc3 == 0
    assert any("portfolio_install_report.py" in " ".join(c) for c in calls)


def test_bug009_stale_pipeline_waiver_does_not_bypass_pr_draft_spec(tmp_path: Path) -> None:
    (tmp_path / "pipeline.json").write_text(
        json.dumps({"waiver": "docs-only"}), encoding="utf-8"
    )
    (tmp_path / "PR_DRAFT.md").write_text(
        "**Spec:** .agents/specs/missing.md\n", encoding="utf-8"
    )
    ok, msgs = spec_gate.check(tmp_path, log_waiver=False)
    assert not ok
    assert any("not found" in m for m in msgs)


def test_bug010_spec_gate_blocks_sibling_prefix_and_outside_spec(tmp_path: Path) -> None:
    repo = tmp_path / "app"
    evil = tmp_path / "app-evil"
    repo.mkdir()
    (evil / "tickets").mkdir(parents=True)
    (evil / "plan.md").write_text("# Evil plan\n", encoding="utf-8")
    outside_spec = evil / "secret.md"
    outside_spec.write_text("# Outside\n", encoding="utf-8")

    spec = repo / "spec.md"
    spec.write_text(
        "**Tickets:** ../app-evil/tickets\n**Plan:** ../app-evil/plan.md\n",
        encoding="utf-8",
    )
    assert spec_gate._ticket_dir(repo, spec, spec.read_text()) is None
    assert spec_gate._plan_path(repo, spec.read_text()) is None

    (repo / "PR_DRAFT.md").write_text(f"**Spec:** {outside_spec}\n", encoding="utf-8")
    ok, msgs = spec_gate.check(repo, log_waiver=False)
    assert not ok
    assert any("not found" in m for m in msgs)


def test_bug011_merge_stack_allows_none_conclusion() -> None:
    ok, detail = merge_stack.check_pr_state(
        {
            "state": "OPEN",
            "mergeable": "MERGEABLE",
            "statusCheckRollup": [{"name": "ci", "conclusion": None, "state": None}],
        }
    )
    assert ok, detail


def test_bug012_run_tickets_handles_spaces_in_worktree_and_missing_dir(tmp_path: Path) -> None:
    rc = run_tickets.main(["--tickets", str(tmp_path / "missing"), "--command", "echo {ticket}"])
    assert rc == 2

    space_root = tmp_path / "my repo"
    wt = space_root / ".agents" / "worktrees" / "01"
    wt.mkdir(parents=True)
    seen_cmds: list[list[str]] = []

    def fake_sub(cmd, **kwargs):
        seen_cmds.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "session-01", "")

    runner = run_tickets.make_runner(space_root, "tool --dir {worktree} {ticket}", "HEAD")
    with (
        mock.patch.object(run_tickets, "_worktree", return_value=wt),
        mock.patch("subprocess.run", side_effect=fake_sub),
    ):
        sess = runner("01", space_root)
    assert sess == "local-01"
    assert seen_cmds[0] == ["tool", "--dir", str(wt), "01"]


def test_bug013_next_skill_infra_false_does_not_fall_through(tmp_path: Path) -> None:
    (tmp_path / ".agents").mkdir()
    (tmp_path / ".agents" / "product_plugin.yaml").write_text(
        "infra:\n  required: false\nweb_e2e:\n  required: true\n",
        encoding="utf-8",
    )
    assert next_skill._infra_required(tmp_path) is False


def test_bug014_finish_ship_branch_names_and_skip_origin_push(tmp_path: Path) -> None:
    def fake_run(cmd: list[str], cwd: Path) -> tuple[int, str]:
        if cmd[:2] == ["git", "status"] and "--porcelain" in cmd:
            return 0, ""
        if cmd[:2] == ["git", "rev-parse"]:
            return 0, "feat/origin-ahead-behind"
        if cmd[:2] == ["git", "status"] and "-sb" in cmd:
            return 0, "## feat/origin-ahead-behind"
        return 0, ""

    with (
        mock.patch.object(finish_ship, "_run", side_effect=fake_run),
        mock.patch.object(finish_ship, "_pipeline_phase", return_value="approved"),
        mock.patch("release_origin_gate.ensure_release_on_origin", return_value=(True, ["ok"])),
    ):
        proof = finish_ship.evaluate(tmp_path, require_push=True, skip_origin_push=True)
    assert proof.remote_sync == "ok"
    assert proof.ok is True


def test_bug015_cross_review_gate_respects_root(tmp_path: Path) -> None:
    (tmp_path / ".agents" / "artifacts").mkdir(parents=True)
    (tmp_path / ".agents" / "artifacts" / "CROSS_REVIEW.md").write_text(
        "## Cross-review\nReviewed.\n", encoding="utf-8"
    )
    (tmp_path / "PR_DRAFT.md").write_text("# PR\n", encoding="utf-8")
    with mock.patch.object(cross_review_gate, "is_large_diff", return_value=(True, "large")):
        res = cross_review_gate.evaluate(pr_draft=tmp_path / "PR_DRAFT.md", root=tmp_path)
    assert res["evidence"] is True
    assert res["soft_warn"] is False


def test_bug016_fork_sync_bot_left_right_counts() -> None:
    # git rev-list --left-right --count origin/main...main -> "<behind>\t<ahead>"
    div = fork_sync_bot.parse_counts("2\t5\n")
    assert div.behind == 2
    assert div.ahead == 5


def test_bug017_openweb_chromium_launch_skips_chmod_if_not_owner(tmp_path: Path) -> None:
    prof = tmp_path / "prof"
    prof.mkdir()
    fake_stat = mock.Mock(st_uid=10001, st_mode=0o40711)
    with (
        mock.patch("os.stat", return_value=fake_stat),
        mock.patch("os.getuid", return_value=1000),
        mock.patch("os.chmod", side_effect=AssertionError("chmod must not run")),
    ):
        openweb_chromium_launch._ensure_profile(str(prof), chown=lambda _p: True)
