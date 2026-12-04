# CODE-REVIEW — v1.5.8

- **Scope:** `scripts/check_lockfile_audit.py`, `scripts/ops_dashboard.py`, `scripts/check_module_coverage.py`, `scripts/watchlist_golden_drift.py`, `deploy/ops-dashboard.timer`, and 4 test modules.
- **Verdict:** PASS (Blockers: 0, Majors: 0)
- **Notes:**
  - `check_lockfile_audit.py` fails closed on invalid JSON, missing/malformed allowlist entries, expired entries, and any unallowlisted high/critical GHSA.
  - `ops_dashboard.py` matches `security_root_ioc_scan.py` `setup.mjs` path-hint filtering and passes `ruff` complexity (`C901`).

## Correction checks

- none
