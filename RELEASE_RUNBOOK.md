# Release runbook — v1.5.10 (QA campaign 2026-12-11 fixes)

**Version:** 1.5.10
**Date:** 2026-12-12
**Spec waiver:** chore
**Base:** `origin/main`
**Head:** `fix/qa-campaign-2026-12-11`

This is a patch bump. Resolves 13 bugs uncovered during `/qa_campaign` across `deploy/auto-review-relay.py`, `scripts/pr_validator.py`, `scripts/run_ship_chain.py`, `scripts/finish_ship.py`, `scripts/hard_gates.py`, `scripts/portfolio_install_report.py`, `scripts/night_shift_readiness.py`, and `scripts/night_shift_all_lib.py`, with regression tests in `tests/test_qa_campaign_2026_12_11.py` and `tests/test_auto_review_relay.py`.

## Smoke

| Step | Command | Exit |
|------|---------|------|
| hardcodes | `python3 scripts/product_smoke.py --root .` → `scripts/check_hardcodes.py` | 0 |
| unit | `python3 scripts/product_smoke.py --root .` → `bash scripts/smoke_unit.sh` | 0 |
| compliance | `python3 scripts/compliance_engine.py` | 0 |
| web E2E | `python3 scripts/check_web_e2e.py --root .` | 0 (skipped: no website) |
| regression | `python3 -m pytest -q tests/test_qa_campaign_2026_12_11.py tests/test_auto_review_relay.py` | 0 (25 passed) |

## Infra

No infra surface. `product_plugin.yaml` has no infra skill and `traits.web` is false. Infra verify skipped.

## Evidence pack

| Item | Result |
|------|--------|
| hard_gates | `hard_gates.py --diff origin/main...HEAD` → pass |
| pr_validator | `pr_validator.py --diff origin/main...HEAD` → score 100 (`approved`) |
| compliance | `compliance_engine.py` → `type_checker`, `linter`, `test_runner` all exit 0 |
| pytest | 25 passed (`tests/test_qa_campaign_2026_12_11.py`, `tests/test_auto_review_relay.py`) |
| secrets | clean on `origin/main...HEAD` |

## Rollback

Revert the squash-merge commit on `main` (`git revert <sha>`) and re-run `python3 scripts/validate.py full`.

## Things that look bad but are actually fine

1. `tests/test_qa_campaign_2026_12_11.py` uses `importlib.reload` to test import-time env-var parsing in `night_shift_all_lib.py`.
2. `portfolio_install_report._load_products` strips `- ` and quotes to handle YAML-style product lists.
3. `check_web_e2e.py` skips because `agent-harness` has no website/browser surface.
