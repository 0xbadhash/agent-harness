# Git worktrees in `agent-harness`

Use `scripts/worktree.py` when running multiple AI coding agents in parallel (or coding yourself while an agent edits) so each task gets its own directory, branch, and isolated `.agents/state/pipeline.json`.

## Quick workflow

```bash
# 1. Create an isolated worktree (sibling ../<repo>-worktrees/<slug> on feat/<slug>)
python3 scripts/worktree.py add auth

# Or scaffold PR_DRAFT.md + spec stub directly inside a new worktree:
python3 scripts/start_feature.py --slug auth --write-spec-stub --worktree

# 2. Load isolated port/slot env vars if running servers/tests in parallel
eval "$(python3 scripts/worktree.py env auth)"

# 3. Inspect active & stale worktrees
python3 scripts/worktree.py list
python3 scripts/worktree.py list --stale

# 4. Merge a clean worktree back into main and clean up
python3 scripts/worktree.py merge auth

# Or remove without merging (refuses dirty/unmerged unless --force)
python3 scripts/worktree.py remove auth --delete-branch
python3 scripts/worktree.py prune
```

## How the three worktree gotchas are handled

1. **One branch per worktree:** `worktree.py add` fails closed if the branch is already checked out elsewhere or already exists locally (use `--reuse` / `--reuse-branch` explicitly).
2. **Ignored/untracked files & FSM state:**
   - Copies untracked `.env` / `.env.local` (configurable via `worktree.copy_files` in `.agents/product_plugin.yaml`).
   - Hydrates a **fresh** `.agents/state/pipeline.json` (`phase: init`) so parallel agents never clobber the main checkout's FSM phase.
   - `scripts/product_venv.py` automatically falls back to the main checkout's `.venv` when a linked worktree has no local `.venv`.
   - Nested worktrees (such as `.agents/worktrees/`) are auto-added to `.git/info/exclude`.
3. **Shared runtime resources:** Each linked worktree is assigned a deterministic `WORKTREE_SLOT` (`1, 2, ...`) and `WORKTREE_PORT_OFFSET` (`slot * port_stride`), plus any configured `worktree.ports` shifted by that offset.

## Optional `product_plugin.yaml` config

```yaml
worktree:
  base_dir: ""              # default: ../<repo>-worktrees
  copy_files: [.env, .env.local]
  symlink_dirs: []          # opt-in, e.g. [node_modules]
  setup_cmd: []             # optional argv run in new worktree
  port_stride: 100
  ports:
    PORT: 3000
    API_PORT: 8000
```
