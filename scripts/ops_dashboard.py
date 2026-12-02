#!/usr/bin/env python3
"""Single Obsidian ops dashboard — what went well, failing, TODOs with links.

Writes (default):
  $PRODUCT_VAULT_ROOT/agent-tasks/OPS-DASHBOARD.md

Aggregates:
  - harness morning triage / night summary
  - catalyxt news day status
  - vault health / hygiene / pipeline status (if present)
  - security npm recheck (seed malware versions + payload IoCs)
  - kanban open counts (Backlog/Doing/Blocked)
  - portfolio harness lag

  python3 scripts/ops_dashboard.py
  python3 scripts/ops_dashboard.py --vault /opt/second-brain/vault --write
  python3 scripts/ops_dashboard.py --quick   # skip deep filesystem malware walk

Schedule (suggested):
  # after night shift / morning triage, and mid-day:
  0 1,12 * * * cd $HOME/agent-harness && python3 scripts/ops_dashboard.py --write
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import grp
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HARNESS = Path(__file__).resolve().parents[1]
HKT = ZoneInfo("Asia/Hong_Kong")

MAL_SEED = {
    "keyv": "6.0.0",
    "flat-cache": "6.1.24",
    "file-entry-cache": "11.1.6",
    "cacheable": "2.5.1",
    "cacheable-request": "13.0.20",
    "cache-manager": "7.2.10",
    "ecto": "5.0.1",
    "@cacheable/net": "2.1.1",
    "@cacheable/node-cache": "3.1.2",
    "@cacheable/memory": "2.2.1",
    "@cacheable/utils": "2.5.1",
}


@dataclass
class Item:
    severity: str  # green | attention | fail | info
    area: str
    summary: str
    link: str = ""
    action: str = ""


@dataclass
class Dashboard:
    when_utc: str
    when_hkt: str
    overall: str  # GREEN | ATTENTION | RED
    went_well: list[Item] = field(default_factory=list)
    attention: list[Item] = field(default_factory=list)
    failing: list[Item] = field(default_factory=list)
    todos: list[Item] = field(default_factory=list)


def _vault_root(explicit: Path | None) -> Path | None:
    if explicit:
        return explicit.expanduser().resolve()
    for env in ("PRODUCT_VAULT_ROOT",):
        v = os.environ.get(env)
        if v and Path(v).is_dir():
            return Path(v).resolve()
    # HSQ-2: last-resort discovery only (prefer PRODUCT_VAULT_ROOT)
    for cand in (
        Path.home() / "second-brain" / "vault",
        Path("/opt/second-brain/vault"),
    ):
        if cand.is_dir():
            import sys as _sys
            print(
                f"⚠️  ops_dashboard: vault via fallback {cand} — set PRODUCT_VAULT_ROOT",
                file=_sys.stderr,
            )
            return cand.resolve()
    return None


def _read(path: Path, limit: int = 200_000) -> str:
    if not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:limit]
    except OSError:
        return ""


def _wiki_link(vault: Path, rel: str, label: str | None = None) -> str:
    """Obsidian wikilink from agent-tasks/OPS-DASHBOARD.md to another vault note."""
    # Prefer path without .md for Obsidian
    p = rel.removesuffix(".md")
    lab = label or Path(p).name
    return f"[[{p}|{lab}]]"


def last_0315_hkt(now: datetime | None = None) -> datetime:
    """Most recent scheduled night run: 03:15 Asia/Hong_Kong."""
    local = (now or datetime.now(UTC)).astimezone(HKT)
    deadline = local.replace(hour=3, minute=15, second=0, microsecond=0)
    if local < deadline:
        deadline -= timedelta(days=1)
    return deadline


def parse_night_all_report(text: str) -> tuple[str, int, int, list[tuple[str, int, bool]]]:
    """Return (PASS|FAIL|'', passed, total, [(product, exit, failed)])."""
    overall = ""
    passed = 0
    total = 0
    m = re.search(r"\*\*Overall:\*\*\s*(PASS|FAIL|DEGRADED|RED_SUITE)\s*\((\d+)/(\d+)", text)
    if m:
        overall = m.group(1)
        passed = int(m.group(2))
        total = int(m.group(3))
    rows: list[tuple[str, int, bool]] = []
    in_table = False
    for line in text.splitlines():
        if line.startswith("| Product |") and "Exit" in line:
            in_table = True
            continue
        if not in_table:
            continue
        if line.startswith("|---"):
            continue
        if not line.startswith("|"):
            break
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3:
            continue
        pid = cells[0].strip("` ")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", pid):
            continue
        exit_m = re.search(r"-?\d+", cells[2])
        exit_code = int(exit_m.group(0)) if exit_m else 1
        failed = (
            exit_code != 0
            or "❌" in cells[1]
            or "🟡" in cells[1]
            or any(v in cells[1] for v in ("FAIL", "DEGRADED", "RED_SUITE"))
        )
        rows.append((pid, exit_code, failed))
    return overall, passed, total, rows


def collect_night(vault: Path | None, harness: Path) -> tuple[list[Item], list[Item], list[Item]]:
    """Night readiness comes only from NIGHT_SHIFT_ALL_REPORT.md.

    A missing report, or one older than the last 03:15 HKT run, is RED/stale.
    Morning triage and SUMMARY.md must not repaint those rows as PASS.
    """
    well: list[Item] = []
    att: list[Item] = []
    fail: list[Item] = []
    report = harness / ".agents/artifacts/NIGHT_SHIFT_ALL_REPORT.md"
    if not report.is_file():
        fail.append(
            Item(
                "fail",
                "night_shift",
                "Night readiness RED/stale: NIGHT_SHIFT_ALL_REPORT.md missing",
                action="Run night_shift_all_products.py",
            )
        )
        return well, att, fail
    mtime = datetime.fromtimestamp(report.stat().st_mtime, UTC)
    if mtime < last_0315_hkt():
        fail.append(
            Item(
                "fail",
                "night_shift",
                "Night readiness RED/stale: NIGHT_SHIFT_ALL_REPORT.md older than 03:15 HKT",
                action="Run night_shift_all_products.py",
            )
        )
        return well, att, fail
    text = _read(report, limit=200_000)
    overall, passed, total, rows = parse_night_all_report(text)
    count = f"{passed}/{total}" if total else "0/0"
    headline = f"Night readiness overall **{count}** ({overall or 'UNKNOWN'})"
    if overall == "PASS" and total and passed == total and not any(f for _, _, f in rows):
        well.append(Item("green", "night_shift", headline))
    else:
        fail.append(Item("fail", "night_shift", headline, action="Open NIGHT_SHIFT_ALL_REPORT.md"))
    for pid, exit_code, failed in rows:
        if failed:
            link = (
                _wiki_link(vault, f"01-Projects/{pid}/TODO.md", f"{pid} TODO")
                if vault
                else ""
            )
            fail.append(
                Item(
                    "fail",
                    "night_shift",
                    f"Night readiness FAIL: **{pid}** exit {exit_code}",
                    link=link,
                    action=f"Open product TODO / re-run readiness for {pid}",
                )
            )
        else:
            well.append(Item("green", "night_shift", f"Night readiness PASS: **{pid}**"))
    return well, att, fail


def collect_news(vault: Path | None) -> tuple[list[Item], list[Item], list[Item], list[Item]]:
    well: list[Item] = []
    att: list[Item] = []
    fail: list[Item] = []
    todos: list[Item] = []
    cat = Path.home() / "catalyxt-website"
    script = cat / "scripts" / "news_day_status.py"
    state = "unknown"
    detail = ""
    day = datetime.now(HKT).strftime("%Y-%m-%d")
    if script.is_file():
        try:
            r = subprocess.run(
                [sys.executable, str(script), "--date", day, "--no-write"],
                cwd=str(cat),
                capture_output=True,
                text=True,
                check=False,
                timeout=45,
            )
        except subprocess.TimeoutExpired:
            r = subprocess.CompletedProcess(args=[], returncode=124, stdout="", stderr="timeout 45s")
        out = (r.stdout or "") + (r.stderr or "")
        m = re.search(r"state=(\S+)", out)
        if m:
            state = m.group(1)
        for line in out.splitlines():
            if line.strip().startswith("Open") or "missing" in line.lower() or "Tick" in line:
                detail = line.strip()
                break
    link = ""
    if vault:
        # news-inbox day
        inbox = f"01-Projects/catalyxt/news-inbox/{day}"
        if (vault / f"{inbox}.md").is_file():
            link = _wiki_link(vault, f"{inbox}.md", f"news inbox {day}")
        else:
            link = _wiki_link(vault, "01-Projects/catalyxt/TODO.md", "catalyxt TODO")

    if state == "published":
        well.append(Item("green", "news", f"Catalyxt news **published** for HKT {day}", link=link))
    elif state == "ready_to_publish":
        att.append(
            Item(
                "attention",
                "news",
                f"News ready to publish (ticks done) — HKT {day}",
                link=link,
                action="Wait publish timer or: publish_ready_news_inbox.py --deploy",
            )
        )
        todos.append(
            Item(
                "attention",
                "news",
                f"Publish news for {day}",
                link=link,
                action="python3 ~/catalyxt-website/scripts/publish_ready_news_inbox.py --deploy",
            )
        )
    elif state == "ready_to_tick":
        # CEO 2026-11-24: the tick rule is gone — publish_ready_news_inbox.py
        # auto-selects the top 3-5 slate (CEO 2026-11-20 automation). Ticking
        # the inbox is now an optional override, never a required step.
        well.append(
            Item(
                "green",
                "news",
                f"News auto-publish armed — top 3–5 go live at the next timer (HKT {day}); ticks optional",
                link=link,
            )
        )
    elif state == "missing_candidates":
        fail.append(
            Item(
                "fail",
                "news",
                f"News **missing candidates** for HKT {day}",
                link=link,
                action="python3 ~/catalyxt-website/scripts/run_news_candidates_timer.py",
            )
        )
        todos.append(
            Item(
                "fail",
                "news",
                f"Generate candidates for {day}",
                link=link,
                action="run_news_candidates_timer.py",
            )
        )
    else:
        att.append(Item("attention", "news", f"News state unknown ({state}) {detail}"))
    return well, att, fail, todos


def _load_vault_health_probe():
    """Load the second-brain probe. The weekly file is not the live status."""
    import importlib.util

    script = Path(
        os.environ.get(
            "VAULT_HEALTH_PROBE",
            "/opt/second-brain/scripts/vault_health_probe.py",
        )
    )
    spec = importlib.util.spec_from_file_location("vault_health_probe_live", script)
    if spec is None or spec.loader is None:
        raise ImportError(str(script))
    mod = importlib.util.module_from_spec(spec)
    # dataclass looks up the module in sys.modules during class creation.
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def collect_vault_health(vault: Path | None, *, probe_fn=None):
    """Vault row is live stack probes. The weekly file is the full report only."""
    well: list[Item] = []
    att: list[Item] = []
    fail: list[Item] = []
    if not vault:
        return well, att, fail
    health = vault / "agent-tasks" / "health-status.md"
    link = _wiki_link(vault, "agent-tasks/health-status.md", "health-status")
    if not _read(health):
        att.append(Item("attention", "vault", "health-status.md missing", link=link))
    try:
        mod = _load_vault_health_probe()
        probe = (probe_fn or mod.probe_stack)()
        rows = mod.dashboard_rows(probe)
    except (OSError, subprocess.SubprocessError, ImportError, ValueError, TypeError, KeyError, StopIteration, RuntimeError):
        fail.append(Item("fail", "vault", "Vault health live probe failed", link=link))
        return well, att, fail
    for row in rows:
        item = Item(row.severity, "vault", row.summary, link=link, action=row.action)
        if row.bucket == "well":
            well.append(item)
        elif row.bucket == "fail":
            fail.append(item)
        else:
            att.append(item)
    return well, att, fail


def collect_kanban(vault: Path | None) -> tuple[list[Item], list[Item]]:
    att: list[Item] = []
    todos: list[Item] = []
    if not vault:
        return att, todos
    kanban = vault / "agent-tasks" / "kanban.md"
    text = _read(kanban)
    if not text:
        return att, todos
    link = _wiki_link(vault, "agent-tasks/kanban.md", "kanban")
    section = None
    counts = {"Backlog": 0, "Doing": 0, "Blocked": 0, "Spec": 0}
    open_items: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
            continue
        if section in counts and line.strip().startswith("- [ ]"):
            counts[section] = counts.get(section, 0) + 1
            if section in ("Doing", "Blocked", "Spec") and len(open_items) < 8:
                open_items.append(line.strip()[:100])
    if counts.get("Blocked", 0):
        att.append(
            Item(
                "attention",
                "kanban",
                f"Kanban **Blocked**: {counts['Blocked']}",
                link=link,
                action="Review Blocked section",
            )
        )
    if counts.get("Doing", 0):
        att.append(
            Item(
                "attention",
                "kanban",
                f"Kanban **Doing**: {counts['Doing']}",
                link=link,
            )
        )
    for it in open_items:
        todos.append(Item("attention", "kanban", it, link=link))
    if sum(counts.values()) == 0:
        # still backlog
        if counts.get("Backlog", 0) == 0 and "## Backlog" in text:
            pass
    bl = len(re.findall(r"^- \[ \] ", text, re.MULTILINE))
    if bl and not todos:
        todos.append(
            Item(
                "info",
                "kanban",
                f"{bl} open checkbox items on kanban",
                link=link,
            )
        )
    return att, todos


_SETUP_MJS_HINTS = ("keyv", "flat-cache", "file-entry-cache", "cacheable")


def _is_suspect_payload(pat: str, path: Path) -> bool:
    if pat != "setup.mjs":
        return True
    s = str(path).lower()
    return any(h in s for h in _SETUP_MJS_HINTS)


def _scan_root_security(
    root: Path, quick: bool, bad_found: list[str], payload_found: list[str]
) -> None:
    if not root.is_dir():
        return
    for lock in root.rglob("package-lock.json"):
        if "node_modules" in lock.parts:
            continue
        try:
            data = json.loads(lock.read_text(encoding="utf-8", errors="replace"))
        except (OSError, json.JSONDecodeError):
            continue
        pkgs = data.get("packages") or {}
        for k, v in pkgs.items():
            if not isinstance(v, dict):
                continue
            name = v.get("name") or k.split("node_modules/")[-1]
            ver = v.get("version") or ""
            if name in MAL_SEED and ver == MAL_SEED[name]:
                bad_found.append(f"{name}@{ver} in {lock}")
    if not quick:
        for pat in ("setup.mjs", "Math_Symbol.js", "math_init.js"):
            for p in root.rglob(pat):
                if ".git" in p.parts:
                    continue
                if _is_suspect_payload(pat, p):
                    payload_found.append(str(p))


def collect_security(
    quick: bool, vault: Path | None = None
) -> tuple[list[Item], list[Item], list[Item]]:
    well: list[Item] = []
    att: list[Item] = []
    fail: list[Item] = []
    # Scan home product roots only by default (fast); optional deep
    roots = [
        Path.home() / "catalyxt-website",
        Path.home() / "zk-business-card",
        Path.home() / "email-detach",
        Path.home() / "watchlist",
    ]
    bad_found: list[str] = []
    payload_found: list[str] = []
    for root in roots:
        _scan_root_security(root, quick, bad_found, payload_found)

    # home-level payload hunt limited
    for pat in ("Math_Symbol.js", "gh-token-monitor.sh", "gh-token-monitor.service"):
        for p in Path.home().glob(pat):
            payload_found.append(str(p))

    if bad_found:
        for b in bad_found[:10]:
            fail.append(
                Item(
                    "fail",
                    "security",
                    f"Malicious npm pin: {b}",
                    action="Isolate host; remove package; rotate credentials",
                )
            )
    if payload_found:
        for path_s in payload_found[:10]:
            fail.append(
                Item(
                    "fail",
                    "security",
                    f"Payload IoC file: `{path_s}`",
                    action="Do not execute; quarantine; forensic review",
                )
            )
    if not bad_found and not payload_found:
        well.append(
            Item(
                "green",
                "security",
                "npm keyv/ChainDrop seed scan: **no malicious pins/payloads** in home product trees",
                action="Last check embedded in this dashboard",
            )
        )

    # Weekly deep root/containerd result (security_root_ioc_scan.py)
    ioc_link = ""
    if vault:
        ioc_link = _wiki_link(vault, "agent-tasks/security-ioc-status.md", "security-ioc-status")
        jpath = vault / "agent-tasks" / "security-ioc-last.json"
        if jpath.is_file():
            try:
                deep = json.loads(jpath.read_text(encoding="utf-8", errors="replace"))
            except (OSError, json.JSONDecodeError):
                deep = {}
            when = deep.get("when_utc") or "unknown"
            if deep.get("status") == "fail":
                n_pin = deep.get("pin_count") or len(deep.get("malicious_pins") or [])
                n_pay = deep.get("payload_count") or len(deep.get("payload_paths") or [])
                fail.append(
                    Item(
                        "fail",
                        "security",
                        f"Weekly root/containerd IoC **FAIL** ({n_pin} pins, {n_pay} payloads) @ {when}",
                        link=ioc_link,
                        action="Open security-ioc-status; isolate; re-scan with sudo --deep",
                    )
                )
                for b in (deep.get("malicious_pins") or [])[:5]:
                    fail.append(
                        Item(
                            "fail",
                            "security",
                            f"Deep IoC pin: {b}",
                            link=ioc_link,
                            action="Quarantine package; rotate credentials",
                        )
                    )
            elif deep.get("status") == "ok":
                well.append(
                    Item(
                        "green",
                        "security",
                        f"Weekly root/containerd IoC **clean** @ {when}",
                        link=ioc_link,
                        action="Timer: security-root-ioc.timer (Sun 04:30 UTC)",
                    )
                )
            else:
                att.append(
                    Item(
                        "attention",
                        "security",
                        f"Deep IoC scan status unknown ({deep.get('status')})",
                        link=ioc_link,
                    )
                )
        else:
            att.append(
                Item(
                    "attention",
                    "security",
                    "No weekly root/containerd IoC scan yet",
                    action="sudo python3 scripts/security_root_ioc_scan.py --deep --write-dashboard",
                )
            )
    return well, att, fail


def collect_portfolio() -> tuple[list[Item], list[Item]]:
    well: list[Item] = []
    att: list[Item] = []
    sot = (HARNESS / "VERSION").read_text(encoding="utf-8").strip() if (HARNESS / "VERSION").is_file() else "?"
    products = HARNESS / "config" / "night_shift_products.yaml"
    lag: list[str] = []
    if products.is_file():
        for line in products.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or ":" not in line:
                continue
            pid, raw = line.split(":", 1)
            pid = pid.strip()
            if pid == "agent-harness":
                continue
            raw_clean = raw.strip()
            if " #" in raw_clean:
                raw_clean = raw_clean.split(" #", 1)[0].strip()
            raw_clean = raw_clean.strip("\"'")
            root = Path(os.path.expanduser(raw_clean))
            hv = root / ".agents" / "HARNESS_VERSION"
            if not hv.is_file():
                lag.append(f"{pid}:missing")
                continue
            v = hv.read_text(encoding="utf-8").lstrip("\ufeff").strip()
            if v != sot:
                lag.append(f"{pid}:{v}")
    if lag:
        att.append(
            Item(
                "attention",
                "portfolio",
                f"Harness lag vs SoT {sot}: {', '.join(lag)}",
                action="python3 scripts/portfolio_install_report.py --install --push",
            )
        )
    else:
        well.append(Item("green", "portfolio", f"All products on harness **{sot}**"))
    return well, att


def collect_waivers(harness: Path) -> tuple[list[Item], list[Item]]:
    """HSQ-2: surface 30d waiver counts from WAIVER_LOG.jsonl."""
    well: list[Item] = []
    att: list[Item] = []
    log = harness / ".agents" / "artifacts" / "WAIVER_LOG.jsonl"
    if not log.is_file():
        return well, att
    from collections import Counter
    from datetime import datetime, timedelta
    cutoff = datetime.now(UTC) - timedelta(days=30)
    by_type: Counter[str] = Counter()
    n = 0
    try:
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            ts = row.get("ts") or ""
            try:
                when = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            except ValueError:
                when = cutoff
            if when.tzinfo is None:
                when = when.replace(tzinfo=UTC)
            if when < cutoff:
                continue
            n += 1
            by_type[str(row.get("waiver_type") or "?")] += 1
    except OSError:
        return well, att
    if n == 0:
        well.append(Item("green", "waiver", "Spec waivers (30d): **0**"))
    elif n < 10:
        att.append(
            Item(
                "attention",
                "waiver",
                f"Spec waivers (30d): **{n}** ({dict(by_type)})",
                action="python3 scripts/waiver_report.py --days 30",
            )
        )
    else:
        att.append(
            Item(
                "attention",
                "waiver",
                f"Spec waivers (30d): **{n}** HIGH — review policy",
                action="python3 scripts/waiver_report.py --days 30",
            )
        )
    return well, att


def _restic_slot(now: datetime) -> tuple[datetime, bool]:
    """Night timer is 19:40 UTC, which is 03:40 HKT the next calendar day.

    Before today's 19:40 UTC, grade yesterday's slot. After it, grade today's
    slot and keep DID-NOT-RUN only while that fire has not finished.
    """
    slot = now.astimezone(UTC).replace(hour=19, minute=40, second=0, microsecond=0)
    if now < slot:
        return slot - timedelta(days=1), False
    return slot, now < slot + timedelta(hours=2)


def collect_vault_restic(vault: Path | None) -> tuple[list[Item], list[Item], list[Item]]:
    """Daily vault-restic-night + rclone pcloud:vault-restic. Does not run a backup."""
    del vault
    well: list[Item] = []
    att: list[Item] = []
    fail: list[Item] = []
    now = datetime.now(UTC)
    expected, slot_open = _restic_slot(now)
    day = expected.strftime("%Y-%m-%d")
    log = f"/var/log/vault-restic-night/cleanup-{day}.log"
    log_mtime = ""
    try:
        st = subprocess.run(
            ["sudo", "-n", "stat", "-c", "%y", log],
            capture_output=True,
            text=True,
            timeout=8,
        )
        if st.returncode == 0:
            log_mtime = (st.stdout or "").strip().split(".", 1)[0]
    except (OSError, subprocess.TimeoutExpired):
        log_mtime = ""

    night = "DID-NOT-RUN"
    ok_at = ""
    try:
        proc = subprocess.run(
            [
                "journalctl",
                "-u",
                "vault-restic-night.service",
                "--since",
                expected.strftime("%Y-%m-%d %H:%M:%S UTC"),
                "--no-pager",
                "-o",
                "cat",
            ],
            capture_output=True,
            text=True,
            timeout=8,
        )
        text = proc.stdout or ""
        for line in text.splitlines():
            if "vault-restic-night: OK" in line:
                night = "PASS"
                ok_at = line.strip()
        if night != "PASS":
            if "CLEANUP SKIPPED" in text or "BLOCKED" in text or "error" in text.lower():
                night = "FAIL"
            elif log_mtime and not slot_open:
                night = "PASS"
            elif slot_open:
                night = "DID-NOT-RUN"
            else:
                night = "FAIL"
    except (OSError, subprocess.TimeoutExpired):
        if log_mtime and not slot_open:
            night = "PASS"
        elif slot_open:
            night = "DID-NOT-RUN"
        else:
            night = "FAIL"

    rclone_state = "FAIL"
    try:
        proc = subprocess.run(
            ["sudo", "-n", "rclone", "lsd", "pcloud:vault-restic"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode == 0:
            rclone_state = "PASS"
    except (OSError, subprocess.TimeoutExpired):
        rclone_state = "FAIL"

    when = ok_at or (f"log {log} @ {log_mtime} UTC" if log_mtime else f"slot {day} 19:40 UTC")
    summary = (
        f"vault-restic-night **{night}** ({when}; timer 19:40 UTC / 03:40 HKT next day); "
        f"rclone pcloud:vault-restic **{rclone_state}** (root lsd)"
    )
    item = Item(
        "info",
        "vault-restic",
        summary,
        action="journalctl -u vault-restic-night.service --since 'yesterday 19:40 UTC'",
    )
    if night == "FAIL" or rclone_state == "FAIL":
        item.severity = "fail"
        fail.append(item)
    elif night == "DID-NOT-RUN":
        item.severity = "attention"
        att.append(item)
    else:
        item.severity = "green"
        well.append(item)
    return well, att, fail


def append_ops_snapshot(d: Dashboard, vault: Path | None) -> None:
    """HSQ-2: append one JSONL snapshot for trend mining."""
    row = {
        "ts": d.when_utc,
        "overall": d.overall,
        "went_well": len(d.went_well),
        "attention": len(d.attention),
        "failing": len(d.failing),
        "todos": len(d.todos),
    }
    paths = [HARNESS / ".agents" / "artifacts" / "OPS_SNAPSHOTS.jsonl"]
    if vault:
        paths.append(vault / "agent-tasks" / "ops-snapshots.jsonl")
    for path in paths:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError:
            continue



def build(vault: Path | None, quick: bool = False, write_snapshot: bool = True) -> Dashboard:
    now = datetime.now(UTC)
    hkt = datetime.now(HKT)
    d = Dashboard(
        when_utc=now.strftime("%Y-%m-%d %H:%M UTC"),
        when_hkt=hkt.strftime("%Y-%m-%d %H:%M HKT"),
        overall="GREEN",
    )
    w, a, f = collect_night(vault, HARNESS)
    d.went_well.extend(w)
    d.attention.extend(a)
    d.failing.extend(f)

    w, a, f, t = collect_news(vault)
    d.went_well.extend(w)
    d.attention.extend(a)
    d.failing.extend(f)
    d.todos.extend(t)

    w, a, f = collect_vault_health(vault)
    d.went_well.extend(w)
    d.attention.extend(a)
    d.failing.extend(f)

    w, a, f = collect_vault_restic(vault)
    d.went_well.extend(w)
    d.attention.extend(a)
    d.failing.extend(f)

    a, t = collect_kanban(vault)
    d.attention.extend(a)
    d.todos.extend(t)

    w, a, f = collect_security(quick=quick, vault=vault)
    d.went_well.extend(w)
    d.attention.extend(a)
    d.failing.extend(f)

    w, a = collect_portfolio()
    d.went_well.extend(w)
    d.attention.extend(a)

    w, a = collect_waivers(HARNESS)
    d.went_well.extend(w)
    d.attention.extend(a)

    # Night fail tickets as todos — only if that product is still failing
    fail_ids = set()
    for item in d.failing:
        m = re.search(r"\*\*([a-zA-Z0-9_-]+)\*\*", item.summary)
        if m:
            fail_ids.add(m.group(1))
    tickets = HARNESS / ".agents/artifacts/NIGHT_FAIL_TICKETS.md"
    ttext = _read(tickets)
    for line in ttext.splitlines():
        if line.strip().startswith("- [ ]"):
            body = line.strip()[6:][:120]
            mentioned = re.findall(r"\[([a-zA-Z0-9_-]+)\]", body)
            if mentioned and not any(m in fail_ids for m in mentioned):
                continue
            d.todos.append(
                Item(
                    "fail",
                    "night_shift",
                    body,
                    action="See NIGHT_FAIL_TICKETS / product TODO",
                )
            )

    if d.failing:
        d.overall = "RED"
    elif d.attention or d.todos:
        d.overall = "ATTENTION"
    else:
        d.overall = "GREEN"
    if write_snapshot:
        append_ops_snapshot(d, vault)
    return d


def render(d: Dashboard, vault: Path | None) -> str:
    emoji = {"GREEN": "🟢", "ATTENTION": "🟡", "RED": "🔴"}.get(d.overall, "⚪")

    def section(title: str, items: list[Item], empty: str) -> list[str]:
        lines = [f"## {title}", ""]
        if not items:
            lines.append(empty)
            lines.append("")
            return lines
        lines.append("| Sev | Area | Summary | Link | Action |")
        lines.append("|-----|------|---------|------|--------|")
        for it in items:
            link = it.link or "—"
            act = it.action.replace("|", "\\|") if it.action else "—"
            lines.append(
                f"| {it.severity} | {it.area} | {it.summary} | {link} | {act} |"
            )
        lines.append("")
        return lines

    lines = [
        "---",
        "tags:",
        "  - type/ops",
        "  - domain/ops",
        "  - dashboard",
        "---",
        "",
        "# OPS DASHBOARD",
        "",
        f"**Overall:** {emoji} **{d.overall}**  ",
        f"**Updated:** {d.when_utc} · {d.when_hkt}  ",
        "**Generator:** `python3 scripts/ops_dashboard.py --write`  ",
        "",
        "> **How to use:** Open this note first every morning.  ",
        "> - 🟢 **GREEN** → nothing required  ",
        "> - 🟡 **ATTENTION** / 🔴 **RED** → use **Link** column, then clear the source so next refresh goes green  ",
        "",
        "## Desk board",
        "![[agent-tasks/desk-board]]",
        "",
        "## Watchlist notes",
        "![[agent-tasks/WATCHLIST-NOTES]]",
        "",
        "## Scout",
        "![[agent-tasks/SCOUT]]",
        "",
        "## Substack",
        "![[agent-tasks/SUBSTACK]]",
        "",
        "## At a glance",
        "",
        "| | Count |",
        "|--|------:|",
        f"| Went well | {len(d.went_well)} |",
        f"| Needs attention | {len(d.attention)} |",
        f"| Failing | {len(d.failing)} |",
        f"| To-do | {len(d.todos)} |",
        "",
    ]
    lines.extend(section("✅ What went well", d.went_well, "_Nothing recorded this run._"))
    lines.extend(
        section(
            "⚠️ Needs attention",
            d.attention,
            "_None — no soft warnings._",
        )
    )
    lines.extend(
        section(
            "❌ Failing (require attention)",
            d.failing,
            "_None — no hard fails._",
        )
    )
    lines.extend(section("☐ To-do", d.todos, "_No open action items from this aggregator._"))

    # When tests run — same map as night-shift-log (SoT test_trigger_schedule.py)
    try:
        sys.path.insert(0, str(HARNESS / "scripts"))
        from test_trigger_schedule import schedule_markdown

        lines.append(schedule_markdown(compact=False).rstrip())
        lines.append("")
        lines.append(
            "> **Act rule:** GitHub daytime red → fix on GitHub. "
            "Night FAIL on this dashboard → open product TODO / night-shift-log. "
            "News/kanban → Attention links only."
        )
        lines.append("")
    except Exception:  # noqa: BLE001
        lines.extend(
            [
                "## When tests run",
                "",
                "_Install `scripts/test_trigger_schedule.py` (agent-harness SoT)._",
                "",
            ]
        )

    lines.extend(
        [
            "## Source map (do not hunt 10 pages — start here)",
            "",
            "| Signal | Note |",
            "|--------|------|",
        ]
    )
    if vault:
        lines.extend(
            [
                f"| Night shift multi-product | {_wiki_link(vault, 'agent-tasks/night-shift/SUMMARY.md', 'night-shift SUMMARY')} |",
                "| Per-product night TODO | `01-Projects/<product>/TODO.md` |",
                "| Catalyxt news inbox | `01-Projects/catalyxt/news-inbox/YYYY-MM-DD` |",
                f"| Vault health | {_wiki_link(vault, 'agent-tasks/health-status.md', 'health-status')} |",
                f"| Hygiene | {_wiki_link(vault, 'agent-tasks/hygiene-status.md', 'hygiene-status')} |",
                f"| Pipeline | {_wiki_link(vault, 'agent-tasks/pipeline-status.md', 'pipeline-status')} |",
                f"| Kanban | {_wiki_link(vault, 'agent-tasks/kanban.md', 'kanban')} |",
                f"| Security IoC (weekly deep) | {_wiki_link(vault, 'agent-tasks/security-ioc-status.md', 'security-ioc-status')} |",
                "| Test schedule SoT | `agent-harness/scripts/test_trigger_schedule.py` + section above |",
                "| Per-product night detail | `01-Projects/<id>/night-shift-log.md` (includes same schedule) |",
                "| GitHub daytime CI | Each repo → Actions → `daytime-gates` |",
                "| GitHub daytime snapshot | `python3 scripts/github_daytime_status.py --write` → section below |",
                f"| This dashboard | {_wiki_link(vault, 'agent-tasks/OPS-DASHBOARD.md', 'OPS-DASHBOARD')} |",
            ]
        )
    else:
        lines.append("| Vault | not found — set PRODUCT_VAULT_ROOT |")

    # Tier B-5: embed GitHub daytime snapshot (best-effort; never blocks dashboard)
    try:
        sys.path.insert(0, str(HARNESS / "scripts"))
        from github_daytime_status import collect, render_markdown

        gh_rows = collect()
        gh_md = render_markdown(gh_rows)
        # Normalize H1 → H2 for embedding under OPS
        gh_body_lines: list[str] = []
        for ln in gh_md.splitlines():
            if ln.startswith("# "):
                gh_body_lines.append("## " + ln[2:])
            else:
                gh_body_lines.append(ln)
        lines.append("")
        lines.extend(gh_body_lines)
        lines.append("")
    except Exception:  # noqa: BLE001
        lines.extend(
            [
                "",
                "## GitHub daytime-gates status (Tier B-5)",
                "",
                "_Run `python3 scripts/github_daytime_status.py --write` (requires `gh`)._",
                "",
            ]
        )

    lines.extend(
        [
            "",
            "## Refresh commands",
            "",
            "```bash",
            "export PRODUCT_VAULT_ROOT=/opt/second-brain/vault",
            "cd ~/agent-harness",
            "python3 scripts/night_shift_morning_triage.py",
            "python3 scripts/github_daytime_status.py --write",
            "python3 scripts/ops_dashboard.py --write",
            "sudo python3 scripts/security_root_ioc_scan.py --deep --write-dashboard",
            "```",
            "",
            "## Regular security check",
            "",
            "- **Daily (this dashboard):** home product lockfiles for **keyv/ChainDrop** seed pins + payload filenames.",
            "- **Weekly deep:** `security-root-ioc.timer` (Sun 04:30 UTC) runs "
            "`security_root_ioc_scan.py --deep` over home, `/opt`, and containerd. "
            "Findings → fail rows here + [[agent-tasks/security-ioc-status|security-ioc-status]]. "
            "Clean → green line only.",
            "- **Manual:** `sudo python3 scripts/security_root_ioc_scan.py --deep --write-dashboard`",
            "",
            "_Auto-generated — do not hand-edit the tables; fix sources and re-run generator._",
            "Hand rows kept between the markers below survive the next --write.",
            "<!-- hand-rows:start -->",
            "<!-- hand-rows:end -->",
            "",
        ]
    )
    return "\n".join(lines)


def _preserve_hand_rows(md: str, previous: str) -> str:
    """Keep a hand-written block. Generator tables are replaced; this block is not."""
    match = re.search(
        r"<!-- hand-rows:start -->.*?<!-- hand-rows:end -->",
        previous,
        re.S,
    )
    if not match:
        return md
    block = match.group(0)
    fresh = re.search(
        r"<!-- hand-rows:start -->.*?<!-- hand-rows:end -->",
        md,
        re.S,
    )
    if not fresh:
        return md.rstrip() + "\n" + block + "\n"
    return md[: fresh.start()] + block + md[fresh.end() :]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--vault", type=Path, default=None)
    ap.add_argument("--write", action="store_true", default=True)
    ap.add_argument("--no-write", action="store_true")
    ap.add_argument("--quick", action="store_true", help="Faster security (lockfiles only)")
    ap.add_argument("--stdout", action="store_true")
    args = ap.parse_args(argv)
    vault = _vault_root(args.vault)
    d = build(vault, quick=args.quick, write_snapshot=not args.no_write)
    md = render(d, vault)
    if vault:
        prev = vault / "agent-tasks" / "OPS-DASHBOARD.md"
        if prev.is_file():
            md = _preserve_hand_rows(md, prev.read_text(encoding="utf-8", errors="replace"))
    printed = False
    if args.stdout or args.no_write:
        print(md)
        printed = True
    if not args.no_write:
        if not vault:
            print("ops_dashboard: no vault — printed only", file=sys.stderr)
            if not printed:
                print(md)
            return 1
        out = vault / "agent-tasks" / "OPS-DASHBOARD.md"
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(
                prefix=".OPS-DASHBOARD.", suffix=".tmp", dir=str(out.parent)
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(md)
                os.replace(tmp, out)
            except Exception:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
            try:
                os.chmod(out, 0o664)
            except OSError:
                pass
            try:
                os.chown(out, -1, grp.getgrnam("secondbrain").gr_gid)
            except (OSError, KeyError):
                pass
            print(f"ops_dashboard overall={d.overall} wrote={out}")
        except OSError as e:
            # fallback home vault
            alt = Path.home() / "second-brain" / "vault" / "agent-tasks" / "OPS-DASHBOARD.md"
            try:
                alt.parent.mkdir(parents=True, exist_ok=True)
                alt.write_text(md, encoding="utf-8")
                print(f"ops_dashboard overall={d.overall} wrote={alt} (fallback: {e})")
            except OSError as e2:
                print(md)
                print(f"ops_dashboard write failed: {e2}", file=sys.stderr)
                return 1
    return 0 if d.overall != "RED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
