# CROSS-REVIEW

- **Scope:** `fix/qa-campaign-2026-12-11` (13 `/qa_campaign` fixes across `deploy/auto-review-relay.py` and 7 `scripts/*.py` modules)
- **Secrets Scan:** clean
- **Blockers:** 0
- **Majors:** 0
- **Nits:** 0

## Personas
- **Security Guru:** none (`_atomic_write` uses `tempfile.mkstemp` in `final.parent`; no shell interpolation).
- **Maintainability Expert:** none (`errors="replace"`, `isinstance(data, dict)`, and `try/except (TypeError, ValueError)` are clean, local guards).
- **Obsolete / cleanup (scoped):** Tier A = 0.
- **Domain Specialist:** none (`pr_validator` writes `green_checkpoint` to `ROOT`; `run_ship_chain` passes `--root` and fails on `--self` gate errors; `auto-review-relay` no longer extends rate-limit window on capped events).
- **Process Lens:** none.

## Things that look bad but are actually fine
1. `tests/test_qa_campaign_2026_12_11.py` reloads `night_shift_all_lib` via `importlib.reload` to verify import-time env-var handling.
2. `portfolio_install_report._load_products` strips both `- ` and quotes to support YAML-style product lists.
3. `hard_gates.py` catches `Exception` in `workflow_runners` and `glossary` to match all other gates in `evaluate()`.
