# CODE-REVIEW

**Marker:** CODE-REVIEW
**Range:** `main..HEAD` (working tree before commit)
**Verdict:** PASS
**P0:** 0

## Standards

- The new branch is a name check against a fixed frozenset, then the existing child allowlist. No new write path, shell call, or secret.
- Fowler scan: no duplicated allowlist logic beyond the four example ids (the runner keeps them inline); no shotgun edit across products; `main` stays one function and its existing `C901` count did not rise (ratchet 14 → 13 on this tree).
- Comments state why the example ids are not fleet products.

## Spec

- AC: `01-Projects/my-product/` with `challenges/` and `decisions.md` is a note and exit 0. Met by `test_placeholder_my_product_is_noted_not_an_error`.
- AC: an undeclared directory under an example label still fails. Met by `test_placeholder_rejects_an_undeclared_directory`.
- AC: a stranger folder name still fails. Existing `test_unregistered_project_and_unknown_root_still_fail` stayed green.
- Out of scope, left alone: `vault-schema.local.yaml` is still documented and not loaded. That predates this diff.
- Vault files were not deleted. Release and push were not run.

## Secrets

`python3 scripts/check_secrets_diff.py` to be run on `main...HEAD` after commit. No credentials in the diff.

## Findings

- Accepted: none.
- Rejected: extracting `main` to drop `C901` — pre-existing complexity, ratchet did not regress, and a split would widen the diff.
- Follow-up: load `agent-tasks/vault-schema.local.yaml` for real, or stop claiming the linter reads it.

## Correction checks

- none (no accepted findings)

## Tests

- Red: the three new tests failed (registration error, missing undeclared-directory check, missing `PLACEHOLDER_PROJECTS`).
- Green: `python3 -m pytest tests/test_vault_schema_lint_allow.py -q` → 7 passed.
- Live: `python3 scripts/vault_schema_lint.py --vault /opt/second-brain/vault --strict-warn` → 0 errors, 0 warnings, note for `my-product`.
