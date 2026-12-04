# BEHAVIOR-REPORT — v1.5.8

- **Targeted tests:** `python3 -m pytest tests/test_lockfile_audit_allowlist.py tests/test_coverage_config_path.py tests/test_ops_dashboard.py tests/test_ops_dashboard_contract.py -q`
- **Full validation:** `python3 scripts/validate.py full` and `python3 scripts/product_smoke.py --root .`
- **Hard gates & PR validator:** `hard_gates.py` (`ok=True`) and `pr_validator.py` (`score=100/100`).
