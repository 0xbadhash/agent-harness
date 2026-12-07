# CROSS-REVIEW

**Marker:** CROSS-REVIEW
**Range:** `main..HEAD`
**Blockers:** 0
**Majors:** 0
**Scoped obsolete Tier A:** 0

## Security

none. The diff adds a fixed name set and a note. No new read of caller input into a shell, no credential, no path join from the vault folder name into a write outside the existing report path. `check_secrets_diff.py --base main --head HEAD` was clean.

## Maintainability

none. The example ids are pinned by `test_placeholder_names_are_the_example_plugin_ids`. Child checks stay in the existing loop.

### Obsolete / cleanup (scoped)

Touched paths: `scripts/vault_schema_lint.py`, `tests/test_vault_schema_lint_allow.py`, ship artifacts, `PR_DRAFT.md`, `pipeline.json`.

- `scripts/vault_schema_lint.py` docstring still says the linter reads `agent-tasks/vault-schema.local.yaml`. No loader exists in this file (grep for `vault-schema.local` hits the docstring only). Tier C, confidence 0.9, pre-existing. Keep the file. Follow-up: drop or implement that sentence. Not a delete.
- No Tier A candidate on the touched paths. Callers remain `night_shift_readiness.py` (`NIGHT_SHIFT_SOT_LINT`) and `sync_vault_schema_lint.py`.

## Domain

none. `domain_review_hints` are portable harness and no secret leakage. `my-product` is the documented example label, not a row in `config/night_shift_products.yaml`. Stranger folder names still error. Undeclared directories under a placeholder still error.

## Process

One session. Tests went red (3 failed) then green (7 passed) before the live vault lint. No handoff, no retry loop on the same failing command after the fix. Decision kept: do not delete `01-Projects/my-product/`.

## Findings

- blocker: none
- major: none
- follow-up: local schema yaml is documented and not loaded

## Things that look bad but are actually fine

1. Four example ids are duplicated with `night_shift_readiness` instead of imported. The runner module is the wrong import for a lint unit test; the frozenset test is the pin.
2. The live lint rewrote the vault schema report. That write is the script's existing report path. The project folder was not removed.
3. Readiness and behavior artifacts changed so the outer loop can run. They do not change the lint decision.
