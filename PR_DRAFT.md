# PR Draft: First-class git worktree support

**Range:** `origin/main...HEAD`

**Spec:** `.agents/specs/2026-12-12-git-worktree-isolation.md`
**Plan:** `.agents/specs/2026-12-12-git-worktree-isolation-plan.md`
**Tickets:** `.agents/specs/2026-12-12-git-worktree-isolation/tickets`
**Door:** two-way
**Feature flag:** not-applicable (opt-in CLI/script tooling)

## What Problem This Solves

Running parallel AI coding agents (or coding manually while an agent edits) in one git checkout causes file, index, build, and branch collisions. Existing harness scripts also had linked-worktree bugs (`check_hardcodes.py`, `product_venv.py`, `check_comment_audit.py`).

## Why This Change Was Made

Provides a deterministic, stack-agnostic `scripts/worktree.py` lifecycle CLI and fixes linked-worktree compatibility across `product_venv.py`, `check_hardcodes.py`, `check_comment_audit.py`, `run_tickets.py`, and `start_feature.py`.

## User Impact

- Operators can run `python3 scripts/worktree.py add <slug>` or `python3 scripts/start_feature.py --slug <slug> --worktree` for isolated worktrees with hydrated `.env`, fresh `pipeline.json`, and unique `WORKTREE_SLOT` / `WORKTREE_PORT_OFFSET`.
- `product_venv.py` automatically falls back to the main checkout's `.venv` in linked worktrees.

## Evidence

- `.venv/bin/pytest -q tests/test_worktree.py tests/test_product_venv.py tests/test_type_ignores.py tests/test_stack_runners.py tests/test_qa_campaign_group_b.py` → `48 passed`
- `.venv/bin/mypy scripts/worktree.py scripts/product_venv.py scripts/check_hardcodes.py scripts/run_tickets.py scripts/start_feature.py scripts/product_plugin.py scripts/check_comment_audit.py` → `Success: no issues found in 7 source files`
- `.venv/bin/ruff check scripts/worktree.py scripts/product_venv.py scripts/run_tickets.py scripts/start_feature.py scripts/check_comment_audit.py tests/test_worktree.py` → `All checks passed!`

## Smallest visual change

The smallest CLI slice: `python3 scripts/worktree.py add auth` creates an isolated sibling worktree with `.env`, fresh `pipeline.json`, and `WORKTREE_SLOT=1`.

## Before/after

- **Before:** `check_hardcodes.py` failed to recognize linked worktrees (`.git` file), `product_venv.py` missed the main `.venv`, and `run_tickets.py` lacked slot/port isolation.
- **After:** `scripts/worktree.py` manages the full worktree lifecycle (`add`/`list`/`env`/`merge`/`remove`/`prune`/`bootstrap`), and `product_venv.py` + `check_hardcodes.py` + `check_comment_audit.py` work seamlessly inside linked worktrees.

## Merge Danger

**Door:** two-way
**Blast Radius:** Low. Additive opt-in CLI and targeted compatibility fixes; rollback by reverting the PR.

## Threat notes

**Tags:** secrets, injection, path-traversal

- **Assets:** `.env` / `.env.local` copied to worktrees, `.agents/state/worktree.json`, `.git/info/exclude`.
- **Abuse cases:** Path traversal in `copy_files` / `symlink_dirs` is blocked by `_safe_rel_path`; `subprocess.run` never uses `shell=True`.
- **Boundaries:** No network listeners or background daemons added.

## Traceability

| AC | Test / command |
|----|----------------|
| AC-1 | `tests/test_product_venv.py`, `tests/test_worktree.py::test_run_tickets_worktree_reuse_and_hardcodes_root` |
| AC-2 | `tests/test_worktree.py` (`add`, `list --stale`, `env`, `merge`, `remove`, `prune`) |
| AC-3 | `tests/test_worktree.py::test_product_plugin_parses_worktree_without_pyyaml` |
| AC-4 | `tests/test_worktree.py::test_start_feature_with_worktree`, `tests/test_worktree.py::test_run_tickets_worktree_reuse_and_hardcodes_root` |
| AC-5 | `scripts/check_harness_manifest.py`, `scripts/check_stale_agent_config.py`, `scripts/verify_skills.py` |

## Red-proof

```text
red_cmd: git show origin/main:scripts/worktree.py
green_cmd: .venv/bin/pytest -q tests/test_worktree.py tests/test_product_venv.py
```

Red fails on `origin/main` because `scripts/worktree.py` does not exist; green passes all worktree and `product_venv` tests.

## Evidence pack

- `hard_gates`: `python3 scripts/hard_gates.py --diff origin/main...HEAD`
- `validate`: `python3 scripts/validate.py full`
- `smoke`: `python3 scripts/product_smoke.py --root .`
- `pytest`: `tests/test_worktree.py` + `tests/test_product_venv.py` + `tests/test_type_ignores.py`
- `mypy`: `Success: no issues found in 7 source files`

## Things that look bad but are actually fine

1. `scripts/worktree.py` copies `.env`/`.env.local` only when untracked in git and never overwrites existing files.
2. `scripts/product_venv.py` uses `.absolute()` rather than `.resolve()` so Unix `.venv/bin/python` symlinks keep their venv `site-packages`.
3. `skills/sweep/SKILL.md` runs `worktree.py list --stale` in evidence-only mode without deleting worktrees automatically.
