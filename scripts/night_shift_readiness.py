#!/usr/bin/env python3
"""ORCH-P3 readiness night runner (harness SoT) — per-product gates + vault TODO.

**Source of truth:** agent-harness. Products receive this via install_into_product.sh.

**Auto-fix (bounded):** after a failed gate pass, may run mechanical fixers
(deps install, ruff/black, trailing ws) once and re-run gates. See
``night_shift_autofix.py``. Never invents product features.

**Still never:** tags, force-push, or ``/release_mgmt``.

Writes (per product root):
  - .agents/artifacts/NIGHT_SHIFT_REPORT.md
  - .agents/artifacts/NIGHT_SHIFT_TODO.md
  - vault 01-Projects/<project_label>/night-shift-log.md
  - vault 01-Projects/<project_label>/TODO.md
  - optional vault ad-hoc note via sync_vault_devlog.py when present

Does **not** write vault ``agent-tasks/kanban.md`` (kanban upsert removed).

Exit 0 = all gates pass; 1 = one or more failures (still writes reports).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
from urllib.parse import urlparse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# When installed into a product, this file lives at <product>/scripts/
ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
ARTIFACTS = ROOT / ".agents" / "artifacts"
DEFAULT_VAULT = Path("/opt/second-brain/vault")

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from night_shift_log import (  # noqa: E402
    format_when_dual,
    write_night_shift_log as prepend_night_shift_log,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _run(
    name: str,
    cmd: list[str],
    *,
    cwd: Path | None = None,
    timeout: int = 3600,
    env: dict | None = None,
) -> dict[str, Any]:
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd or ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env or os.environ.copy(),
            start_new_session=True,
        )
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
            return {
                "name": name,
                "cmd": cmd,
                "exit": 124,
                "ok": False,
                "stdout_tail": "",
                "stderr_tail": f"timeout after {timeout}s",
            }
        return {
            "name": name,
            "cmd": cmd,
            "exit": proc.returncode,
            "ok": proc.returncode == 0,
            "stdout_tail": (out or "")[-1500:],
            "stderr_tail": (err or "")[-800:],
        }
    except FileNotFoundError as exc:
        return {
            "name": name,
            "cmd": cmd,
            "exit": 127,
            "ok": False,
            "stdout_tail": "",
            "stderr_tail": str(exc),
        }


_WARNED_FALLBACK: set[str] = set()


def _venv_python(root: Path | None = None) -> str:
    """Interpreter for this product's gates, resolved at *call* time.

    Order (Ops-430):
      1. ``NIGHT_SHIFT_PRODUCT_PYTHON`` — explicit per-product interpreter set by
         ``bin/night_shift_all_products.py`` (product venv, or declared fallback).
      2. Product virtualenv under the current ``ROOT`` (``.venv`` / ``venv``).
      3. Current interpreter, with a loud stderr WARNING (standalone runs only).

    The old signature ``root: Path = ROOT`` bound the default at import time, so
    ``--root <product>`` still resolved the *harness* venv (bip39lab
    ``ModuleNotFoundError: shamir_mnemonic`` since 0d79c05).
    """
    explicit = (os.environ.get("NIGHT_SHIFT_PRODUCT_PYTHON") or "").strip()
    if explicit:
        return explicit
    root = ROOT if root is None else root
    for candidate in (
        root / ".venv" / "bin" / "python",
        root / "venv" / "bin" / "python",
        root / ".venv" / "bin" / "python3",
        root / "venv" / "bin" / "python3",
    ):
        if candidate.is_file():
            return str(candidate)
    key = str(root)
    if key not in _WARNED_FALLBACK:
        _WARNED_FALLBACK.add(key)
        print(
            f"⚠️  night_shift_readiness: NO product venv under {root}; "
            f"falling back to current interpreter {sys.executable} "
            "(product deps may be missing — create <repo>/.venv)",
            file=sys.stderr,
        )
    return sys.executable


def _load_plugin(root: Path | None = None) -> dict[str, Any]:
    root = ROOT if root is None else root
    path = root / ".agents" / "product_plugin.yaml"
    if not path.is_file():
        return {}
    # minimal parse without requiring PyYAML
    data: dict[str, Any] = {}
    text = path.read_text(encoding="utf-8")
    m = re.search(r"^product_id:\s*(\S+)", text, re.M)
    if m:
        data["product_id"] = m.group(1).strip().strip("\"'")
    # vault block
    vault: dict[str, Any] = {}
    in_vault = False
    for line in text.splitlines():
        if re.match(r"^vault:\s*$", line):
            in_vault = True
            continue
        if in_vault and re.match(r"^[a-zA-Z_]", line) and not line.startswith(" "):
            break
        if not in_vault:
            continue
        km = re.match(r"^\s+([a-zA-Z0-9_]+):\s*(.*)$", line)
        if not km:
            continue
        key, val = km.group(1), km.group(2).strip()
        if key == "mirror_docs" or val == "" or val == "[]":
            continue
        if val.lower() in ("true", "false"):
            vault[key] = val.lower() == "true"
        else:
            vault[key] = val.strip("\"'")
    if vault:
        data["vault"] = vault
    # night_shift optional
    ns: dict[str, Any] = {}
    in_ns = False
    live_urls: list[str] = []
    in_urls = False
    for line in text.splitlines():
        if re.match(r"^night_shift:\s*$", line):
            in_ns = True
            in_urls = False
            continue
        if in_ns and re.match(r"^[a-zA-Z_]", line) and not line.startswith(" "):
            break
        if not in_ns:
            continue
        if re.match(r"^\s+live_urls:\s*$", line):
            in_urls = True
            continue
        if in_urls:
            um = re.match(r"^\s+-\s+(\S+)", line)
            if um:
                live_urls.append(um.group(1).strip().strip("\"'"))
            elif re.match(r"^\s+[a-zA-Z_]", line):
                in_urls = False
        km = re.match(r"^\s+([a-zA-Z0-9_]+):\s*(.*)$", line)
        if km and km.group(1) != "live_urls":
            ns[km.group(1)] = km.group(2).strip().strip("\"'")
    if live_urls:
        ns["live_urls"] = live_urls
    if ns:
        data["night_shift"] = ns
    return data


def _tool_manifest(root: Path | None = None) -> list[str]:
    """Per-product required-tools manifest (E05).

    Sources, in order: ``night_shift.required_tools`` in product_plugin.yaml
    and ``.agents/night_shift_tools.yaml`` (one tool per line, ``- name``).
    A tool is a PATH executable or an existing absolute/relative path.
    """
    root = ROOT if root is None else root
    required: list[str] = []
    plugin = _load_plugin(root)
    raw = str((plugin.get("night_shift") or {}).get("required_tools") or "").strip()
    if raw.startswith("[") and raw.endswith("]"):
        raw = raw[1:-1]
    required.extend(x.strip().strip("\"'") for x in raw.split(",") if x.strip())
    manifest = root / ".agents" / "night_shift_tools.yaml"
    if manifest.is_file():
        for line in manifest.read_text(encoding="utf-8", errors="replace").splitlines():
            row = line.split("#", 1)[0].strip().lstrip("-").strip().strip("\"'")
            if row and not row.endswith(":"):
                required.append(row)
    return sorted({t for t in required if t})


def missing_tools(root: Path | None = None) -> list[str]:
    root = ROOT if root is None else root
    missing: list[str] = []
    for tool in _tool_manifest(root):
        if "/" in tool or tool.startswith("."):
            if not (root / tool).exists():
                missing.append(tool)
        elif shutil.which(tool) is None:
            missing.append(tool)
    return missing


def required_tools_result(root: Path | None = None) -> dict[str, Any] | None:
    """DEGRADED verdict when a declared required tool is absent (never a skip)."""
    required = _tool_manifest(root)
    if not required:
        return None
    missing = missing_tools(root)
    if missing:
        return {
            "name": "required_tools",
            "cmd": [],
            "exit": 1,
            "ok": False,
            "status": "DEGRADED",
            "stdout_tail": "",
            "stderr_tail": (
                "missing required tool(s): " + ", ".join(missing)
                + " — install them or remove them from the per-product manifest"
            ),
        }
    return {
        "name": "required_tools",
        "cmd": [],
        "exit": 0,
        "ok": True,
        "status": "ok",
        "stdout_tail": f"all {len(required)} required tool(s) present",
        "stderr_tail": "",
    }


RED_SUITE = "RED_SUITE"


def red_suite_result(name: str, reason: str) -> dict[str, Any]:
    """A suite that did not run is RED_SUITE, never an invisible skip."""
    return {
        "name": name,
        "cmd": [],
        "exit": 1,
        "ok": False,
        "status": RED_SUITE,
        "stdout_tail": "",
        "stderr_tail": reason,
    }


def overall_verdict(results: list[dict[str, Any]]) -> str:
    """PASS / FAIL plus the two distinct non-skip verdicts (E05, E06)."""
    if any(str(r.get("status")) == "DEGRADED" for r in results):
        return "DEGRADED"
    if any(str(r.get("status")) == RED_SUITE for r in results):
        return RED_SUITE
    return "PASS" if all(r.get("ok") for r in results) else "FAIL"


def _safe_label(raw: str) -> str:
    """Single path segment. Reject absolute paths and '..' (AH-1)."""
    label = str(raw).strip()
    if (
        not label
        or label in {".", ".."}
        or "/" in label
        or "\\" in label
        or label.startswith(".")
    ):
        return "product"
    return label


def _vault_project_rel(plugin: dict[str, Any]) -> Path:
    vault = plugin.get("vault") or {}
    label = _safe_label(
        str(
            vault.get("project_label")
            or plugin.get("product_id")
            or ROOT.name
        )
    )
    return Path("01-Projects") / label


def _vault_root(plugin: dict[str, Any], cli_vault: Path | None) -> Path:
    """Prefer vault_resolve single SoT; fall back to plugin defaults."""
    if cli_vault is not None:
        return cli_vault
    try:
        from vault_resolve import resolve_vault_root

        r = resolve_vault_root(cli_vault=None, product_root=ROOT, require_enabled=False)
        if r is not None:
            return Path(r)
    except Exception as exc:
        print(type(exc).__name__, file=sys.stderr)
    vault = plugin.get("vault") or {}
    # Canonical first, then plugin root_env, then legacy aliases
    for key in (
        "PRODUCT_VAULT_ROOT",
        vault.get("root_env") or "",
    ):
        if key and os.environ.get(key):
            return Path(os.environ[key])
    default = vault.get("default_root") or str(DEFAULT_VAULT)
    return Path(default) if default else DEFAULT_VAULT


def run_gates(
    *,
    quick: bool = False,
    skip_live: bool = False,
    plugin: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Run readiness gates. Skips missing tools (portable across products)."""
    plugin = plugin or {}
    py = _venv_python()
    results: list[dict[str, Any]] = []

    # E05: a declared-but-missing tool degrades the verdict; it never reads green.
    tools_result = required_tools_result(ROOT)
    if tools_result is not None:
        results.append(tools_result)

    def add_if(script: str, name: str, args: list[str] | None = None, **kw: Any) -> None:
        path = SCRIPTS / script
        if not path.is_file():
            return
        results.append(
            _run(name, [py, str(path), *(args or [])], timeout=kw.get("timeout", 600))
        )

    matrix = ROOT / ".agents" / "policy" / "TEST_MATRIX.md"
    if matrix.is_file() and (SCRIPTS / "check_test_matrix.py").is_file():
        results.append(
            _run(
                "test_matrix",
                [py, str(SCRIPTS / "check_test_matrix.py")],
                timeout=60,
            )
        )
    elif matrix.is_file():
        # E06: the suite exists but could not run. That is RED_SUITE, not a skip.
        results.append(
            red_suite_result(
                "test_matrix",
                "matrix present but check_test_matrix.py missing — suite did not run",
            )
        )

    add_if("check_repo_hygiene.py", "repo_hygiene", timeout=120)
    add_if("check_hardcodes.py", "hardcodes", timeout=120)
    add_if("verify_skills.py", "verify_skills", timeout=60)

    if quick:
        if not results:
            results.append(
                {
                    "name": "no_gates",
                    "cmd": [],
                    "exit": 0,
                    "ok": True,
                    "stdout_tail": "no harness gate scripts found",
                    "stderr_tail": "",
                }
            )
        return results

    if (SCRIPTS / "validate.py").is_file():
        ns = plugin.get("night_shift") or {}
        vmode = str(ns.get("validate_mode") or "full").strip().lower()
        if vmode not in {"full", "night", "hygiene"}:
            vmode = "full"
        # When night_shift_all sets NIGHT_SHIFT_SOT_LINT, skip product-local
        # vault_schema_lint (often stale) and run harness SoT lint instead.
        sot_lint = (os.environ.get("NIGHT_SHIFT_SOT_LINT") or "").strip()
        sot_lint_path = Path(sot_lint) if sot_lint else None
        use_sot_lint = bool(sot_lint_path and sot_lint_path.is_file())
        vcmd = [py, str(SCRIPTS / "validate.py"), vmode]
        if use_sot_lint:
            vcmd.append("--skip-vault-schema")
        # readiness runs check_hardcodes as its own gate (line ~304)
        vcmd.append("--skip-hardcodes")
        try:
            v_timeout = int(ns.get("validate_timeout") or (1800 if vmode == "full" else 300))
        except (TypeError, ValueError):
            v_timeout = 1800 if vmode == "full" else 300
        v_result = _run(
            "validate_full",
            vcmd,
            # Large products (e.g. ocr-ledger full mypy+pytest cov) need >10m
            timeout=v_timeout,
        )
        if use_sot_lint:
            vault = None
            try:
                from vault_resolve import resolve_vault_root

                vault = resolve_vault_root(
                    cli_vault=None, product_root=ROOT, require_enabled=False
                )
            except Exception:
                vault = None
            if vault is None:
                raw = (os.environ.get("PRODUCT_VAULT_ROOT") or "").strip()
                if raw:
                    vault = Path(raw)
            if vault is not None and Path(vault).is_dir():
                lint_r = _run(
                    "vault_schema_lint_sot",
                    [py, str(sot_lint_path), "--vault", str(vault), "--no-strict-warn"],
                    timeout=120,
                )
                # Reported as its own fleet gate: one vault-wide error must not
                # red a product that passes its own checks.
                lint_r["name"] = "vault_schema_lint_sot"
                results.append(lint_r)
        results.append(v_result)
    if (SCRIPTS / "product_smoke.py").is_file():
        ns = plugin.get("night_shift") or {}
        # Full smoke can exceed 15m on zk (playwright + circuits). Override via
        # night_shift.smoke_timeout; use smoke_ci=true to run CI-light bar overnight.
        use_ci = str(ns.get("smoke_ci", "0")).lower() in ("1", "true", "yes")
        try:
            smoke_timeout = int(ns.get("smoke_timeout") or (1800 if use_ci else 900))
        except (TypeError, ValueError):
            smoke_timeout = 1800 if use_ci else 900
        smoke_cmd = [py, str(SCRIPTS / "product_smoke.py"), "--root", str(ROOT)]
        if use_ci:
            smoke_cmd.append("--ci")
        results.append(
            _run(
                "product_smoke",
                smoke_cmd,
                timeout=smoke_timeout,
            )
        )

    # ORCH-P3b: real coverage thresholds (soft skip if pytest-cov not installed)
    if (SCRIPTS / "check_module_coverage.py").is_file():
        ns = plugin.get("night_shift") or {}
        soft = str(ns.get("coverage_soft", "1")).lower() not in ("0", "false", "no")
        do_run = str(ns.get("coverage_run", "1")).lower() not in ("0", "false", "no")
        cov_args: list[str] = []
        if do_run:
            cov_args.append("--run")
        if soft:
            cov_args.append("--soft-if-missing")
        # Prefer existing coverage.json when not forcing a long pytest run
        if not do_run and (ROOT / "coverage.json").is_file():
            # Enforce thresholds from existing file (--json-out is write path for --run only)
            cov_args.extend(["--from-json", str(ROOT / "coverage.json")])
        results.append(
            _run(
                "coverage",
                [py, str(SCRIPTS / "check_module_coverage.py"), *cov_args],
                timeout=900,
            )
        )

    # Optional security pytest files if present
    sec_py = [
        p
        for p in (
            ROOT / "tests" / "test_security_auditing_for_api_key_leak_prevention.py",
            ROOT / "tests" / "test_obfuscate_api_key_leakages.py",
        )
        if p.is_file()
    ]
    if sec_py:
        results.append(
            _run(
                "security_pytest",
                [py, "-m", "pytest", "-q", *[str(p.relative_to(ROOT)) for p in sec_py]],
                env={**os.environ, "PYTHONPATH": str(ROOT)},
                timeout=300,
            )
        )

    # Optional PHPUnit security if migration layout
    sec_php = ROOT / "migration" / "tests" / "SecurityExposureTest.php"
    phpunit = ROOT / "migration" / "vendor" / "bin" / "phpunit"
    if sec_php.is_file() and phpunit.is_file():
        results.append(
            _run(
                "security_phpunit",
                [str(phpunit), "tests/SecurityExposureTest.php"],
                cwd=ROOT / "migration",
                timeout=300,
            )
        )

    if not skip_live:
        # Product-declared live URLs (plugin) or env BASE_URL + watchlist-style deny script
        ns = plugin.get("night_shift") or {}
        live_urls: list[str] = list(ns.get("live_urls") or [])
        base = (os.environ.get("PRODUCT_BASE_URL") or os.environ.get("WATCHLIST_BASE_URL") or "").strip()
        deny_sh = ROOT / "migration" / "deploy" / "verify-static-denies.sh"
        if deny_sh.is_file():
            if not base:
                # product may set PRODUCT_BASE_URL; split avoids hardcode scanners when set in unit
                host = (ns.get("default_host") or "").strip()
                if host:
                    base = "https://" + host if not host.startswith("http") else host
            if base:
                results.append(
                    _run(
                        "static_denies_live",
                        ["bash", str(deny_sh)],
                        env={**os.environ, "BASE_URL": base},
                        timeout=120,
                    )
                )
        allowed_hosts = set()
        host = (ns.get("default_host") or "").strip()
        if host:
            allowed_hosts.add(urlparse(host if "://" in host else "https://" + host).hostname or "")
        allowed_hosts.discard("")

        def _curl_https(name: str, url: str) -> None:
            parsed = urlparse(url)
            if parsed.scheme != "https" or (parsed.hostname or "") not in allowed_hosts:
                results.append(
                    {
                        "name": name,
                        "cmd": ["curl", url],
                        "exit": 1,
                        "ok": False,
                        "stdout_tail": "",
                        "stderr_tail": "live URL refused (https + default_host only)",
                    }
                )
                return
            results.append(
                _run(
                    name,
                    [
                        "curl",
                        "-sS",
                        "-o",
                        "/dev/null",
                        "-w",
                        "%{http_code}",
                        "--proto",
                        "=https",
                        "--max-redirs",
                        "0",
                        "--max-time",
                        "20",
                        url,
                    ],
                    timeout=30,
                )
            )

        for i, url in enumerate(live_urls):
            _curl_https(f"live_http_{i}", url)
            last = results[-1]
            if last["ok"]:
                code = (last.get("stdout_tail") or "").strip()
                # Comma-separated allowlist, e.g. "200,301,302" (redirects OK)
                expect_raw = str(ns.get("live_expect_code") or "200")
                expect_set = {c.strip() for c in expect_raw.split(",") if c.strip()}
                if code not in expect_set:
                    last["ok"] = False
                    last["exit"] = 1
                    last["stderr_tail"] = f"HTTP {code} expected one of {sorted(expect_set)}"

        # Single path under base when no live_urls but base set (generic smoke URL)
        path = (ns.get("live_path") or "").strip()
        if base and path and not live_urls:
            url = base.rstrip("/") + "/" + path.lstrip("/")
            _curl_https("live_http", url)
            last = results[-1]
            if last["ok"]:
                code = (last.get("stdout_tail") or "").strip()
                expect_raw = str(ns.get("live_expect_code") or "200")
                expect_set = {c.strip() for c in expect_raw.split(",") if c.strip()}
                if code not in expect_set:
                    last["ok"] = False
                    last["exit"] = 1
                    last["stderr_tail"] = f"HTTP {code} expected one of {sorted(expect_set)}"

    if not results:
        results.append(
            {
                "name": "no_gates",
                "cmd": [],
                "exit": 1,
                "ok": False,
                "stdout_tail": "",
                "stderr_tail": "no gates available — install harness scripts + smoke",
            }
        )
    return results


