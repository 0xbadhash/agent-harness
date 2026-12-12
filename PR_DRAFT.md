# PR Draft: QA campaign 2026-12-11 fixes (13 bugs + regression tests)

**Range:** `origin/main...HEAD`

**Spec waiver:** chore
**Plan:** `.agents/specs/2026-11-27-outstanding-ops-plan.md`

## What Problem This Solves

Fixes 13 bugs uncovered during `/qa_campaign` across `deploy/auto-review-relay.py`, `scripts/pr_validator.py`, `scripts/run_ship_chain.py`, `scripts/finish_ship.py`, `scripts/hard_gates.py`, `scripts/portfolio_install_report.py`, `scripts/night_shift_readiness.py`, and `scripts/night_shift_all_lib.py`.

## Why This Change Was Made

Hardens rate-limit accounting, `ROOT` path propagation, non-UTF-8 / corrupt-JSON handling, `--self` gate exit checks, atomic temp-file writes, and import-time env-var parsing.

## User Impact

- Prevents capped relay events from extending the 3600s rate-limit window.
- Prevents crashes on empty env vars, non-UTF-8 `PR_DRAFT.md`/`VERSION`, or non-dict `pipeline.json`.
- Ensures `run_ship_chain.py` passes `--root` to `pr_validator.py` and `pr_validator.py` writes `green_checkpoint` to `ROOT`.

## Evidence

- `python3 -m pytest -q tests/test_qa_campaign_2026_12_11.py tests/test_auto_review_relay.py` (`25 passed in 8.00s`)
- `python3 -m mypy scripts/pr_validator.py scripts/run_ship_chain.py scripts/finish_ship.py scripts/hard_gates.py scripts/portfolio_install_report.py scripts/night_shift_readiness.py scripts/night_shift_all_lib.py` (`Success: no issues found in 7 source files`)
- `python3 scripts/check_secrets_diff.py --base origin/main --head HEAD` (clean)

## Merge Danger

**Door:** two-way
**Blast Radius:** Low. Scoped bug fixes with regression tests.

## Threat notes

**Tags:** secrets, injection

- **Assets:** `state.json`, `pipeline.json`, temp files in `_atomic_write`.
- **Abuse cases:** Temp-file race in `_atomic_write` mitigated with `tempfile.mkstemp`; no secrets logged.
- **Boundaries:** No new network listeners.

## Traceability

| AC | Test / command |
|----|----------------|
| QA-01..QA-13 | `tests/test_qa_campaign_2026_12_11.py`, `tests/test_auto_review_relay.py` |
| Smoke | `python3 scripts/product_smoke.py --root .` |

## Red-proof

```text
red_cmd: git show origin/main:scripts/finish_ship.py | python3 -c "import sys; sys.exit(0 if 'isinstance(data, dict)' in sys.stdin.read() else 1)"
green_cmd: python3 -m pytest -q tests/test_qa_campaign_2026_12_11.py tests/test_auto_review_relay.py
```

Red exits 1 on `origin/main`. Green runs the 25 regression tests.

## Evidence pack

- `hard_gates`: `python3 scripts/hard_gates.py --diff origin/main...HEAD`
- `pytest`: `25 passed in 8.00s`
- `mypy`: `Success: no issues found in 7 source files`

## Things that look bad but are actually fine

1. `tests/test_qa_campaign_2026_12_11.py` uses `importlib.reload` to test import-time env-var parsing in `night_shift_all_lib.py`.
2. `portfolio_install_report._load_products` strips `- ` and quotes to handle YAML-style product lists.
3. `hard_gates.py` catches `Exception` in `workflow_runners` and `glossary` to match all other gates.
