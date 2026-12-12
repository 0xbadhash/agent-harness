"""Tests for first-class git worktree support across agent-harness."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_hardcodes  # noqa: E402
import product_plugin  # noqa: E402
import run_tickets  # noqa: E402
import start_feature  # noqa: E402
import worktree  # noqa: E402


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env.update(
        GIT_AUTHOR_NAME="Test",
        GIT_AUTHOR_EMAIL="test@example.com",
        GIT_COMMITTER_NAME="Test",
        GIT_COMMITTER_EMAIL="test@example.com",
    )
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )


def _init_repo(tmp_path: Path, name: str = "app") -> Path:
    repo = tmp_path / name
    repo.mkdir(parents=True)
    subprocess.run(
        ["git", "init", "-q", "-b", "main", str(repo)],
        check=True,
        capture_output=True,
        text=True,
    )
    (repo / ".gitignore").write_text(".env\n.env.local\nnode_modules/\n.agents/\n", encoding="utf-8")
    (repo / "README.md").write_text("# app\n", encoding="utf-8")
    (repo / ".agents" / "state").mkdir(parents=True)
    (repo / ".agents" / "state" / "pipeline.json").write_text(
        json.dumps({"phase": "approved", "score": 98}), encoding="utf-8"
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    return repo


def test_create_worktree_hydrates_env_and_isolates_pipeline(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    (repo / ".env").write_text("SECRET=dev\n", encoding="utf-8")
    (repo / ".agents" / "product_plugin.yaml").write_text(
        "product_id: app\n"
        "worktree:\n"
        "  port_stride: 100\n"
        "  ports:\n"
        "    PORT: 3000\n"
        "    API_PORT: 8000\n",
        encoding="utf-8",
    )

    res1 = worktree.create_worktree(repo, "auth")
    assert res1.path == (tmp_path / "app-worktrees" / "auth").resolve()
    assert res1.branch == "feat/auth"
    assert res1.slot == 1
    assert res1.port_offset == 100
    assert res1.env["PORT"] == "3100"
    assert res1.env["API_PORT"] == "8100"
    assert (res1.path / ".env").read_text(encoding="utf-8") == "SECRET=dev\n"
    wt_pipeline = json.loads(
        (res1.path / ".agents" / "state" / "pipeline.json").read_text(encoding="utf-8")
    )
    assert wt_pipeline["phase"] == "init"

    res2 = worktree.create_worktree(repo, "ui")
    assert res2.slot == 2
    assert res2.port_offset == 200
    assert res2.env["PORT"] == "3200"


def test_one_branch_per_worktree_and_reuse(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    res1 = worktree.create_worktree(repo, "auth")
    with pytest.raises(worktree.WorktreeError, match="already checked out"):
        worktree.create_worktree(repo, "auth-dup", branch="feat/auth")

    reused = worktree.create_worktree(repo, "auth", reuse=True)
    assert reused.reused is True
    assert reused.path == res1.path


def test_nested_worktree_auto_excludes_from_main_status(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    nested = repo / ".agents" / "worktrees" / "01"
    worktree.create_worktree(repo, "01", branch="ticket/01", path=nested)
    status = _git(repo, "status", "--porcelain").stdout.strip()
    assert status == ""


def test_env_setup_cmd_and_list_stale(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    (repo / ".agents" / "product_plugin.yaml").write_text(
        "product_id: app\n"
        "worktree:\n"
        "  setup_cmd: [python3, -c, \"import os; open('.setup-port', 'w').write(os.environ['WORKTREE_PORT_OFFSET'])\"]\n",
        encoding="utf-8",
    )
    res = worktree.create_worktree(repo, "api")
    assert (res.path / ".setup-port").read_text(encoding="utf-8") == "100"
    (res.path / ".setup-port").unlink()

    env_map = worktree.read_worktree_env(repo, "api")
    assert env_map["WORKTREE_SLOT"] == "1"

    stale = worktree.inspect_worktrees(repo, stale_only=True)
    assert len(stale) == 1
    assert stale[0].path.resolve() == res.path.resolve()


def test_remove_guards_and_merge_lifecycle(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    res = worktree.create_worktree(repo, "feat-a")
    (res.path / "feature.txt").write_text("hello\n", encoding="utf-8")
    with pytest.raises(worktree.WorktreeError, match="uncommitted"):
        worktree.remove_worktree(repo, "feat-a")

    _git(res.path, "add", "feature.txt")
    _git(res.path, "commit", "-q", "-m", "add feature")
    with pytest.raises(worktree.WorktreeError, match="unmerged"):
        worktree.remove_worktree(repo, "feat-a")

    merged = worktree.merge_worktree(repo, "feat-a")
    assert merged["merged_branch"] == "feat/feat-a"
    assert merged["worktree_removed"] is True
    assert merged["branch_deleted"] is True
    assert (repo / "feature.txt").read_text(encoding="utf-8") == "hello\n"
    assert not res.path.exists()


def test_merge_conflict_aborts_cleanly(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    res = worktree.create_worktree(repo, "conflict")
    (res.path / "README.md").write_text("# branch\n", encoding="utf-8")
    _git(res.path, "add", "README.md")
    _git(res.path, "commit", "-q", "-m", "branch edit")

    (repo / "README.md").write_text("# main\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-q", "-m", "main edit")

    with pytest.raises(worktree.WorktreeError, match="aborted cleanly"):
        worktree.merge_worktree(repo, "conflict")
    assert _git(repo, "status", "--porcelain").stdout.strip() == ""


def test_prune_deleted_worktree(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    res = worktree.create_worktree(repo, "gone")
    shutil.rmtree(res.path)
    worktree.prune_worktrees(repo)
    assert all(e.path.resolve() != res.path.resolve() for e in worktree.list_worktrees(repo))


def test_unsafe_copy_path_rejected(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    with pytest.raises(worktree.WorktreeError, match="escapes root"):
        worktree.create_worktree(repo, "bad", extra_copy=["../outside.txt"])


def test_start_feature_with_worktree(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    rc = start_feature.main(
        ["--root", str(repo), "--slug", "login", "--write-spec-stub", "--worktree"]
    )
    assert rc == 0
    wt = tmp_path / "app-worktrees" / "login"
    assert (wt / "PR_DRAFT.md").is_file()
    assert list((wt / ".agents" / "specs").glob("*-login.md"))
    assert not (repo / "PR_DRAFT.md").exists()


def test_run_tickets_worktree_reuse_and_hardcodes_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _init_repo(tmp_path)
    wt1 = run_tickets._worktree(repo, "01", "HEAD")
    wt2 = run_tickets._worktree(repo, "01", "HEAD")
    assert wt1 == wt2
    assert (wt1 / ".agents" / "state" / "worktree.json").is_file()
    assert _git(repo, "status", "--porcelain").stdout.strip() == ""

    monkeypatch.chdir(wt1)
    assert check_hardcodes._default_root().resolve() == wt1.resolve()


def test_product_plugin_parses_worktree_without_pyyaml(tmp_path: Path) -> None:
    (tmp_path / ".agents").mkdir()
    (tmp_path / ".agents" / "product_plugin.yaml").write_text(
        "product_id: app\n"
        "worktree:\n"
        "  base_dir: ../wts\n"
        "  copy_files:\n"
        "    - .env\n"
        "  symlink_dirs: [node_modules]\n"
        "  port_stride: 50\n"
        "  ports: { PORT: 3000, API_PORT: 8000 }\n",
        encoding="utf-8",
    )
    parsed = product_plugin._parse_minimal_plugin(
        (tmp_path / ".agents" / "product_plugin.yaml").read_text(encoding="utf-8")
    )
    assert parsed["worktree"]["base_dir"] == "../wts"
    assert parsed["worktree"]["copy_files"] == [".env"]
    assert parsed["worktree"]["symlink_dirs"] == ["node_modules"]
    assert parsed["worktree"]["port_stride"] == 50
    assert parsed["worktree"]["ports"] == {"PORT": 3000, "API_PORT": 8000}