def recommendations_from(
    results: list[dict[str, Any]],
    matrix_missing: list[str],
    product_id: str,
    *,
    root: Path | None = None,
    autofix_attempts: list[dict[str, Any]] | None = None,
) -> list[str]:
    recs: list[str] = []
    failed = [r for r in results if not r["ok"]]
    if autofix_attempts:
        for a in autofix_attempts:
            tag = "ok" if a.get("ok") else "fail"
            detail = a.get("detail") or a.get("name") or "autofix"
            recs.append(
                f"[{product_id}] Auto-fix `{a.get('name')}` → {tag}: {detail}"
            )

    if not failed and not matrix_missing:
        recs.append(
            f"[{product_id}] All readiness gates green — safe to start next product "
            f"`/execute_dev` (set AC in product roadmap Shaping)."
        )
        recs.append(
            f"[{product_id}] Optional: refresh golden fixtures after large refactors."
        )
        return recs

    for r in failed:
        name = r["name"]
        if name == "test_matrix":
            recs.append(
                f"[{product_id}] Restore missing tests in `.agents/policy/TEST_MATRIX.md` "
                "or update the matrix if surface was removed."
            )
        elif name == "product_smoke":
            recs.append(
                f"[{product_id}] Fix failing smoke steps in product_plugin.yaml before product work."
            )
        elif name == "validate_full":
            recs.append(
                f"[{product_id}] Run `python3 scripts/validate.py full`; fix type/lint/test/hardcode."
            )
        elif name.startswith("security"):
            recs.append(
                f"[{product_id}] Security gate `{name}` failed — treat as P0; see report tails."
            )
        elif name == "static_denies_live":
            recs.append(
                f"[{product_id}] Live nginx denies failed — fix include + reload nginx."
            )
        elif name.startswith("live_http"):
            recs.append(
                f"[{product_id}] Live HTTP probe `{name}` failed — check app / fpm / DNS."
            )
        elif name == "required_tools":
            recs.append(
                f"[{product_id}] Required tool missing — install it on this host or "
                "drop it from night_shift.required_tools / .agents/night_shift_tools.yaml."
            )
        elif name == "hardcodes":
            recs.append(f"[{product_id}] Hardcode scan failed — remove secrets/absolute paths.")
        elif name == "repo_hygiene":
            recs.append(f"[{product_id}] Repo hygiene failed — MagicMock/TODO policy.")
        elif name == "coverage":
            recs.append(
                f"[{product_id}] Coverage thresholds failed — "
                f"`python3 scripts/check_module_coverage.py --run` "
                f"or `tools/bin/lint_and_test.sh --coverage`; adjust "
                f"config/coverage_config.json fail_under/modules."
            )
        else:
            recs.append(
                f"[{product_id}] Investigate failed gate `{name}` (exit {r.get('exit')})."
            )

    # Evidence-based roadmap proposals (never invent greenfield features)
    try:
        from night_shift_autofix import propose_roadmap_items

        proposals = propose_roadmap_items(
            root or ROOT, results, matrix_missing, product_id
        )
        recs.extend(proposals)
    except Exception as exc:  # noqa: BLE001
        recs.append(
            f"[{product_id}] Roadmap propose skipped ({exc}); gate recs above still apply."
        )

    for m in matrix_missing:
        recs.append(f"[{product_id}] Add or restore test path: `{m}`")

    recs.append(
        "**Human hard-stop:** do not `/release_mgmt` or push unreviewed fixes from night_shift."
    )
    return recs


