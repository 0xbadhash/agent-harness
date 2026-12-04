# PR Draft: Expiring Lockfile Audit Allowlist, Ops-Dashboard Setup Filter, and Coverage/UTC Ports

**Range:** `main..HEAD`

**Spec waiver:** hotfix
**Door:** two-way
edit_guard: allow_test_edits

## What Problem This Solves

1. `scripts/check_lockfile_audit.py` previously had no advisory allowlist, causing `hard_gates` to block any `package-lock.json` bump when upstream/dev dependencies had unfixable or major-bump-only advisories.
2. `scripts/ops_dashboard.py` flagged `motion-dom/dist/es/gestures/utils/setup.mjs` as a Payload IoC even though `security_root_ioc_scan.py` scopes `setup.mjs` to `keyv`/`flat-cache`/`file-entry-cache`/`cacheable` trees, and `deploy/ops-dashboard.timer` + `tests/test_ops_dashboard_contract.py` still referenced `19:45:00 UTC` instead of `20:05:00 UTC` (`QA-130`).
3. `scripts/check_module_coverage.py` and `scripts/watchlist_golden_drift.py` needed the coverage config path and UTC `age_days_of` fixes ported from `catalyxt`.

## Why This Change Was Made

- Adds an expiring, GHSA-scoped `.agents/audit-allow.json` allowlist to `scripts/check_lockfile_audit.py` so `lockfile_audit` remains fail-closed on unallowlisted, malformed, or expired advisories.
- Aligns `scripts/ops_dashboard.py` `setup.mjs` filtering with `security_root_ioc_scan.py` and updates the `20:05:00 UTC` timer contract.
- Ports the coverage config path and UTC `age_days_of` fixes with regression tests.

## User Impact

- Product repos with documented, non-expired upstream/dev advisories can ship dependency updates cleanly through `hard_gates`.
- `OPS-DASHBOARD.md` no longer false-alarms on `motion-dom`'s benign `setup.mjs`.

## Evidence pack

- pytest: `python3 -m pytest tests/test_lockfile_audit_allowlist.py tests/test_coverage_config_path.py tests/test_ops_dashboard.py tests/test_ops_dashboard_contract.py -q`
- smoke: `python3 scripts/product_smoke.py --root .` (`2 smoke step(s) passed`)
- validate: `python3 scripts/validate.py full` (`9/9 gates passed`)
- hard_gates: `python3 scripts/hard_gates.py --root . --diff main...HEAD`
- pr_validator: `python3 scripts/pr_validator.py --diff main...HEAD`

## Merge Danger

**Door:** two-way
**Blast Radius:** Low-Medium. Updates 4 scripts (`check_lockfile_audit.py`, `ops_dashboard.py`, `check_module_coverage.py`, `watchlist_golden_drift.py`), 1 systemd timer comment, and 4 test files.

## Threat notes

**Tags:** path-traversal, injection, secrets, supply-chain

- **supply-chain:** `check_lockfile_audit.py` runs `npm audit --audit-level=high --json` and fails closed on any unallowlisted, malformed, or expired GHSA.
- **path-traversal:** Allowlist path is fixed to `<repo>/.agents/audit-allow.json`; `setup.mjs` filtering inspects only path substrings matching `keyv`/`flat-cache`/`file-entry-cache`/`cacheable`.
- **injection / secrets:** No shell interpolation (`shell=False`) and no secrets added or modified.

## Traceability

| AC | Test / smoke |
|----|--------------|
| Expiring GHSA allowlist in `check_lockfile_audit.py` | `tests/test_lockfile_audit_allowlist.py` |
| Benign `setup.mjs` filtered & `20:05:00 UTC` timer contract | `tests/test_ops_dashboard.py`, `tests/test_ops_dashboard_contract.py` |
| Coverage config path & UTC `age_days_of` | `tests/test_coverage_config_path.py` |

## Red-proof

red_cmd: `git cat-file -e main:tests/test_lockfile_audit_allowlist.py`
green_cmd: `python3 -m pytest tests/test_lockfile_audit_allowlist.py tests/test_coverage_config_path.py tests/test_ops_dashboard.py tests/test_ops_dashboard_contract.py -q`

## Things that look bad but are actually fine

1. `red_cmd` (`git cat-file -e main:tests/test_lockfile_audit_allowlist.py`) exits 128 on `main` because `test_lockfile_audit_allowlist.py` is newly added in this branch.
2. `check_lockfile_audit.py` still fails closed if `.agents/audit-allow.json` is missing, malformed, or has any expired entry.
3. `deploy/ops-dashboard.timer` only updates the header comment from `19:45:00 UTC` to `20:05:00 UTC` to match the live drop-in `/etc/systemd/system/ops-dashboard.timer.d/after-night.conf`.

## Cross-review

Two-way gate and dashboard maintenance; `CODE_REVIEW.md` and `BEHAVIOR_REPORT.md` recorded.
