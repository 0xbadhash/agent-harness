# PR Draft: Night-shift readiness — placeholder vault label and fresh inner loop

**Range:** `main..HEAD`

**Spec waiver:** hotfix
**Door:** two-way
**Surface:** internal
**Feature flag:** not-applicable (harness lint and a local readiness artifact; no user-visible product surface)
**Prototype:** none
**Prototype use:** not-applicable

## What Problem This Solves

Night shift on agent-harness failed closed on 2026-12-05. `vault_schema_lint_sot` exited 1 because `01-Projects/my-product/` has no fleet `product_plugin` row. That folder is the example plugin label (`product_plugin.example.yaml`, `docs/night-shift.md`), and it holds a challenge note that must stay. Bounded autofix could not repair anything: `require_automation_ready` refused because `.agents/artifacts/AUTOMATION_READINESS.md` was older than 24h, and the inner-loop rewrite also needed a `NEXT_SKILL=` line in `BEHAVIOR_REPORT.md`.

## Why This Change Was Made

Deleting the vault folder is out of bounds. Registering `my-product` in `night_shift_products.yaml` would send the fleet runner at a repo that does not exist. The lint already special-cases `herm-config`. Example ids that `night_shift_readiness` already refuses to treat as a fleet `product_id` (`product`, `my-product`, `example-api`, `example`) are now notes. Their children still use the project allowlists, so an undeclared directory under a placeholder still fails. The readiness artifact was rewritten only after the inner-loop checks passed.

## User Impact

No product UI change. The next night shift can treat `01-Projects/my-product/` as a noted placeholder instead of a fleet schema error, and agent-harness autofix is no longer blocked on a stale readiness artifact.

## Evidence

The new tests failed before the lint change (exit 1, `no product_plugin registration`, missing `PLACEHOLDER_PROJECTS`) and passed after it. The live vault lint then exited 0 with the placeholder note and zero warnings under `--strict-warn`.

```text
red_cmd: python3 -m pytest tests/test_vault_schema_lint_allow.py::TestVaultSchemaAllow::test_placeholder_my_product_is_noted_not_an_error tests/test_vault_schema_lint_allow.py::TestVaultSchemaAllow::test_placeholder_rejects_an_undeclared_directory tests/test_vault_schema_lint_allow.py::TestVaultSchemaAllow::test_placeholder_names_are_the_example_plugin_ids -q
green_cmd: python3 -m pytest tests/test_vault_schema_lint_allow.py -q
repro_cmd: python3 scripts/vault_schema_lint.py --vault /opt/second-brain/vault --report /tmp/schema-lint-before.md --no-strict-warn
```

## Evidence pack

- pytest: `python3 -m pytest tests/test_vault_schema_lint_allow.py -q` (7 passed after the fix; the three new tests failed first)
- smoke: `python3 scripts/product_smoke.py --root .`
- validate: `python3 scripts/validate.py full`
- hard_gates: `python3 scripts/hard_gates.py --root . --diff main...HEAD`

## Merge Danger

**Door:** two-way
**Blast Radius:** module
**Surface:** internal
**Feature flag:** not-applicable (harness lint only; revert the constant to restore the old error)

## Threat notes

- Asset: the fleet vault schema gate. Treating a real product folder as a placeholder would hide a missing registration.
- Abuse case: only the four example ids are exempt, and an undeclared directory under one of them still errors (`test_placeholder_rejects_an_undeclared_directory`). Any other unregistered name still fails.

## Traceability

| AC | Test / smoke |
|----|--------------|
| Example label `my-product` is a note, not a registration error | `tests/test_vault_schema_lint_allow.py::TestVaultSchemaAllow::test_placeholder_my_product_is_noted_not_an_error` |
| Undeclared directory under a placeholder still fails | `tests/test_vault_schema_lint_allow.py::TestVaultSchemaAllow::test_placeholder_rejects_an_undeclared_directory` |
| Live vault schema lint exits 0 | `python3 scripts/vault_schema_lint.py --vault /opt/second-brain/vault --strict-warn` |

## Red-proof

```text
red_cmd: python3 -m pytest tests/test_vault_schema_lint_allow.py::TestVaultSchemaAllow::test_placeholder_my_product_is_noted_not_an_error tests/test_vault_schema_lint_allow.py::TestVaultSchemaAllow::test_placeholder_rejects_an_undeclared_directory tests/test_vault_schema_lint_allow.py::TestVaultSchemaAllow::test_placeholder_names_are_the_example_plugin_ids -q
green_cmd: python3 -m pytest tests/test_vault_schema_lint_allow.py -q
repro_cmd: python3 scripts/vault_schema_lint.py --vault /opt/second-brain/vault --report /tmp/schema-lint-before.md --no-strict-warn
```

## Things that look bad but are actually fine

1. `PLACEHOLDER_PROJECTS` repeats the four example ids instead of importing `night_shift_readiness`. That module is the night-shift runner; the unit test pins the frozenset so the two lists cannot drift silently.
2. Running the fixed lint rewrote `agent-tasks/schema-lint-report.md` in the vault. The script always writes that report. `01-Projects/my-product/` was not deleted.
3. `BEHAVIOR_REPORT.md` gained `NEXT_SKILL=/pr_review --validate` so the readiness rewrite could pass. The v1.5.8 clauses stayed. The checker requires that line; it does not re-score the old clauses.

## Cross-review

Small, reversible lint allowlist. `CODE_REVIEW.md` recorded. No separate persona pass.