# Phrases that recommendations_from already emits. Used only to find that
# sentence; the Fix: line copies it and does not invent a second hint.
_FIX_MARKERS = {
    "hardcodes": "Hardcode scan failed",
    "validate_full": "scripts/validate.py full",
    "product_smoke": "failing smoke steps",
    "test_matrix": "TEST_MATRIX.md",
    "repo_hygiene": "Repo hygiene failed",
    "coverage": "Coverage thresholds failed",
    "static_denies_live": "nginx denies",
}


def fix_sentence_for_gate(gate: str, recs: list[str]) -> str:
    """Return the existing recommendation sentence for one failed gate."""
    needle = f"`{gate}`"
    for rec in recs:
        if needle in rec and "Investigate failed gate" in rec or (
            needle in rec and ("Security gate" in rec or "Live HTTP probe" in rec)
        ):
            return rec
    marker = _FIX_MARKERS.get(gate)
    if marker:
        for rec in recs:
            if marker in rec:
                return rec
    for rec in recs:
        if needle in rec:
            return rec
    return f"Investigate failed gate `{gate}`."


def build_report_md(
    *,
    when: datetime,
    results: list[dict[str, Any]],
    recs: list[str],
    mode: str,
    product_id: str,
) -> str:
    passed = sum(1 for r in results if r["ok"])
    total = len(results)
    overall = overall_verdict(results)
    when_s = format_when_dual(when)
    lines = [
        f"# Night shift readiness — {product_id} — {when_s}",
        "",
        f"**When:** {when_s}",
        f"**Overall:** {overall} ({passed}/{total} gates) · mode=`{mode}` · product=`{product_id}`",
        f"**Repo:** `{ROOT}`",
        f"**Interpreter:** `{_venv_python()}`",
        "**Hard-stops:** no release/tag/force-push; autofix is mechanical only (deps/format)",
        "**SoT:** agent-harness `scripts/night_shift_readiness.py`",
        "",
        "**This report is the NIGHT bar only** (~19:15 UTC). "
        "Ship-time gates (`/pr_review --validate`) and GitHub `daytime-gates` run at other times — see schedule below.",
        "",
    ]
    # One schedule SoT — do not embed full "When tests run" table (transportation waste)
    lines.append(
        "_Schedule SoT (do not duplicate here): "
        "`docs/test-trigger-schedule.md` · `scripts/test_trigger_schedule.py`_"
    )
    lines.append("")
    lines.extend(
        [
            "## Gates (this night run)",
            "",
            "| Gate | Result | Exit | When else |",
            "|------|--------|------|-----------|",
        ]
    )
    # Map readiness gate names → when they also run
    when_else = {
        "repo_hygiene": "Ship validate / CI optional",
        "hardcodes": "Every GitHub daytime + ship",
        "verify_skills": "Harness skill CI path filter",
        "validate_full": "Ship score path; not full GH smoke_ci",
        "validate_hygiene": "Ship/hygiene mode",
        "product_smoke": "GitHub uses smoke_ci; night uses full smoke",
        "coverage": "Ship/module coverage config",
        "web_e2e": "Ship hard_gates if website",
    }
    for r in results:
        status = str(r.get("status") or "")
        tag = "✅" if r["ok"] else ("🟡" if status == "DEGRADED" else "❌")
        name = f"{r['name']} ({status})" if status and status != "ok" else str(r["name"])
        extra = when_else.get(str(r["name"]), "See act map")
        lines.append(f"| {name} | {tag} | {r.get('exit')} | {extra} |")
    lines.extend(["", "## Failures (tails)", ""])
    fails = [r for r in results if not r["ok"]]
    if not fails:
        lines.append("_None._")
    else:
        for r in fails:
            gate = str(r["name"])
            raw_tail = r.get("stderr_tail") or r.get("stdout_tail") or ""
            lines.append(f"### {gate}")
            lines.append(f"Fix: {fix_sentence_for_gate(gate, recs)}")
            lines.append("```")
            lines.append(raw_tail[:1200])
            lines.append("```")
            lines.append("")
    lines.extend(["", "## Recommendations", ""])
    for i, rec in enumerate(recs, 1):
        lines.append(f"{i}. {rec}")
    lines.append("")
    return "\n".join(lines)


