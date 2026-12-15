"""Unit tests for scripts/vault_preflight.py."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import vault_preflight as vp  # noqa: E402


def test_resolve_wiki_query_cli_env_precedence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SECOND_BRAIN_WIKI_QUERY_CLI", raising=False)
    monkeypatch.delenv("SECOND_BRAIN_ROOT", raising=False)
    assert vp.resolve_wiki_query_cli() == Path.home() / "second-brain" / "scripts" / "wiki_query_cli.py"

    sb_root = tmp_path / "sb"
    monkeypatch.setenv("SECOND_BRAIN_ROOT", str(sb_root))
    assert vp.resolve_wiki_query_cli() == sb_root / "scripts" / "wiki_query_cli.py"

    explicit = tmp_path / "custom" / "wiki_query_cli.py"
    monkeypatch.setenv("SECOND_BRAIN_WIKI_QUERY_CLI", str(explicit))
    assert vp.resolve_wiki_query_cli() == explicit


def test_fetch_vault_context_missing_cli_warns_and_continues(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    missing = tmp_path / "missing_cli.py"
    monkeypatch.setenv("SECOND_BRAIN_WIKI_QUERY_CLI", str(missing))
    res = vp.fetch_vault_context("demo")
    assert res == {"hit": False, "pages_read": [], "snippets": []}
    assert "WARN:" in capsys.readouterr().err


def test_fetch_vault_context_reads_stub_cli_json(tmp_path: Path) -> None:
    stub = tmp_path / "stub_cli.py"
    payload = {"hit": True, "pages_read": ["page.md"], "snippets": ["hello"]}
    stub.write_text(
        f"print({json.dumps(json.dumps(payload))})\n",
        encoding="utf-8",
    )
    res = vp.fetch_vault_context("demo", product="agent-harness", cli_path=stub)
    assert res == payload
