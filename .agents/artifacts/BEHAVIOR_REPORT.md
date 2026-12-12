# BEHAVIOR-REPORT

- **Target:** `scripts/worktree.py`, `scripts/start_feature.py --worktree`, `scripts/run_tickets.py`, `scripts/product_venv.py` (source-blind CLI & repo-behavior checks)
- **Date:** 2026-12-12

| Clause | Check | Result |
|--------|-------|--------|
| Worktree lifecycle CLI | `.venv/bin/pytest -q tests/test_worktree.py` (`add`, `list --stale`, `env`, `merge`, `remove`, `prune`, conflict abort) | `pass` (`11 passed`) |
| Venv fallback & symlink | `.venv/bin/pytest -q tests/test_product_venv.py` | `pass` |
| Type & lint gates | `mypy` (7 files) + `ruff check` + `check_type_ignores.py` | `pass` |