def build_todo_md(
    *,
    when: datetime,
    overall: str,
    recs: list[str],
    results: list[dict[str, Any]],
    product_id: str,
) -> str:
    when_s = format_when_dual(when)
    lines = [
        f"# {product_id} TODO (night_shift readiness)",
        "",
        f"_Auto-updated by harness `night_shift_readiness.py` at "
        f"**{when_s}**. Overall: **{overall}**._",
        "",
        "Do **not** hand-edit the auto section; add notes under **Human backlog**.",
        "",
        "## Auto recommendations (from last night shift)",
        "",
    ]
    for rec in recs:
        lines.append(f"- [ ] {rec}")
    lines.extend(["", "## Last gate snapshot", ""])
    for r in results:
        box = "[x]" if r["ok"] else "[ ]"
        lines.append(f"- {box} `{r['name']}` (exit {r.get('exit')})")
    lines.extend(
        [
            "",
            "## Human backlog",
            "",
            "- [ ] ",
            "",
        ]
    )
    return "\n".join(lines)


def upsert_kanban_readiness_done(
    text: str,
    *,
    product_id: str,
    overall: str,
    when_iso: str,
    gate_summary: str,
) -> tuple[str, str]:
    """No-op: night shift must not upsert agent-tasks/kanban.md.

    Kept as a stable import surface for older callers; never mutates ``text``.
    """
    del product_id, overall, when_iso, gate_summary  # unused — API stable
    return text, "kanban: no-op (night shift does not write agent-tasks/kanban.md)"


