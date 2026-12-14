#!/usr/bin/env python3
"""Pre-flight second-brain vault lookup for agent-harness (warn-and-continue)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


def resolve_wiki_query_cli() -> Path:
    """Resolve second-brain wiki_query_cli.py without hardcoding host user paths."""
    explicit = os.environ.get("SECOND_BRAIN_WIKI_QUERY_CLI", "").strip()
    if explicit:
        return Path(explicit).expanduser()
    sb_root = os.environ.get("SECOND_BRAIN_ROOT", "").strip()
    if sb_root:
        return Path(sb_root).expanduser() / "scripts" / "wiki_query_cli.py"
    return Path.home() / "second-brain" / "scripts" / "wiki_query_cli.py"


WIKI_QUERY_CLI = resolve_wiki_query_cli()


def fetch_vault_context(
    query: str,
    *,
    product: str = "",
    caller: str = "agent-harness",
    cli_path: Path | None = None,
) -> dict[str, Any]:
    """Query second-brain wiki_query_cli; warn and continue on miss or error."""
    cli = cli_path if cli_path is not None else resolve_wiki_query_cli()
    if not cli.is_file():
        print(f"WARN: second-brain wiki_query_cli.py not found at {cli}", file=sys.stderr)
        return {"hit": False, "pages_read": [], "snippets": []}
    cmd = [sys.executable, str(cli), "--caller", caller, "--query", query, "--json"]
    if product:
        cmd.extend(["--product", product])
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=15, check=False)
        if res.returncode != 0:
            print(f"WARN: wiki_query_cli exited {res.returncode}: {res.stderr.strip()}", file=sys.stderr)
            return {"hit": False, "pages_read": [], "snippets": []}
        data = json.loads(res.stdout)
        if not isinstance(data, dict):
            print("WARN: second-brain vault returned non-object JSON", file=sys.stderr)
            return {"hit": False, "pages_read": [], "snippets": []}
        if not data.get("hit"):
            print(f"WARN: second-brain vault returned 0 hits for query={query!r}", file=sys.stderr)
        return data
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        print(f"WARN: second-brain vault preflight failed ({exc})", file=sys.stderr)
        return {"hit": False, "pages_read": [], "snippets": []}


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]).strip() or "agent-harness"
    print(json.dumps(fetch_vault_context(q), indent=2))
