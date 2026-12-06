# BEHAVIOR-REPORT

**Marker:** BEHAVIOR-REPORT

## v1.5.8 (prior ship)

- **Targeted tests:** `python3 -m pytest tests/test_lockfile_audit_allowlist.py tests/test_coverage_config_path.py tests/test_ops_dashboard.py tests/test_ops_dashboard_contract.py -q`
- **Full validation:** `python3 scripts/validate.py full` and `python3 scripts/product_smoke.py --root .`
- **Hard gates & PR validator:** `hard_gates.py` (`ok=True`) and `pr_validator.py` (`score=100/100`).

## 2026-12-06 vault schema placeholder

- **CLI:** `python3 scripts/vault_schema_lint.py --vault /opt/second-brain/vault --strict-warn` → exit 0, 0 errors, 0 warnings, note `01-Projects/my-product/: placeholder label, not a fleet product`.
- **Tests:** `python3 -m pytest tests/test_vault_schema_lint_allow.py -q` → 7 passed.

NEXT_SKILL=/pr_review --validate
