# Release runbook — v1.5.9

**Version:** 1.5.9
**Date:** 2026-12-09

## Smoke

| Step | Command | Exit |
|------|---------|------|
| product_smoke | `python3 scripts/product_smoke.py --root .` | 0 |
| check_web_e2e | `python3 scripts/check_web_e2e.py --root .` | 0 |
| validate | `python3 scripts/validate.py full` | 0 |

## Evidence pack

- `product_smoke`: passed
- `check_web_e2e`: passed
- `validate.py full`: passed

## Rollback

Revert `v1.5.9` on `main` and re-run `python3 scripts/product_smoke.py --root .`.

## Things that look bad but are actually fine

1. `RELEASE_RUNBOOK.md` was updated for `v1.5.9` during `/release_mgmt`.
2. `/sync_docs` stamps `README.md`, `PRODUCT.md`, and resets `pipeline.json` to `init`.
3. `PORTFOLIO_INSTALL=0` was set to avoid churning freshly released repos.
