#!/usr/bin/env python3
"""Load `.agents/product_plugin.yaml` — stack-agnostic product config."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None


def plugin_path(product_root: Path) -> Path:
    return product_root / ".agents" / "product_plugin.yaml"


def load_plugin(product_root: Path) -> dict[str, Any]:
    """Return plugin dict or {} if missing/unreadable."""
    path = plugin_path(product_root)
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8")
    if yaml is not None:
        data = yaml.safe_load(text) or {}
        return data if isinstance(data, dict) else {}
    # Minimal fallback without PyYAML (stdlib only)
    return _parse_minimal_plugin(text)


def _parse_minimal_plugin(text: str) -> dict[str, Any]:
    """Tiny subset: product_path_prefixes + smoke name/cmd/cwd + review_scope ints."""
    out: dict[str, Any] = {}
    m = re.search(
        r"^product_path_prefixes:\s*\n((?:[ \t]+-[ \t]+.+\n?)+)",
        text,
        re.MULTILINE,
    )
    if m:
        prefs = re.findall(r"^[ \t]+-[ \t]+(\S+)\s*$", m.group(1), re.MULTILINE)
        out["product_path_prefixes"] = prefs

    # review_scope: large_* integers (HSQ-1; stdlib when PyYAML absent)
    rsm = re.search(
        r"^review_scope:\s*\n(.*?)(?=^[a-zA-Z_][\w-]*:|\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    if rsm:
        rs: dict[str, Any] = {}
        for km in re.finditer(
            r"^[ \t]+(large_files|large_lines|large_non_test_loc|large_product_paths):\s*(\d+)\s*$",
            rsm.group(1),
            re.MULTILINE,
        ):
            rs[km.group(1)] = int(km.group(2))
        if rs:
            out["review_scope"] = rs

    def _parse_smoke_list(key: str) -> list[dict[str, Any]]:
        # smoke / smoke_ci: list items start with "- name:" (stdlib, no PyYAML)
        found: list[dict[str, Any]] = []
        sm = re.search(
            rf"^{key}:\s*\n(.*?)(?=^[a-zA-Z_][\w-]*:|\Z)",
            text,
            re.MULTILINE | re.DOTALL,
        )
        if not sm:
            return found
        section = sm.group(1)
        parts = re.split(r"(?m)^([ \t]+-[ \t]+name:\s*\S+[ \t]*\n)", section)
        i = 1
        while i + 1 < len(parts):
            head = parts[i]
            body = parts[i + 1]
            i += 2
            nm = re.search(r"name:\s*(\S+)", head)
            if not nm:
                continue
            name = nm.group(1).strip().strip("'\"")
            cmd_m = re.search(r"cmd:\s*\[([^\]]*)\]", body)
            if not cmd_m:
                continue
            argv = [
                p.strip().strip("'\"") for p in cmd_m.group(1).split(",") if p.strip()
            ]
            entry: dict[str, Any] = {"name": name, "cmd": argv}
            cwd_m = re.search(r"cwd:\s*(\S+)", body)
            if cwd_m:
                entry["cwd"] = cwd_m.group(1).strip().strip("'\"")
            found.append(entry)
        return found

    smoke = _parse_smoke_list("smoke")
    if smoke:
        out["smoke"] = smoke
    smoke_ci = _parse_smoke_list("smoke_ci")
    if smoke_ci:
        out["smoke_ci"] = smoke_ci

    # web_e2e: enabled/strict/require_s_ids + surfaces list (stdlib, no PyYAML)
    we: dict[str, Any] = {}
    wm = re.search(
        r"^web_e2e:\s*\n(.*?)(?=^[a-zA-Z_][\w-]*:|\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    if wm:
        section = wm.group(1)
        for key in ("enabled", "strict", "require_s_ids", "auto_detect", "comet_required"):
            key_m = re.search(rf"^[ \t]+{key}:\s*(\S+)", section, re.MULTILINE)
            if key_m:
                raw = key_m.group(1).strip().strip("'\"")
                if raw.lower() in ("true", "yes", "1"):
                    we[key] = True
                elif raw.lower() in ("false", "no", "0"):
                    we[key] = False
                else:
                    we[key] = raw
        # surfaces: remainder of web_e2e after "surfaces:" key (avoid mid-block keys)
        surfaces: list[dict[str, Any]] = []
        sm = re.search(r"^[ \t]+surfaces:\s*\n(.*)\Z", section, re.MULTILINE | re.DOTALL)
        if sm:
            body = sm.group(1)
            # Surface list items: 4-space indent "- id:" (not 8-space nested scenarios)
            parts = re.split(r"(?m)^( {4}-\s+id:\s*\S+[ \t]*\n)", body)
            if len(parts) == 1:
                # try 2-space list under surfaces
                parts = re.split(r"(?m)^( {2}-\s+id:\s*\S+[ \t]*\n)", body)
            i = 1
            while i + 1 < len(parts):
                head = parts[i]
                block = parts[i + 1]
                i += 2
                sid_m = re.search(r"id:\s*(\S+)", head)
                if not sid_m:
                    continue
                sid = sid_m.group(1).strip().strip("'\"")
                surf: dict[str, Any] = {"id": sid}
                pm = re.search(r"^[ \t]+playwright:\s*(\S+)", block, re.MULTILINE)
                if pm:
                    surf["playwright"] = pm.group(1).strip().strip("'\"")
                om = re.search(r"^[ \t]+order:\s*(\d+)", block, re.MULTILINE)
                if om:
                    surf["order"] = int(om.group(1))
                path_m = re.search(r"^[ \t]+path:\s*(\S+)", block, re.MULTILINE)
                if path_m:
                    surf["path"] = path_m.group(1).strip().strip("'\"")
                scens: list[dict[str, Any]] = []
                if re.search(r"scenarios:", block):
                    for rid in re.findall(
                        r"^[ \t]+-\s+id:\s*(\S+)",
                        block,
                        re.MULTILINE,
                    ):
                        rid = rid.strip().strip("'\"")
                        scens.append({"id": rid, "name": rid, "steps": ["open"]})
                    if not scens:
                        scens = [{"id": "smoke", "name": "smoke", "steps": ["open"]}]
                    surf["scenarios"] = scens
                if "scenarios" not in surf:
                    surf["scenarios"] = [
                        {"id": "smoke", "name": "smoke", "steps": ["open"]}
                    ]
                if "playwright" not in surf:
                    surf["playwright"] = f"e2e/{sid}.spec.ts"
                surfaces.append(surf)
        if surfaces:
            we["surfaces"] = surfaces
        elif re.search(r"^[ \t]+surfaces:\s*\[\s*\]", section, re.MULTILINE):
            we["surfaces"] = []
        if we:
            out["web_e2e"] = we
        for key in ("comet_doc", "playwright_config", "e2e_dir", "base_url"):
            key_m = re.search(rf"^[ \t]+{key}:\s*(\S+)", section, re.MULTILINE)
            if key_m:
                we[key] = key_m.group(1).strip().strip("'\"")

    # traits: web / web3 / client_secrets (true|false|auto)
    tm = re.search(
        r"^traits:\s*\n(.*?)(?=^[a-zA-Z_][\w-]*:|\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    if tm:
        traits: dict[str, Any] = {}
        section = tm.group(1)
        for key in ("web", "web3", "client_secrets"):
            key_m = re.search(rf"^[ \t]+{key}:\s*(\S+)", section, re.MULTILINE)
            if key_m:
                raw = key_m.group(1).strip().strip("'\"")
                if raw.lower() in ("true", "yes", "1", "on"):
                    traits[key] = True
                elif raw.lower() in ("false", "no", "0", "off"):
                    traits[key] = False
                else:
                    traits[key] = raw  # auto or free-form
        if traits:
            out["traits"] = traits
    # property_tests: first block only (stdlib). PyYAML is not installed in .venv.
    ptm = re.search(
        r"^property_tests:\s*\n(.*?)(?=^[a-zA-Z_][\w-]*:|\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    if ptm:
        section = ptm.group(1)
        pt_block: dict[str, Any] = {}
        en = re.search(r"^[ \t]+enabled:\s*(\S+)", section, re.MULTILINE)
        if en:
            raw = en.group(1).strip().strip("'\"")
            pt_block["enabled"] = raw.lower() in ("true", "yes", "1")
        mods = re.findall(r"^[ \t]+-[ \t]+(\S+)\s*$", section, re.MULTILINE)
        if mods:
            pt_block["modules"] = [m.strip().strip("'\"") for m in mods]
        if pt_block:
            out["property_tests"] = pt_block

    wt = _parse_worktree_section(text)
    if wt:
        out["worktree"] = wt
    return out


def _parse_str_list(section: str, key: str) -> list[str] | None:
    inline = re.search(rf"^[ \t]+{key}:\s*\[([^\]]*)\]", section, re.MULTILINE)
    if inline:
        return [p.strip().strip("'\"") for p in inline.group(1).split(",") if p.strip()]
    block = re.search(
        rf"^[ \t]+{key}:\s*(?:#.*)?\n((?:[ \t]+-[ \t]+.+\n?)+)",
        section,
        re.MULTILINE,
    )
    if block:
        return [
            re.sub(r"\s+#.*$", "", m).strip().strip("'\"")
            for m in re.findall(r"^[ \t]+-[ \t]+(.+)$", block.group(1), re.MULTILINE)
        ]
    return None


def _parse_worktree_section(text: str) -> dict[str, Any]:
    wm = re.search(
        r"^worktree:\s*\n(.*?)(?=^[a-zA-Z_][\w-]*:|\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    if not wm:
        return {}
    section = wm.group(1)
    wt: dict[str, Any] = {}
    bd = re.search(r"^[ \t]+base_dir:\s*([^\n#]+)", section, re.MULTILINE)
    if bd:
        wt["base_dir"] = bd.group(1).strip().strip("'\"")
    ps = re.search(r"^[ \t]+port_stride:\s*(\d+)", section, re.MULTILINE)
    if ps:
        wt["port_stride"] = int(ps.group(1))
    for key in ("copy_files", "symlink_dirs", "setup_cmd"):
        vals = _parse_str_list(section, key)
        if vals is not None:
            wt[key] = vals
    pm_inline = re.search(r"^[ \t]+ports:\s*\{([^}]*)\}", section, re.MULTILINE)
    if pm_inline:
        ports: dict[str, int] = {}
        for item in pm_inline.group(1).split(","):
            if ":" in item:
                k, v = item.split(":", 1)
                if k.strip() and v.strip().isdigit():
                    ports[k.strip().strip("'\"")] = int(v.strip())
        wt["ports"] = ports
    else:
        pm_block = re.search(
            r"^[ \t]+ports:\s*(?:#.*)?\n((?:[ \t]+[A-Za-z_][A-Za-z0-9_]*:\s*\d+.*\n?)+)",
            section,
            re.MULTILINE,
        )
        if pm_block:
            ports = {}
            for km in re.finditer(r"^[ \t]+([A-Za-z_][A-Za-z0-9_]*):\s*(\d+)", pm_block.group(1), re.MULTILINE):
                ports[km.group(1)] = int(km.group(2))
            wt["ports"] = ports
    return wt


def load_product_path_prefixes(product_root: Path) -> list[str]:
    data = load_plugin(product_root)
    raw = data.get("product_path_prefixes") or []
    if not isinstance(raw, list):
        return []
    return [str(p).strip() for p in raw if str(p).strip()]


def path_matches_product_prefixes(path: str, prefixes: list[str]) -> bool:
    path = path.lstrip("./")
    for pref in prefixes:
        p = pref.rstrip("/")
        if path == p or path.startswith((p + "/", pref)):
            return True
    return False
