# CROSS-REVIEW

- **Scope:** `feat/git-worktree-isolation` (`scripts/worktree.py` + linked-worktree compatibility fixes + runner/doc/skill wiring)
- **Secrets Scan:** clean
- **Blockers:** 0
- **Majors:** 0
- **Nits:** 0

## Personas
- **Security Guru:** none (`_safe_rel_path` prevents `..` / absolute path escapes; `_is_git_tracked` prevents overwriting tracked files; no `shell=True`).
- **Maintainability Expert:** none (`worktree.py` uses small, typed functions; `product_plugin.py` keeps `_parse_minimal_plugin` under the C901 ratchet).
- **Obsolete / cleanup (scoped):** Tier A = 0.
- **Domain Specialist:** none (`merge_worktree` aborts cleanly on conflict; `remove_worktree` refuses dirty/unmerged worktrees unless `--force`; `product_venv.py` preserves `.absolute()` for Unix `.venv` symlinks).
- **Process Lens:** none (`multi-agent-runtime` remains a non-goal in `harness.manifest.yaml`).

## Things that look bad but are actually fine
1. `scripts/worktree.py` copies `.env`/`.env.local` only when untracked in git and never overwrites existing files.
2. `scripts/product_venv.py` uses `.absolute()` rather than `.resolve()` so Unix `.venv/bin/python` symlinks keep their venv `site-packages`.
3. `skills/sweep/SKILL.md` runs `worktree.py list --stale` in evidence-only mode without deleting worktrees automatically.
