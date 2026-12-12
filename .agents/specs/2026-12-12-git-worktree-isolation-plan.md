# Plan — First-class git worktree support

**Spec:** `.agents/specs/2026-12-12-git-worktree-isolation.md`
**Goal:** Deterministic git worktree lifecycle CLI, linked-worktree compatibility fixes, and runner integration.

## Data model

| Term | Fields | Source |
|------|--------|--------|
| Spec | `status`, `priority`, `plan`, `tickets` | `.agents/specs/` |
| Ticket | `id`, `deps`, `status`, `estimate` | `.agents/specs/<slug>/tickets/` |

**Deletion policy:** `remove_worktree` refuses to remove `main`, dirty worktrees, or branches with unmerged commits unless `--force` is passed.

## Architecture

1. `scripts/worktree.py` resolves `main_root` via `git rev-parse --git-common-dir`, allocates the lowest free `slot >= 1`, hydrates `.agents/state/pipeline.json` (`phase: init`) and untracked `copy_files`, and auto-excludes nested worktrees in `.git/info/exclude`.
2. `scripts/product_venv.py` falls back to `_main_worktree_root()` when no local `.venv` exists.
3. `remove_worktree` refuses to remove `main`, dirty worktrees, or branches with unmerged commits unless `--force` is passed; `merge_worktree` aborts cleanly on conflict.

## Implementation sequence

1. Fix `check_hardcodes.py`, `check_comment_audit.py`, and `product_venv.py`.
2. Add `worktree:` schema to `product_plugin.example.yaml` and `scripts/product_plugin.py`.
3. Implement `scripts/worktree.py` and wire `scripts/run_tickets.py` and `scripts/start_feature.py`.
4. Update docs, skills, `install_into_product.sh`, `harness.manifest.yaml`, and add `tests/test_worktree.py`.

## Risks / rollback

- Additive opt-in tooling; rollback by reverting the feature PR.
