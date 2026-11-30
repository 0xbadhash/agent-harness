# Release runbook — v1.5.6 (QA campaign BUG-001..BUG-039 & /challenge agy CLI default)

**Version:** 1.5.6
**Date:** 2026-11-30
**Spec:** `.agents/specs/2026-11-28-qa-campaign-fix-plan.md`
**Spec waiver:** hotfix
**Base:** `origin/main` at `78e893b` (PR #78 squash-merge of `fix/qa-campaign-2026-11-28`)
**Head:** `release/v1.5.6`

This is a patch bump releasing the 2026-11-28 QA campaign fixes (`BUG-001` through `BUG-039`) across gate, vault, night-shift, ship-chain, and dashboard scripts along with the `scripts/challenge.py` local `agy` CLI default (`#78`).

## Smoke

| Step | Command | Exit |
|------|---------|------|
| hardcodes | `python3 scripts/product_smoke.py --root .` → `scripts/check_hardcodes.py` | 0 |
| unit | `python3 scripts/product_smoke.py --root .` → `bash scripts/smoke_unit.sh` | 0 |
| product smoke | `python3 scripts/product_smoke.py --root .` | 0 (2/2) |
| web E2E | `python3 scripts/check_web_e2e.py --root .` | 0 (skipped: no website/app UI detected) |
| validate full | `python3 scripts/validate.py full` | 0 (9/9 gates) |

## Infra

No infra surface. `product_plugin.yaml` has no infra skill and `traits.web` is false. Infra verify skipped.

## Evidence pack

| Item | Result |
|------|--------|
| PR #78 | `https://github.com/0xbadhash/agent-harness/pull/78` (squash-merged to `main`) |
| smoke | 2/2 steps (`hardcodes`, `unit`) |
| web E2E | skipped (no website/app UI detected) |
| validate | `validate.py full` → 9/9 gates |
| open PRs | none (`gh pr list --state open` → 0 open PRs; legacy `#40`, `#21`, `#19` closed) |

## Rollback

Revert the squash-merge commit on `main` (`git revert <sha>`) and re-run `python3 scripts/validate.py full`.

## Things that look bad but are actually fine

1. `check_web_e2e.py` skips because `agent-harness` has no website/browser surface.
2. `check_repo_hygiene` emits two `TODO without ticket ref` warnings in `tests/test_qa_campaign_group_a.py` (test fixture strings) and passes with exit 0.
