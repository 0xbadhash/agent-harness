# Release runbook — v1.5.10

**Version:** 1.5.10
**Date:** 2026-12-12

## Smoke

| Step | Command | Exit |
|------|---------|------|
| product_smoke | `python3 scripts/product_smoke.py --root .` | 0 |
| check_web_e2e | `python3 scripts/check_web_e2e.py --root .` | 0 |
| validate | `python3 scripts/validate.py full` | 0 |

## Evidence pack

- `product_smoke`: passed (2/2)
- `check_web_e2e`: skipped (no website/app UI)
- `validate.py full`: passed (9/9 gates)
- `pr_validator.py`: approved (score 100/100)

## Rollback

Revert `v1.5.10` on `main` and re-run `python3 scripts/product_smoke.py --root .`.

## Things that look bad but are actually fine

1. `RELEASE_RUNBOOK.md` was updated for `v1.5.10` during `/release_mgmt`.
2. `/sync_docs` stamps `README.md`, `PRODUCT.md`, and resets `pipeline.json` to `init`.
3. `PORTFOLIO_INSTALL=0` was set to avoid churning freshly released repos.
