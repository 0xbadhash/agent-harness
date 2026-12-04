# Release runbook — v1.5.8 (audit allowlist + ops-dashboard setup.mjs filter + coverage/UTC ports)

**Version:** 1.5.8
**Date:** 2026-12-04
**Spec waiver:** hotfix
**Base:** `origin/main` at `e3101dd` (PR #82)

Three harness comments no longer classify as history or todo. Product installs of v1.5.6 copied `removed`, `instead of`, and a bare `TODO`, which failed empty-floor comment audit.

## Smoke

| Step | Command | Exit |
|------|---------|------|
| product smoke | `python3 scripts/product_smoke.py --root .` | 0 (2/2) |
| validate full | `python3 scripts/validate.py full` | 0 (9/9) |
| pytest | `python3 -m pytest -q` | 703 passed, 3 skipped, 11 subtests |
| comment pin | `tests/test_comment_audit.py::TestJustificationAudit::test_shipped_harness_notes_stay_off_the_ratchet` | passed |

## Rollback

Reset to `v1.5.6` (`0141b24` plus the later audit skip commit is `e3101dd`'s parent). The comment text is the only behavior change, and it is wording.
