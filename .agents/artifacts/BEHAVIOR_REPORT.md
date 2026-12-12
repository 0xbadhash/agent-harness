# BEHAVIOR-REPORT

- **Target:** `scripts/` & `deploy/auto-review-relay.py` CLI surfaces (source-blind)
- **Date:** 2026-12-11

| Clause | Check | Result |
|--------|-------|--------|
| Regression suite | `python3 -m pytest -q tests/test_qa_campaign_2026_12_11.py tests/test_auto_review_relay.py` | `pass` (`25 passed in 8.00s`) |
| Full test runner | `python3 scripts/validate.py full` (`test_runner`, `linter`, `hardcodes`, `repo_hygiene`) | `pass` |
| Product smoke | `python3 scripts/product_smoke.py --root .` | `pass` |
