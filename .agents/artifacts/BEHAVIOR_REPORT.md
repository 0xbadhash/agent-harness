# BEHAVIOR-REPORT

- **Target:** `scripts/challenge.py` CLI, gate CLIs, `scripts/product_smoke.py`, and `scripts/validate.py full` (source-blind)
- **Branch:** `fix/qa-campaign-2026-11-28` (`main..HEAD`)
- **Date:** 2026-11-30

| Clause | Check | Result |
|--------|-------|--------|
| CLI help & default backend | `python3 scripts/challenge.py --help` | `pass` (exits 0; documents `--backend {agy,api}` with default `agy`) |
| Empty proposal guard | `printf '' \| python3 scripts/challenge.py --proposal -` | `pass` (exits 1 with `empty proposal`, no model call) |
| Preflight `--check` | `printf '# test proposal\n' \| python3 scripts/challenge.py --proposal - --vault /opt/second-brain/vault --check` | `pass` (exits 0; resolves note and decisions paths without calling models) |
| Secrets diff gate | `python3 scripts/check_secrets_diff.py --base main --head HEAD` | `pass` (`✅ secret scan clean (main...HEAD)`) |
| Next-skill routing | `python3 scripts/next_skill.py --after behavior_validator` | `pass` (`NEXT_SKILL=/pr_review --validate`) |
| Product smoke | `python3 scripts/product_smoke.py --root .` | `pass` (`2/2` steps: `hardcodes`, `unit`) |
| Full validation suite | `python3 scripts/validate.py full` | `pass` (`9/9` gates passed: `compliance_engine`, `check_hardcodes`, `check_repo_hygiene`, `check_comment_audit`, `check_markdown_audit`, `check_type_ignores`, `check_module_coverage`, `check_dev_log_contract`, `vault_schema_lint`) |
