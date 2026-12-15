# CROSS-REVIEW

- **Scope:** `fix/vault-preflight-portable-path` (`scripts/vault_preflight.py`, `tests/test_vault_preflight.py`)
- **Secrets Scan:** clean
- **Blockers:** 0
- **Majors:** 0
- **Nits:** 0

## Personas
- **Security Guru:** none (no `shell=True`, `timeout=15`, no hardcoded host paths or secrets).
- **Maintainability Expert:** none (clean `resolve_wiki_query_cli()` helper with `cli_path` injection for testing).
- **Obsolete / cleanup (scoped):** Tier A = 0.
- **Domain Specialist:** none (preserves warn-and-continue semantics when `wiki_query_cli.py` is absent).
- **Process Lens:** none (`Spec waiver: hotfix` with full regression tests).

## Things that look bad but are actually fine
1. `scripts/vault_preflight.py` returns `{"hit": False, "pages_read": [], "snippets": []}` on missing CLI rather than failing hard.
2. `tests/test_vault_preflight.py` uses a `tmp_path` stub script to avoid depending on host second-brain files.
3. `Spec waiver: hotfix` is used for this 2-file night-shift readiness fix.