def sync_kanban_readiness_file(
    vault: Path,
    *,
    product_id: str,
    overall: str,
    when: datetime,
    results: list[dict[str, Any]],
    dry_run: bool,
) -> str:
    """No-op: never reads or writes vault agent-tasks/kanban.md."""
    del vault, product_id, overall, when, results, dry_run  # unused — API stable
    return "kanban: no-op (night shift does not write agent-tasks/kanban.md)"


def merge_human_backlog(path: Path, generated: str) -> str:
    """Keep the operator's Human backlog; only the auto section is regenerated.

    The nightly writer used to replace the whole file, so anything typed under
    "## Human backlog" was destroyed every run.
    """
    header = "## Human backlog"
    try:
        old = path.read_text(encoding="utf-8") if path.is_file() else ""
    except OSError:
        old = ""
    idx = old.find(header)
    if idx < 0:
        return generated
    human = old[idx:].rstrip() + "\n"
    if header in generated:
        return generated[: generated.find(header)].rstrip() + "\n\n" + human
    return generated.rstrip() + "\n\n" + human


def write_vault(
    vault: Path,
    project_rel: Path,
    *,
    report_md: str,
    todo_md: str,
    when: datetime,
    overall: str,
    product_id: str,
    dry_run: bool,
    results: list[dict[str, Any]] | None = None,
) -> list[str]:
    notes: list[str] = []
    if dry_run:
        return ["vault: dry-run skip"]
    if not vault.is_dir():
        return [f"⚠️ VAULT SKIP: {vault} not found"]

    # results retained for call-site compatibility; kanban sync removed
    del results

    proj = vault / project_rel
    try:
        proj.mkdir(parents=True, exist_ok=True)
        log_path = proj / "night-shift-log.md"
        prepend_night_shift_log(log_path, product_id=product_id, report_md=report_md, overall=overall)
        notes.append(f"vault log: {log_path}")

        todo_path = proj / "TODO.md"
        merged_todo = merge_human_backlog(todo_path, todo_md)
        try:
            from vault_fs import write_text as _vw
            _vw(todo_path, merged_todo)
        except ImportError:
            todo_path.write_text(merged_todo, encoding="utf-8")
        notes.append(f"vault TODO: {todo_path}")

        # Intentionally does NOT call sync_kanban_readiness_file / write kanban.md

        devlog = SCRIPTS / "sync_vault_devlog.py"
        if devlog.is_file():
            cmd = [
                sys.executable,
                str(devlog),
                "--vault",
                str(vault),
                "--note",
                f"Night shift readiness {product_id} {when.strftime('%Y-%m-%d')} {overall}",
                "--bullet",
                f"Overall: {overall}",
                "--bullet",
                f"Report: {project_rel}/night-shift-log.md",
                "--bullet",
                f"TODO: {project_rel}/TODO.md",
            ]
            r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
            notes.append((r.stdout or r.stderr or "devlog").strip())
    except PermissionError as exc:
        notes.append(f"⚠️ VAULT SKIP: {exc}")
    return notes


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--vault", type=Path, default=None)
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--skip-live", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument(
        "--no-autofix",
        action="store_true",
        help="Disable bounded auto-fix + single re-run (default: autofix on)",
    )
    ap.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Product root (default: parent of scripts/)",
    )
    args = ap.parse_args(argv)

    global ROOT, SCRIPTS, ARTIFACTS
    if args.root is not None:
        ROOT = args.root.resolve()
        SCRIPTS = ROOT / "scripts"
        ARTIFACTS = ROOT / ".agents" / "artifacts"

    plugin = _load_plugin(ROOT)
    product_id = str(plugin.get("product_id") or ROOT.name)
    if product_id in ("product", "my-product", "example-api", "example"):
        product_id = ROOT.name
    when = _now()
    mode = "quick" if args.quick else ("full-no-live" if args.skip_live else "full")
    print(
        f"night_shift_readiness: product={product_id} root={ROOT} python={_venv_python()}",
        file=sys.stderr,
    )
    results = run_gates(quick=args.quick, skip_live=args.skip_live, plugin=plugin)

    autofix_attempts: list[dict[str, Any]] = []
    ns_plugin = plugin.get("night_shift") or {}
    autofix_enabled = (
        not args.no_autofix
        and str(ns_plugin.get("autofix", "1")).lower() not in ("0", "false", "no")
    )
    require_ready = (
        str(ns_plugin.get("require_automation_ready", "0")).lower()
        in ("1", "true", "yes")
        or os.environ.get("AUTOFIX_REQUIRE_READY", "").lower() in ("1", "true", "yes")
    )
    if autofix_enabled and any(not r.get("ok") for r in results):
        try:
            from night_shift_autofix import attempt_autofix

            autofix_attempts = attempt_autofix(
                ROOT,
                results,
                dry_run=args.dry_run,
                product_id=product_id,
                require_readiness=require_ready,
            )
            if autofix_attempts and not args.dry_run:
                # Single re-run after mechanical fixes
                results = run_gates(
                    quick=args.quick, skip_live=args.skip_live, plugin=plugin
                )
                mode = f"{mode}+autofix"
        except Exception as exc:  # noqa: BLE001
            autofix_attempts.append(
                {
                    "name": "autofix_error",
                    "ok": False,
                    "detail": str(exc),
                    "exit": 1,
                }
            )

    matrix_missing: list[str] = []
    matrix_path = ROOT / ".agents" / "policy" / "TEST_MATRIX.md"
    checker = SCRIPTS / "check_test_matrix.py"
    if matrix_path.is_file() and checker.is_file():
        sys.path.insert(0, str(SCRIPTS))
        try:
            from check_test_matrix import check_matrix

            _, matrix_rows = check_matrix(ROOT, matrix_path)
            for row in matrix_rows:
                matrix_missing.extend(row.get("missing") or [])
        except Exception as exc:  # noqa: BLE001
            matrix_missing.append(f"(matrix checker error: {exc})")

    recs = recommendations_from(
        results,
        matrix_missing,
        product_id,
        root=ROOT,
        autofix_attempts=autofix_attempts,
    )
    passed = sum(1 for r in results if r["ok"])
    total = len(results)
    overall = overall_verdict(results)
    report_md = build_report_md(
        when=when,
        results=results,
        recs=recs,
        mode=mode,
        product_id=product_id,
    )
    if autofix_attempts:
        lines = [
            "",
            "## Auto-fix attempts (bounded)",
            "",
        ]
        for a in autofix_attempts:
            status = "ok" if a.get("ok") else "fail"
            lines.append(
                f"- `{a.get('name')}` → **{status}** — {a.get('detail') or ''}"
            )
        lines.append("")
        # insert after first heading block
        report_md = report_md.replace(
            "\n## Recommendations\n",
            "\n" + "\n".join(lines) + "\n## Recommendations\n",
            1,
        )
    todo_md = build_todo_md(
        when=when,
        overall=overall,
        recs=recs,
        results=results,
        product_id=product_id,
    )

    if args.json:
        print(
            json.dumps(
                {
                    "product_id": product_id,
                    "overall": overall,
                    "passed": passed,
                    "total": total,
                    "autofix": [
                        {
                            "name": a.get("name"),
                            "ok": a.get("ok"),
                            "detail": a.get("detail"),
                        }
                        for a in autofix_attempts
                    ],
                    "results": [
                        {"name": r["name"], "ok": r["ok"], "exit": r["exit"]}
                        for r in results
                    ],
                    "recommendations": recs,
                },
                indent=2,
            )
        )

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    if not args.dry_run:
        (ARTIFACTS / "NIGHT_SHIFT_REPORT.md").write_text(report_md, encoding="utf-8")
        (ARTIFACTS / "NIGHT_SHIFT_TODO.md").write_text(todo_md, encoding="utf-8")
        print(f"artifact: {ARTIFACTS / 'NIGHT_SHIFT_REPORT.md'}")
        print(f"artifact: {ARTIFACTS / 'NIGHT_SHIFT_TODO.md'}")
    else:
        print(report_md)

    vault = _vault_root(plugin, args.vault)
    project_rel = _vault_project_rel(plugin)
    for n in write_vault(
        vault.expanduser().resolve() if isinstance(vault, Path) else Path(vault),
        project_rel,
        report_md=report_md,
        todo_md=todo_md,
        when=when,
        overall=overall,
        product_id=product_id,
        dry_run=args.dry_run,
        results=results,
    ):
        print(n)

    print(
        f"{'✅' if overall == 'PASS' else '❌'} night_shift readiness "
        f"{product_id} {overall} ({passed}/{total})"
    )
    return 0 if overall == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
