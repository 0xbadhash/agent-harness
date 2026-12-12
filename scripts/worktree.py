#!/usr/bin/env python3
"""First-class git worktree lifecycle manager for agent-harness.

Addresses the three core worktree gotchas for parallel AI coding agents:
1. One branch per worktree: fail-closed branch/path checks + --reuse / --reuse-branch.
2. Ignored/untracked files & FSM state: copies untracked files (e.g. .env),
   hydrates isolated .agents/state/pipeline.json, and auto-excludes nested paths.
3. Shared runtime resources: deterministic slot & port-offset allocation
   (WORKTREE_SLOT, WORKTREE_PORT_OFFSET, and configured ports) in worktree.json.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from product_plugin import load_plugin  # noqa: E402

DEFAULT_COPY_FILES: tuple[str, ...] = (".env", ".env.local")
DEFAULT_PORT_STRIDE = 100
WORKTREE_META_REL = Path(".agents") / "state" / "worktree.json"
PIPELINE_STATE_REL = Path(".agents") / "state" / "pipeline.json"


class WorktreeError(RuntimeError):
    """Raised when a git worktree operation cannot proceed safely."""


@dataclass(frozen=True)
class WorktreeEntry:
    path: Path
    head: str
    branch: str | None
    bare: bool
    detached: bool
    locked: bool
    prunable: bool
    is_main: bool


@dataclass(frozen=True)
class WorktreeStatus:
    path: Path
    head: str
    branch: str | None
    bare: bool
    detached: bool
    locked: bool
    prunable: bool
    is_main: bool
    dirty: bool
    dirty_count: int
    ahead: int | None
    behind: int | None
    merged: bool | None
    slot: int | None
    stale: bool


@dataclass(frozen=True)
class WorktreeConfig:
    base_dir: str = ""
    copy_files: tuple[str, ...] = DEFAULT_COPY_FILES
    symlink_dirs: tuple[str, ...] = ()
    setup_cmd: tuple[str, ...] = ()
    port_stride: int = DEFAULT_PORT_STRIDE
    ports: dict[str, int] | None = None


@dataclass(frozen=True)
class CreateResult:
    path: Path
    branch: str
    base: str
    main_root: Path
    slot: int
    port_offset: int
    env: dict[str, str]
    copied: tuple[str, ...]
    symlinked: tuple[str, ...]
    harness_hydrated: tuple[str, ...]
    reused: bool


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _slugify(raw: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", raw.strip().lower()).strip("-")
    if not slug:
        raise WorktreeError(f"invalid worktree slug: {raw!r}")
    return slug


def _safe_rel_path(base: Path, rel: str) -> Path:
    cand = Path(rel)
    if cand.is_absolute():
        raise WorktreeError(f"relative path required, got absolute: {rel}")
    resolved = (base / cand).resolve()
    base_res = base.resolve()
    if resolved == base_res or base_res not in resolved.parents:
        raise WorktreeError(f"path escapes root: {rel}")
    return resolved


def _common_git_dir(root: Path) -> Path:
    proc = _git(root, "rev-parse", "--git-common-dir")
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout or "not a git repository").strip()
        raise WorktreeError(msg)
    raw = (proc.stdout or "").strip()
    p = Path(raw)
    return (root / p).resolve() if not p.is_absolute() else p.resolve()


def resolve_main_root(root: Path) -> Path:
    """Return the main checkout root, even when invoked from a linked worktree."""
    root = Path(root).expanduser().resolve()
    common_dir = _common_git_dir(root)
    if common_dir.name != ".git":
        raise WorktreeError(f"bare or non-standard git common dir not supported: {common_dir}")
    return common_dir.parent


def load_worktree_config(main_root: Path) -> WorktreeConfig:
    data = load_plugin(main_root)
    raw = data.get("worktree")
    if not isinstance(raw, dict):
        return WorktreeConfig(ports={})
    base_dir = str(raw.get("base_dir") or "").strip()
    copy_raw = raw.get("copy_files")
    copy_files = (
        tuple(str(x) for x in copy_raw if str(x).strip())
        if isinstance(copy_raw, list)
        else DEFAULT_COPY_FILES
    )
    sym_raw = raw.get("symlink_dirs")
    symlink_dirs = (
        tuple(str(x) for x in sym_raw if str(x).strip())
        if isinstance(sym_raw, list)
        else ()
    )
    setup_raw = raw.get("setup_cmd")
    setup_cmd = (
        tuple(str(x) for x in setup_raw if str(x).strip())
        if isinstance(setup_raw, list)
        else ()
    )
    stride_raw = raw.get("port_stride", DEFAULT_PORT_STRIDE)
    port_stride = int(stride_raw) if isinstance(stride_raw, int) and stride_raw > 0 else DEFAULT_PORT_STRIDE
    ports_raw = raw.get("ports")
    ports: dict[str, int] = {}
    if isinstance(ports_raw, dict):
        for k, v in ports_raw.items():
            if isinstance(k, str) and isinstance(v, int):
                ports[k] = v
    return WorktreeConfig(
        base_dir=base_dir,
        copy_files=copy_files,
        symlink_dirs=symlink_dirs,
        setup_cmd=setup_cmd,
        port_stride=port_stride,
        ports=ports,
    )


def list_worktrees(root: Path) -> list[WorktreeEntry]:
    """Parse ``git worktree list --porcelain`` into structured entries."""
    main_root = resolve_main_root(root)
    proc = _git(main_root, "worktree", "list", "--porcelain")
    if proc.returncode != 0:
        raise WorktreeError((proc.stderr or "git worktree list failed").strip())

    entries: list[WorktreeEntry] = []
    block: dict[str, Any] = {}

    def _flush() -> None:
        if "worktree" not in block:
            return
        wt_path = Path(block["worktree"])
        is_main = wt_path.resolve() == main_root.resolve()
        entries.append(
            WorktreeEntry(
                path=wt_path,
                head=str(block.get("HEAD") or ""),
                branch=block.get("branch"),
                bare=bool(block.get("bare")),
                detached=bool(block.get("detached")),
                locked=bool(block.get("locked")),
                prunable=bool(block.get("prunable")),
                is_main=is_main,
            )
        )

    for line in proc.stdout.splitlines():
        if not line.strip():
            _flush()
            block = {}
            continue
        if line.startswith("worktree "):
            block["worktree"] = line[len("worktree ") :]
        elif line.startswith("HEAD "):
            block["HEAD"] = line[len("HEAD ") :]
        elif line.startswith("branch "):
            ref = line[len("branch ") :]
            block["branch"] = ref[len("refs/heads/") :] if ref.startswith("refs/heads/") else ref
        elif line == "bare":
            block["bare"] = True
        elif line == "detached":
            block["detached"] = True
        elif line == "locked" or line.startswith("locked "):
            block["locked"] = True
        elif line == "prunable" or line.startswith("prunable "):
            block["prunable"] = True
    _flush()
    return entries


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _read_meta(wt_path: Path) -> dict[str, Any]:
    meta = wt_path / WORKTREE_META_REL
    if not meta.is_file():
        return {}
    try:
        data = json.loads(meta.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _allocate_slot(entries: Sequence[WorktreeEntry], target_path: Path) -> int:
    existing_meta = _read_meta(target_path)
    existing_slot = existing_meta.get("slot")
    if isinstance(existing_slot, int) and existing_slot >= 1:
        return existing_slot
    used: set[int] = set()
    for entry in entries:
        if entry.is_main:
            continue
        slot = _read_meta(entry.path).get("slot")
        if isinstance(slot, int) and slot >= 1:
            used.add(slot)
    candidate = 1
    while candidate in used:
        candidate += 1
    return candidate


def _build_env_map(
    name: str,
    branch: str,
    main_root: Path,
    wt_path: Path,
    slot: int,
    cfg: WorktreeConfig,
) -> dict[str, str]:
    offset = slot * cfg.port_stride
    env: dict[str, str] = {
        "WORKTREE_SLOT": str(slot),
        "WORKTREE_PORT_OFFSET": str(offset),
        "WORKTREE_NAME": name,
        "WORKTREE_BRANCH": branch,
        "WORKTREE_MAIN_ROOT": str(main_root),
        "WORKTREE_PATH": str(wt_path),
    }
    for key, base_port in (cfg.ports or {}).items():
        env[key] = str(base_port + offset)
    return env


def _ensure_local_exclude(main_root: Path, wt_path: Path) -> None:
    main_res = main_root.resolve()
    wt_res = wt_path.resolve()
    if main_res not in wt_res.parents:
        return
    rel = wt_res.relative_to(main_res).as_posix()
    pattern = ".agents/worktrees/" if rel.startswith(".agents/worktrees/") else f"{rel}/"
    exclude = _common_git_dir(main_root) / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    existing = exclude.read_text(encoding="utf-8") if exclude.is_file() else ""
    lines = [ln.strip() for ln in existing.splitlines()]
    if pattern in lines or pattern.rstrip("/") in lines:
        return
    prefix = "" if not existing or existing.endswith("\n") else "\n"
    with exclude.open("a", encoding="utf-8") as handle:
        handle.write(f"{prefix}{pattern}\n")


def _is_git_tracked(main_root: Path, rel: str) -> bool:
    return _git(main_root, "ls-files", "--error-unmatch", rel).returncode == 0


def _hydrate_harness_state(main_root: Path, wt_path: Path) -> tuple[str, ...]:
    hydrated: list[str] = []
    for sub in ("state", "artifacts", "traces"):
        (wt_path / ".agents" / sub).mkdir(parents=True, exist_ok=True)
    pipeline = wt_path / PIPELINE_STATE_REL
    if not pipeline.exists():
        _atomic_write_json(
            pipeline,
            {
                "phase": "init",
                "score": None,
                "task": None,
                "remediation": [],
                "spec_id": None,
                "card_id": None,
                "waiver": None,
            },
        )
        hydrated.append(PIPELINE_STATE_REL.as_posix())
    src_plugin = main_root / ".agents" / "product_plugin.yaml"
    dst_plugin = wt_path / ".agents" / "product_plugin.yaml"
    if src_plugin.is_file() and not dst_plugin.exists():
        shutil.copy2(src_plugin, dst_plugin)
        hydrated.append(".agents/product_plugin.yaml")
    for folder in ("skills", "policy"):
        src_dir = main_root / ".agents" / folder
        dst_dir = wt_path / ".agents" / folder
        if src_dir.is_dir() and not dst_dir.exists():
            shutil.copytree(
                src_dir,
                dst_dir,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
            hydrated.append(f".agents/{folder}")
    return tuple(hydrated)


def bootstrap_worktree(
    main_root: Path,
    wt_path: Path,
    *,
    cfg: WorktreeConfig,
    slot: int,
    name: str,
    branch: str,
    base: str,
    extra_copy: Sequence[str] = (),
    extra_symlink: Sequence[str] = (),
    run_setup: bool = True,
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...], dict[str, str]]:
    harness_hydrated = _hydrate_harness_state(main_root, wt_path)
    copied: list[str] = []
    for rel in (*cfg.copy_files, *extra_copy):
        src = _safe_rel_path(main_root, rel)
        dst = _safe_rel_path(wt_path, rel)
        if not src.is_file() or dst.exists() or _is_git_tracked(main_root, rel):
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied.append(rel)

    symlinked: list[str] = []
    for rel in (*cfg.symlink_dirs, *extra_symlink):
        src = _safe_rel_path(main_root, rel)
        dst = _safe_rel_path(wt_path, rel)
        if not src.exists() or dst.exists() or dst.is_symlink() or _is_git_tracked(main_root, rel):
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.symlink_to(src)
        symlinked.append(rel)

    env_map = _build_env_map(name, branch, main_root, wt_path, slot, cfg)
    _atomic_write_json(
        wt_path / WORKTREE_META_REL,
        {
            "name": name,
            "branch": branch,
            "base": base,
            "main_root": str(main_root),
            "slot": slot,
            "port_offset": int(env_map["WORKTREE_PORT_OFFSET"]),
            "env": env_map,
            "created_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
    )

    if run_setup and cfg.setup_cmd:
        merged_env = {**os.environ, **env_map}
        proc = subprocess.run(
            list(cfg.setup_cmd),
            cwd=str(wt_path),
            env=merged_env,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "setup_cmd failed").strip()[:300]
            raise WorktreeError(f"setup_cmd failed ({proc.returncode}): {detail}")

    return tuple(copied), tuple(symlinked), harness_hydrated, env_map


def create_worktree(
    root: Path,
    slug: str,
    *,
    branch: str | None = None,
    base: str = "HEAD",
    path: Path | None = None,
    reuse: bool = False,
    reuse_branch: bool = False,
    extra_copy: Sequence[str] = (),
    extra_symlink: Sequence[str] = (),
    run_setup: bool = True,
) -> CreateResult:
    main_root = resolve_main_root(root)
    cfg = load_worktree_config(main_root)
    clean_slug = _slugify(slug)
    branch_name = (branch or f"feat/{clean_slug}").strip()
    if path is not None:
        wt_path = Path(path).expanduser().resolve()
    elif cfg.base_dir:
        base_parent = Path(cfg.base_dir)
        wt_path = (
            (base_parent / clean_slug).resolve()
            if base_parent.is_absolute()
            else (main_root / base_parent / clean_slug).resolve()
        )
    else:
        wt_path = (main_root.parent / f"{main_root.name}-worktrees" / clean_slug).resolve()

    entries = list_worktrees(main_root)
    if any(
        e.prunable and (e.path.resolve() == wt_path or e.branch == branch_name)
        for e in entries
    ):
        _git(main_root, "worktree", "prune")
        entries = list_worktrees(main_root)

    for entry in entries:
        if entry.branch == branch_name:
            if reuse and entry.path.resolve() == wt_path and wt_path.exists():
                slot = _allocate_slot(entries, wt_path)
                copied, symlinked, hydrated, env_map = bootstrap_worktree(
                    main_root,
                    wt_path,
                    cfg=cfg,
                    slot=slot,
                    name=clean_slug,
                    branch=branch_name,
                    base=base,
                    extra_copy=extra_copy,
                    extra_symlink=extra_symlink,
                    run_setup=run_setup,
                )
                return CreateResult(
                    path=wt_path,
                    branch=branch_name,
                    base=base,
                    main_root=main_root,
                    slot=slot,
                    port_offset=int(env_map["WORKTREE_PORT_OFFSET"]),
                    env=env_map,
                    copied=copied,
                    symlinked=symlinked,
                    harness_hydrated=hydrated,
                    reused=True,
                )
            raise WorktreeError(
                f"branch '{branch_name}' is already checked out at {entry.path} "
                "(git allows one worktree per branch)"
            )

    if wt_path.exists():
        registered = any(e.path.resolve() == wt_path for e in entries)
        if reuse and registered:
            slot = _allocate_slot(entries, wt_path)
            copied, symlinked, hydrated, env_map = bootstrap_worktree(
                main_root,
                wt_path,
                cfg=cfg,
                slot=slot,
                name=clean_slug,
                branch=branch_name,
                base=base,
                extra_copy=extra_copy,
                extra_symlink=extra_symlink,
                run_setup=run_setup,
            )
            return CreateResult(
                path=wt_path,
                branch=branch_name,
                base=base,
                main_root=main_root,
                slot=slot,
                port_offset=int(env_map["WORKTREE_PORT_OFFSET"]),
                env=env_map,
                copied=copied,
                symlinked=symlinked,
                harness_hydrated=hydrated,
                reused=True,
            )
        raise WorktreeError(f"path already exists: {wt_path}")

    wt_path.parent.mkdir(parents=True, exist_ok=True)
    branch_exists = _git(main_root, "show-ref", "--verify", "--quiet", f"refs/heads/{branch_name}").returncode == 0
    if branch_exists:
        if not reuse_branch:
            raise WorktreeError(
                f"branch '{branch_name}' already exists; pass --reuse-branch to attach it or choose another --branch"
            )
        add_args = ["worktree", "add", str(wt_path), branch_name]
    else:
        add_args = ["worktree", "add", "-b", branch_name, str(wt_path), base]

    add_proc = _git(main_root, *add_args)
    if add_proc.returncode != 0:
        raise WorktreeError((add_proc.stderr or add_proc.stdout or "git worktree add failed").strip()[:300])

    _ensure_local_exclude(main_root, wt_path)
    slot = _allocate_slot(entries, wt_path)
    copied, symlinked, hydrated, env_map = bootstrap_worktree(
        main_root,
        wt_path,
        cfg=cfg,
        slot=slot,
        name=clean_slug,
        branch=branch_name,
        base=base,
        extra_copy=extra_copy,
        extra_symlink=extra_symlink,
        run_setup=run_setup,
    )
    return CreateResult(
        path=wt_path,
        branch=branch_name,
        base=base,
        main_root=main_root,
        slot=slot,
        port_offset=int(env_map["WORKTREE_PORT_OFFSET"]),
        env=env_map,
        copied=copied,
        symlinked=symlinked,
        harness_hydrated=hydrated,
        reused=False,
    )


def _dirty_status(wt_path: Path) -> tuple[bool, int]:
    if not wt_path.is_dir():
        return False, 0
    proc = _git(wt_path, "status", "--porcelain")
    if proc.returncode != 0:
        return False, 0
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    return bool(lines), len(lines)


def _ahead_behind(main_root: Path, wt_ref: str, base_ref: str) -> tuple[int | None, int | None]:
    proc = _git(main_root, "rev-list", "--left-right", "--count", f"{base_ref}...{wt_ref}")
    if proc.returncode != 0:
        return None, None
    parts = proc.stdout.strip().split()
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        return None, None
    return int(parts[1]), int(parts[0])


def inspect_worktrees(
    root: Path,
    *,
    base: str | None = None,
    stale_only: bool = False,
) -> list[WorktreeStatus]:
    main_root = resolve_main_root(root)
    entries = list_worktrees(main_root)
    base_ref = base or "HEAD"
    statuses: list[WorktreeStatus] = []
    for entry in entries:
        dirty, dirty_count = _dirty_status(entry.path)
        ahead: int | None = None
        behind: int | None = None
        merged: bool | None = None
        if not entry.is_main and entry.branch:
            ahead, behind = _ahead_behind(main_root, entry.branch, base_ref)
            mb = _git(main_root, "merge-base", "--is-ancestor", entry.branch, base_ref)
            merged = mb.returncode == 0
        slot_val = _read_meta(entry.path).get("slot")
        slot = slot_val if isinstance(slot_val, int) else None
        stale = (not entry.is_main) and (entry.prunable or (merged is True and not dirty))
        if stale_only and not stale:
            continue
        statuses.append(
            WorktreeStatus(
                path=entry.path,
                head=entry.head,
                branch=entry.branch,
                bare=entry.bare,
                detached=entry.detached,
                locked=entry.locked,
                prunable=entry.prunable,
                is_main=entry.is_main,
                dirty=dirty,
                dirty_count=dirty_count,
                ahead=ahead,
                behind=behind,
                merged=merged,
                slot=slot,
                stale=stale,
            )
        )
    return statuses


def resolve_target(root: Path, target: str, *, allow_main: bool = False) -> WorktreeEntry:
    entries = list_worktrees(root)
    cand_path: Path | None = None
    try:
        cand_path = Path(target).expanduser().resolve()
    except OSError:
        cand_path = None

    matches: list[WorktreeEntry] = []
    for entry in entries:
        if not allow_main and entry.is_main:
            continue
        meta_name = str(_read_meta(entry.path).get("name") or "")
        if (
            (cand_path is not None and entry.path.resolve() == cand_path)
            or entry.path.name == target
            or meta_name == target
            or (entry.branch is not None and (entry.branch == target or entry.branch == f"feat/{target}"))
        ):
            matches.append(entry)

    if not matches:
        raise WorktreeError(f"worktree not found: {target}")
    if len(matches) > 1:
        names = ", ".join(str(m.path) for m in matches)
        raise WorktreeError(f"ambiguous worktree target '{target}': {names}")
    return matches[0]


def read_worktree_env(root: Path, target: str | None = None) -> dict[str, str]:
    if target:
        entry = resolve_target(root, target, allow_main=True)
        wt_path = entry.path
    else:
        wt_path = Path(root).expanduser().resolve()
    meta = _read_meta(wt_path)
    raw_env = meta.get("env")
    if not isinstance(raw_env, dict):
        return {}
    return {str(k): str(v) for k, v in raw_env.items()}


def remove_worktree(
    root: Path,
    target: str,
    *,
    delete_branch: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    main_root = resolve_main_root(root)
    entry = resolve_target(main_root, target, allow_main=False)
    if not force:
        dirty, dirty_count = _dirty_status(entry.path)
        if dirty:
            raise WorktreeError(
                f"worktree {entry.path} has {dirty_count} uncommitted change(s); commit/stash or pass --force"
            )
        if entry.branch and entry.path.is_dir():
            ahead, _ = _ahead_behind(main_root, entry.branch, "HEAD")
            if ahead is not None and ahead > 0:
                raise WorktreeError(
                    f"branch '{entry.branch}' has {ahead} unmerged commit(s) ahead of main; merge or pass --force"
                )

    args = ["worktree", "remove"]
    if force:
        args.append("--force")
    args.append(str(entry.path))
    proc = _git(main_root, *args)
    if proc.returncode != 0:
        raise WorktreeError((proc.stderr or proc.stdout or "git worktree remove failed").strip()[:300])

    branch_deleted = False
    if delete_branch and entry.branch:
        b_flag = "-D" if force else "-d"
        b_proc = _git(main_root, "branch", b_flag, entry.branch)
        if b_proc.returncode != 0:
            raise WorktreeError((b_proc.stderr or "git branch delete failed").strip()[:300])
        branch_deleted = True

    return {
        "removed": str(entry.path),
        "branch": entry.branch,
        "branch_deleted": branch_deleted,
    }


def merge_worktree(
    root: Path,
    target: str,
    *,
    into: str | None = None,
    ff_only: bool = False,
    no_ff: bool = False,
    keep_worktree: bool = False,
    keep_branch: bool = False,
) -> dict[str, Any]:
    main_root = resolve_main_root(root)
    entry = resolve_target(main_root, target, allow_main=False)
    if not entry.branch or entry.detached:
        raise WorktreeError(f"cannot merge detached worktree: {entry.path}")
    if not entry.path.is_dir():
        raise WorktreeError(f"worktree directory missing on disk: {entry.path}")

    wt_dirty, wt_count = _dirty_status(entry.path)
    if wt_dirty:
        raise WorktreeError(f"target worktree {entry.path} has {wt_count} uncommitted change(s)")
    main_dirty, main_count = _dirty_status(main_root)
    if main_dirty:
        raise WorktreeError(f"main checkout {main_root} has {main_count} uncommitted change(s)")

    cur_proc = _git(main_root, "rev-parse", "--abbrev-ref", "HEAD")
    main_branch = cur_proc.stdout.strip() if cur_proc.returncode == 0 else "HEAD"
    if into and into != main_branch:
        raise WorktreeError(
            f"main checkout is on '{main_branch}', not '{into}'; switch main checkout first"
        )
    if entry.branch == main_branch:
        raise WorktreeError(f"target branch '{entry.branch}' is already checked out in main")

    merge_args = ["merge"]
    if ff_only:
        merge_args.append("--ff-only")
    elif no_ff:
        merge_args.append("--no-ff")
    merge_args.append(entry.branch)

    m_proc = _git(main_root, *merge_args)
    if m_proc.returncode != 0:
        _git(main_root, "merge", "--abort")
        detail = (m_proc.stderr or m_proc.stdout or "merge conflict").strip()[:300]
        raise WorktreeError(
            f"merge of '{entry.branch}' failed and was aborted cleanly: {detail}"
        )

    removed = False
    branch_deleted = False
    if not keep_worktree:
        res = remove_worktree(
            main_root,
            str(entry.path),
            delete_branch=not keep_branch,
            force=False,
        )
        removed = True
        branch_deleted = bool(res.get("branch_deleted"))
    elif not keep_branch:
        b_proc = _git(main_root, "branch", "-d", entry.branch)
        branch_deleted = b_proc.returncode == 0

    return {
        "merged_branch": entry.branch,
        "into": main_branch,
        "worktree_removed": removed,
        "branch_deleted": branch_deleted,
    }


def prune_worktrees(root: Path, *, dry_run: bool = False) -> list[str]:
    main_root = resolve_main_root(root)
    args = ["worktree", "prune", "-v"]
    if dry_run:
        args.append("--dry-run")
    proc = _git(main_root, *args)
    if proc.returncode != 0:
        raise WorktreeError((proc.stderr or "git worktree prune failed").strip()[:300])
    return [ln for ln in (proc.stdout + "\n" + proc.stderr).splitlines() if ln.strip()]


def _print_json(payload: Any) -> None:
    print(json.dumps(payload, indent=2, default=str))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=Path("."))
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add", help="Create and bootstrap an isolated worktree")
    p_add.add_argument("slug")
    p_add.add_argument("--branch", default=None)
    p_add.add_argument("--base", default="HEAD")
    p_add.add_argument("--path", type=Path, default=None)
    p_add.add_argument("--reuse", action="store_true")
    p_add.add_argument("--reuse-branch", action="store_true")
    p_add.add_argument("--copy", action="append", default=[])
    p_add.add_argument("--symlink", action="append", default=[])
    p_add.add_argument("--no-setup", action="store_true")
    p_add.add_argument("--json", action="store_true")

    p_list = sub.add_parser("list", help="List worktrees with dirty/ahead/merged status")
    p_list.add_argument("--base", default=None)
    p_list.add_argument("--stale", action="store_true")
    p_list.add_argument("--json", action="store_true")

    p_env = sub.add_parser("env", help="Print isolated WORKTREE_* and port env vars")
    p_env.add_argument("target", nargs="?", default=None)
    p_env.add_argument("--json", action="store_true")

    p_merge = sub.add_parser("merge", help="Merge a clean linked worktree into main and clean up")
    p_merge.add_argument("target")
    p_merge.add_argument("--into", default=None)
    p_merge.add_argument("--ff-only", action="store_true")
    p_merge.add_argument("--no-ff", action="store_true")
    p_merge.add_argument("--keep-worktree", action="store_true")
    p_merge.add_argument("--keep-branch", action="store_true")
    p_merge.add_argument("--json", action="store_true")

    p_rm = sub.add_parser("remove", help="Safely remove a linked worktree")
    p_rm.add_argument("target")
    p_rm.add_argument("--delete-branch", action="store_true")
    p_rm.add_argument("--force", action="store_true")
    p_rm.add_argument("--json", action="store_true")

    p_prune = sub.add_parser("prune", help="Prune stale git worktree administrative metadata")
    p_prune.add_argument("--dry-run", action="store_true")
    p_prune.add_argument("--json", action="store_true")

    p_boot = sub.add_parser("bootstrap", help="Re-hydrate an existing worktree")
    p_boot.add_argument("target", nargs="?", default=None)
    p_boot.add_argument("--no-setup", action="store_true")
    p_boot.add_argument("--json", action="store_true")

    args = ap.parse_args(argv)
    root = args.root.resolve()

    try:
        if args.cmd == "add":
            res = create_worktree(
                root,
                args.slug,
                branch=args.branch,
                base=args.base,
                path=args.path,
                reuse=args.reuse,
                reuse_branch=args.reuse_branch,
                extra_copy=args.copy,
                extra_symlink=args.symlink,
                run_setup=not args.no_setup,
            )
            if args.json:
                _print_json(asdict(res))
            else:
                tag = "reused" if res.reused else "created"
                print(
                    f"✅ {tag} worktree {res.path} (branch {res.branch}, "
                    f"slot {res.slot}, port_offset +{res.port_offset})"
                )
            return 0

        if args.cmd == "list":
            rows = inspect_worktrees(root, base=args.base, stale_only=args.stale)
            if args.json:
                _print_json([asdict(r) for r in rows])
            else:
                for r in rows:
                    role = "main" if r.is_main else f"slot={r.slot or '?'}"
                    state = "dirty" if r.dirty else "clean"
                    stale_tag = " [stale]" if r.stale else ""
                    print(f"- {r.path} [{r.branch or 'detached'}] ({role}, {state}{stale_tag})")
            return 0

        if args.cmd == "env":
            env_map = read_worktree_env(root, args.target)
            if args.json:
                _print_json(env_map)
            else:
                for k, v in env_map.items():
                    print(f"export {k}={shlex.quote(v)}")
            return 0

        if args.cmd == "merge":
            m_res = merge_worktree(
                root,
                args.target,
                into=args.into,
                ff_only=args.ff_only,
                no_ff=args.no_ff,
                keep_worktree=args.keep_worktree,
                keep_branch=args.keep_branch,
            )
            if args.json:
                _print_json(m_res)
            else:
                print(f"✅ merged {m_res['merged_branch']} into {m_res['into']}")
            return 0

        if args.cmd == "remove":
            r_res = remove_worktree(
                root, args.target, delete_branch=args.delete_branch, force=args.force
            )
            if args.json:
                _print_json(r_res)
            else:
                print(f"✅ removed worktree {r_res['removed']}")
            return 0

        if args.cmd == "prune":
            lines = prune_worktrees(root, dry_run=args.dry_run)
            if args.json:
                _print_json({"pruned": lines})
            else:
                for ln in lines:
                    print(ln)
            return 0

        if args.cmd == "bootstrap":
            main_root = resolve_main_root(root)
            entry = resolve_target(main_root, args.target, allow_main=False) if args.target else resolve_target(main_root, str(root), allow_main=False)
            cfg = load_worktree_config(main_root)
            entries = list_worktrees(main_root)
            slot = _allocate_slot(entries, entry.path)
            copied, symlinked, hydrated, env_map = bootstrap_worktree(
                main_root,
                entry.path,
                cfg=cfg,
                slot=slot,
                name=entry.path.name,
                branch=entry.branch or "HEAD",
                base="HEAD",
                run_setup=not args.no_setup,
            )
            payload = {
                "path": str(entry.path),
                "slot": slot,
                "copied": list(copied),
                "symlinked": list(symlinked),
                "harness_hydrated": list(hydrated),
                "env": env_map,
            }
            if args.json:
                _print_json(payload)
            else:
                print(f"✅ bootstrapped {entry.path} (slot {slot})")
            return 0
    except WorktreeError as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
