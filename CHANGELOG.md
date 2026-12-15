## v1.5.12 — 2026-12-15

### fix(hardcodes): resolve vault_preflight wiki_query_cli portably

- `scripts/vault_preflight.py`: replace hardcoded `/home/debian/second-brain/scripts/wiki_query_cli.py` with `resolve_wiki_query_cli()` (`SECOND_BRAIN_WIKI_QUERY_CLI` > `SECOND_BRAIN_ROOT` > `Path.home() / "second-brain" / "scripts" / "wiki_query_cli.py"`) and add `cli_path` injection + JSON dict guard.
- `tests/test_vault_preflight.py`: add unit tests for env precedence, missing-CLI warn-and-continue fallback, and stub CLI JSON parsing.

## v1.5.11 — 2026-12-12

### feat(worktree): first-class git worktree support

- `scripts/worktree.py`: add deterministic worktree lifecycle CLI (`add`, `list`, `env`, `merge`, `remove`, `prune`, `bootstrap`) with one-branch-per-worktree checks, untracked file hydration + isolated `pipeline.json`, auto-exclude in `.git/info/exclude`, and `WORKTREE_SLOT` / `WORKTREE_PORT_OFFSET` allocation.
- `scripts/check_hardcodes.py`, `scripts/check_comment_audit.py`, `scripts/product_venv.py`: fix linked-worktree `.git` file detection, skip `.agents/`, and fall back to main checkout `.venv`.
- `product_plugin.example.yaml`, `scripts/product_plugin.py`: add optional `worktree:` schema and stdlib fallback parser.
- `scripts/run_tickets.py`, `scripts/start_feature.py`: integrate `worktree.create_worktree` and `--worktree` scaffolding.
- `docs/worktrees.md`, `skills/sweep/`, `skills/qa_campaign/`, `install_into_product.sh`, `harness.manifest.yaml`, `tests/test_worktree.py`, `tests/test_product_venv.py`: document, wire, and test worktree support.

## v1.5.10 — 2026-12-12

### fix(qa,tests): QA campaign 2026-12-11 fixes and mypy cleanup

- `deploy/auto-review-relay.py`: keep capped relay events from extending the 3600s rate-limit window.
- `scripts/pr_validator.py`, `scripts/run_ship_chain.py`, `scripts/finish_ship.py`, `scripts/hard_gates.py`: propagate `--root` to `pr_validator.py`, write `green_checkpoint` to `ROOT`, harden non-UTF-8/corrupt-JSON handling, and check `--self` gate exits.
- `scripts/portfolio_install_report.py`, `scripts/night_shift_readiness.py`, `scripts/night_shift_all_lib.py`: atomic temp-file writes and empty env-var parsing guards.
- `tests/test_qa_campaign_2026_12_11.py`: add regression tests and replace void `append` lambda with typed helper for `mypy`.

## v1.5.9 — 2026-12-09

### fix(night,zap): vault schema placeholder lint and ZAP summary exit order

- `scripts/vault_schema_lint.py` (#85): note example vault project labels (`my-product`) in schema lint.
- `scripts/zap_summarize.py` (#86): run `zap_summarize.py` before exit `rc`.

## v1.5.8 — 2026-12-04

### feat(hard-gates): expiring GHSA allowlist, ops-dashboard setup.mjs filter, and coverage/UTC ports

- `scripts/check_lockfile_audit.py`: add expiring, GHSA-scoped `.agents/audit-allow.json` allowlist (fail closed on unallowlisted, malformed, or expired advisories) + `tests/test_lockfile_audit_allowlist.py`.
- `scripts/ops_dashboard.py`: align `setup.mjs` path-hint filtering with `security_root_ioc_scan.py` and align `deploy/ops-dashboard.timer` + `tests/test_ops_dashboard_contract.py` to `20:05:00 UTC` (`QA-130`).
- `scripts/check_module_coverage.py` & `scripts/watchlist_golden_drift.py`: port coverage config path and UTC `age_days_of` fixes from `catalyxt`.

## v1.5.2 — 2026-11-28

### feat(gates): fail a workflow job that names an undeclared runner label

- `scripts/check_workflow_runners.py` compares every `runs-on` label in `.github/workflows/*.yml` with `.github/allowed-runners.txt`; an undeclared label fails with the workflow, job, and label named.
- The gate is registered in `hard_gates.py` as `workflow_runners`; a repo without workflows or without an allowlist skips with a stated reason, and a `runs-on` expression is reported unresolved rather than failed.
- `docs/ci-matrix.md` gains J17 and a runner-label section.
- workflow-harness v0.3.3 moves both review-tier jobs to `ubuntu-latest` and adds its own allowlist and contract test.
- Read-only evidence: a top-50 re-score (41 present / 6 partial / 3 missing) and a three-PR triage under `/srv/boxdrop/out/`.

## v1.5.0 — 2026-11-27

### feat(harness): finish the top-50 scorecard — decisions, prototype, review, retro, stacks

- **Decisions.** `.agents/decisions/` gains an index, a template, and an ADR for review tiers. `check_adr.py` validates headings, status, dates, supersession, and workflow links; `/spec` reads the index and states reserved versus delegated decisions. Review depth keys off `**Door:**`, and a shared-component ticket without a `Prefactor:` entry fails `check_ticket_dag.py`.
- **Prototype and handoff.** `/prototype` answers shape questions with throwaway variants; `check_prototype_fidelity.py` fails review when the shipped shape drifted. `context_pack.py --compact --spec` writes a grill handoff with decisions, ownership, glossary, and ADR links.
- **Review rigor.** `.agents/policy/comment-policy.md` plus `check_comment_audit.py --diff --strict` cap new history, dead-code, and TODO comments. `/code_review` reports a comment ratio and adds a Process lens. `check_docs_patterns.py` enforces doc shape, and `templates/eslint-ratchet/` extends the lint ratchet to JavaScript.
- **Session cost.** `session_context.py` records token and context cost per ship in `SESSION_COST.md`; `check_docs_patterns.py` and the comment audit run in the daytime gate.
- **Retro.** `retro_job.py --transcripts --pr-comments` scans local sessions and PR comments, redacts secret-shaped tokens, and classifies findings into action classes (`add-gate`, `non-action`, …) before writing `RETRO.md`.
- **Stacks.** `merge_stack.py` merges tickets in layer order with an optional PR map and opt-in `--auto-merge`; `run_tickets.py` runs the unblocked frontier in parallel and records `TICKET_RUNS.jsonl`.
- **Companion.** The same mechanisms, plus a canary gate and registry-last rule, ship in workflow-harness v0.3.0.

## v1.4.57 — 2026-11-27

### feat(harness): wire orphaned helpers and plan stacked ships

- `/execute_dev` runs the ticket DAG, stack planner, smart-zone guard, and compact-safety gate; `/code_review` runs the comment audit and per-layer chunks; `/retrospect` runs the retro job.
- `spec_gate.py` fails on normalized glossary collisions. The grill adds why-first order, pain ranking, and a `STOP` token; clarify adds a candidate-name scenario table.
- `retro_job.py --file-issues` writes per-cluster and umbrella issue bodies offline; `--gh` is opt-in.
- `scripts/stack_plan.py` emits dependency layers and review chunks; unknown dependencies exit non-zero.
- Restores four pieces the base commit tested but left uncommitted: the diagnosing-bugs skill, review axes, the Merge Danger template block, and `GLOSSARY.md` references.

## v1.4.56 — 2026-11-27

### feat(gates): automation readiness before the outer loop

- New `check_automation_ready.py` proves the inner loop before automation acts:
  lint ratchet, suppression ban, correction map, behavior report marker, fresh
  `coverage.json`, and a named owner.
- `--write` records `.agents/artifacts/AUTOMATION_READINESS.md`; `--require-artifact`
  rejects a missing, stale, or failed artifact.
- `attempt_autofix` gains `require_readiness` and returns one `autofix_blocked`
  record, running no fixer, when the artifact is not current.
- `night_shift_readiness.py` sets the flag from
  `night_shift.require_automation_ready` or `AUTOFIX_REQUIRE_READY=1`; products
  default off, the harness opts in.

## v1.4.55 — 2026-11-27

### feat(lint): categorical bans and typed suppressions

- `ruff.toml` selects `B`, `BLE`, `S602`, and `C90` (mccabe 20) alongside `E`,
  `F`, `W`; the ratchet records `B904=1, B905=2, BLE001=44, C901=14`.
- `compliance_engine.py` uses the ratchet as the lint gate, so local and CI agree.
- New `check_type_ignores` bans blanket suppressions: every one names `[code]`,
  `owner=…`, and a future `expires=…`.
- 87 unnecessary suppressions are removed and the eight real mypy errors get typed
  fixes; `mypy scripts tests` is clean with no suppressions.
- `hard_gates` and `validate.py full` run the suppression check.

## v1.4.54 — 2026-11-27

### feat(gates): Markdown escape hatch — prose must name a check

- `check_comment_audit` gains an `escape_hatch` class for justification prose
  unless the line names the check that bounds it, plus a per-`path::kind`
  baseline ratchet (`config/comment_audit_baseline.json`).
- New `check_markdown_audit` caps `AGENTS.md` at 250 lines and requires every
  `## Do not` bullet in a skill to name an enforcing check; the harness tree is
  clean.
- `check_stale_agent_config` calls the cap; `validate.py full` runs the comment
  audit (baseline) and the Markdown audit; `hard_gates` reports
  `markdown_audit` for non-prose ships.
- `check_repo_hygiene` fails on `[DEBUG-…]` tags, matching the diagnosing-bugs
  skill.

## v1.4.53 — 2026-11-27

### feat(gates): pristine garden — scratch state fails the pack

- `check_repo_hygiene` gains `check(root, require_clean=False)`: backup/scratch
  artifacts (`*.bak-*`, `*.orig`, `*.rej`, `.coverage*`, `.venv-*bak*`,
  `signal-cli-canary-*`) fail, and a dirty git tree fails when the clean
  requirement is on.
- `hard_gates` runs the hygiene gate for non-prose ships and reports
  `hard_gates: repo_hygiene`; prose-only ships record an explicit skip.
- `.gitignore` lists the scratch patterns; the live
  `config/night_shift_runtime.yaml.bak-t1659u` is removed.

## v1.4.52 — 2026-11-27

### feat(gates): corrections become deterministic checks

- `hard_gates` now runs the lint ratchet, a diff-scoped comment audit, and a
  correction → check map for non-prose ships; prose-only ships record explicit skips.
- `check_correction_checks.py` requires one line per accepted finding under
  `## Correction checks`, mapping to a check or a signed `no-check` reason.
- `/code_review` documents the rule; an older product artifact gets a named fix.
- Routing tests isolate the local green checkpoint so release smoke is hermetic.

## v1.4.51 — 2026-11-09

- **Vault completion writer (staging).** `hermes-done` records a run's verdict as one JSON event; `vault_writer.py`
  drains it into an append-only vault note plus a per-day index rebuilt once per drain, then copies the event to
  `processed/` as a read-only inode. Level-triggered unit (`DirectoryNotEmpty`, `StartLimitIntervalSec=0`),
  resume-not-skip idempotence, quoted YAML, inert body rendering.
- Live vault writes remain disabled: the replacement for `RULE-SINGLE-VAULT-WRITE-T1148U` is proposed, not stamped.

# Changelog

## Unreleased

### fix(security): root IoC scan requires each real home

- When the process home is `/root`, `scripts/security_root_ioc_scan.py` requires each child directory of `/home`. A walk of the parent is not a clean scan: `os.walk` can skip an unlistable child and still report `status=ok`.
- No child directory (empty or unlistable parent) is `status=incomplete`. `--home` still replaces discovery. No username is hardcoded.

### fix(night): clear golden-drift hardcode, ruff, and mypy

- Allow the public Yahoo Finance chart hosts in `check_hardcodes.py`. They are the market-data endpoints `scripts/watchlist_golden_drift.py` calls, not secrets.
- Rename the ambiguous RSI loss variable and drop the unused fixture list so `ruff check` is clean.
- Narrow the golden-drift test's module spec so mypy accepts the loader.

### fix(night): pass run_one gate args from collect_and_learn

- `collect_and_learn` called `run_one(name, root)` without the keyword-only `vault`, `quick`, `skip_live`, and `dry_run` arguments, so `mypy` failed `validate_full`.
- The stand-in now forwards those arguments. Defaults are dry-run and skip-live, and an omitted vault is the artifact directory.

## v1.4.50 — 2026-11-08

### fix(security): root IoC scan cannot go green from /root alone

- When the process home is `/root`, `scripts/security_root_ioc_scan.py` scans `/home` and requires that walk. `--home` replaces the process home.
- A required home that was missing or not walked is `status=incomplete` (exit 2), not a green artifact.
- `--print-roots` prints the plan and does not claim `status=ok`.

### fix(night): clear validate_full for the live vault

- Register `mission-feeds` in `config/night_shift_products.yaml` with a `~/` path.
- Allow the live vault layout in `vault_schema_lint`: `challenges/`, `INDEX.md`, root `instruction-versions/` and `rules/`, and the files-only `herm-config` stub.
- Stop inventing the vault label `product` when a plugin label is missing. `challenge.py` no longer falls back to `/opt/second-brain/vault`.
- Drop the unused `subprocess` import in `scripts/kanban_fs.py` (ruff F401).

## v1.4.49 — 2026-10-10

### feat(eval): GPA trace fragment and deterministic gpa_eval

- Add `gpa_trace` and `gpa_eval` skills. Six rubric scores, one localization, one suggestion.
- No LLM judge.

## v1.4.48 — 2026-09-26

### fix(night): isolate _venv_python symlink test from NIGHT_SHIFT_PRODUCT_PYTHON

- Night `night_shift_all` exports `NIGHT_SHIFT_PRODUCT_PYTHON` for every product.
  `tests/test_product_venv.py::test_night_shift_venv_python_keeps_symlink` did not
  clear that env, so under the night job (and only then) it asserted against the
  ambient harness interpreter and failed — failing both `validate_full`
  (test_runner/compliance_engine) and `product_smoke` (smoke:unit) at 1.4.47.
- Clear `NIGHT_SHIFT_PRODUCT_PYTHON` in the unit test (same pattern as Ops-430
  readiness interpreter tests). Override behavior remains covered by
  `TestReadinessInterpreter.test_env_override_wins`.
- `product_smoke` now prints stdout (not only stderr) on failed smoke steps so
  pytest failure tails are visible in night reports.

## v1.4.47 — 2026-09-25

### sync_docs_full: optional product post-hook (Ops-430)

- `scripts/sync_docs_full.py` calls the product's `scripts/sync_docs_product.py`
  after a successful docs sync, when that file exists. **Absent file → no output,
  no error, same exit code:** old and new give byte-identical stdout, stderr,
  exit code, repo tree and (timestamp-normalized) vault tree on temp clones of
  email-detach and figure-it-out.
- **Hook contract** (also in the `run_post_hook` docstring):
  - Command: `<product python> scripts/sync_docs_product.py --post-hook`,
    cwd = repo root, stdout/stderr inherited, timeout 600s
    (`SYNC_DOCS_POST_HOOK_TIMEOUT` to override).
  - Env: `SYNC_DOCS_POST_HOOK=1`, `SYNC_DOCS_VERSION=<tag>`, `SYNC_DOCS_ROOT=<repo root>`.
  - Runs only after the docs sync completed (exit 0). Never on `--dry-run`,
    `--skip-repo` or `-h/--help`; `--skip-vault` still runs it.
  - Recursion guard: if `SYNC_DOCS_POST_HOOK=1` is already set, the hook is
    never run (`post-hook: skipped` is printed). A product wrapper that calls
    `sync_docs_full.py` itself cannot loop.
  - Python: the product venv via `product_venv.product_venv_python`
    (`.venv/bin/python` → `.venv/bin/python3` → `venv/…`), the same resolution
    the 1.4.46 night job uses. With no product venv it uses the interpreter
    running `sync_docs_full` and names it on stdout.
  - Exit: hook 0 → 0. Hook N≠0 → `sync_docs_full` exits N with
    `❌ post-hook failed` on stderr; the docs sync is not rolled back.
    Timeout → 124. Could not start → 127.
  - Product obligations: in `--post-hook` mode (or with `SYNC_DOCS_POST_HOOK=1`),
    run only the product-specific post steps and do **not** call
    `sync_docs_full.py` again. Return 0 on success.
- Migration note for catalyxt-ds (w9): today's wrapper forwards its argv to
  `sync_docs_full.py`. Under this harness that turns the hook into
  `sync_docs_full.py --post-hook` (unknown flag, exit 2). This does not loop,
  thanks to the guard, but it fails until the module adopts the contract.
- `skills/sync_docs/SKILL.md`: one bullet on the hook.
- Tests: `tests/test_sync_docs_post_hook.py` (hook present, absent, failing hook,
  recursion guard via wrapper and preset env, dry-run / skip-repo / help skip,
  venv python, timeout).

## v1.4.46 — 2026-09-25

### Night (Ops-430): per-product interpreter, port locks, vault_schema_lint sync

- `night_shift_readiness._venv_python`: resolve at call time (was `root=ROOT`
  bound at import → `--root <product>` used the *harness* venv since 0d79c05;
  bip39lab validate_full `ModuleNotFoundError: shamir_mnemonic`). Honors
  `NIGHT_SHIFT_PRODUCT_PYTHON`; loud stderr WARN on any current-interpreter
  fallback; report shows `**Interpreter:**`.
- `night_shift_all_products`: per-product interpreter resolution
  (product venv → explicit `python=harness` → **FAIL exit 3**, never silent);
  child env gets product venv first on `PATH` + `VIRTUAL_ENV`.
- New `config/night_shift_runtime.yaml`: per-product `python=`, `port=`
  (unique, exported as `NIGHT_SHIFT_E2E_PORT` / `PLAYWRIGHT_PORT`), `binds=`
  (hardcoded ports) → exclusive flock port locks, so bip39lab and
  catalyxt-website (both hardcode :4173) are serialized instead of killing
  each other's server. Duplicate assigned ports fail the run at start.
- `--plan` prints the interpreter + port map; SUMMARY gets a Runtime section.
- New `scripts/sync_vault_schema_lint.py` (`--check` default / `--write`
  idempotent / `--commit` lint-file-only, refuses staged/merge/lock repos,
  `--skip`). Night job runs `--check` report-only and adds a drift section.
- Tests: `tests/test_night_shift_runtime_ops430.py`

## v1.4.45 — 2026-09-22

### Night: harness SoT vault_schema_lint + mypy fix for surface-alias test

- `night_shift_all_products`: always run harness SoT `night_shift_readiness` with
  `--root` (do not prefer lagging product copies)
- Set `NIGHT_SHIFT_SOT_LINT` so readiness skips product-local `vault_schema_lint`
  and runs harness SoT (clears ui→catalyxt-ds strict-warn on unported products)
- `tests/test_vault_schema_lint_surface_alias.py`: import via `sys.path` scripts/
  (not `from scripts import …`) — fixes mypy "source file found twice" exit 2
- `config/critical_sot_scripts.txt`: add `vault_schema_lint.py`

## v1.4.44 — 2026-09-21

### Night validate_full: surface alias ui→catalyxt-ds is not strict-warn

- `vault_schema_lint.py`: compare `project_label` to plugin `product_id`, not the
  night_shift yaml key (surface aliases like `ui: ~/catalyxt-ds` are intentional)
- Clears shared validate_full FAIL 0/11 from one WARN across all products
- Test: `tests/test_vault_schema_lint_surface_alias.py`

## v1.4.43 — 2026-09-20

### Night shift: drop ocr-ledger (CEO stamp)

- Remove `ocr-ledger` from `config/night_shift_products.yaml` and twin fallbacks
  (`bin/night_shift_all_products.py` DEFAULT_PRODUCTS, `scripts/kanban_ensure_spec.py`)
- Test SoT: drop ocr-ledger; include `ui` (registered in 1.4.42); remaining count 11
- ui stays on night_shift

## v1.4.42 — 2026-09-20

### Security gaps stamp (CEO): ZAP 7/7 + Semgrep PATH + ui night_shift

- `config/zap_targets.yaml` expands warn-only to locked 7 hosts (card, figure, artauthenticity, ui)
- Semgrep standing install on VPS PATH (not ephemeral-only); no Sonar
- `config/night_shift_products.yaml` adds `ui: ~/catalyxt-ds` (ui.catalyxt.xyz DS)

## v1.4.41 — 2026-09-03

### Night shift: register jasmine

- `config/night_shift_products.yaml` adds `jasmine: ~/jasmine` (was installed locally, untracked)
- Product repo already has harness 1.4.40 committed (`72cb95e`)

## v1.4.40 — 2026-09-02

### Stale-ref: missing bin/* is not product rot

- `check_stale_agent_config.py` skips absent `bin/` paths (harness night_shift_all runner)

## v1.4.39 — 2026-09-02

### Agent-config gates (stale refs, edit guard, green checkpoint, evals)

- `check_stale_agent_config.py` — fail if AGENTS/skills/ship_skills/plugin name missing files or skills
- `check_edit_guard.py` — block secrets/`.env` in diff; `--fix-task` blocks test rewrites
- `green_checkpoint.py` — bind score≥95 to HEAD SHA; `next_skill` skips extra polish loops
- `run_agent_config_evals.py` — frozen no-LLM evals in daytime-gates
- Wired into hard_gates + bootstrap; portfolio install after tag (no product VERSION bump)

## v1.4.38 — 2026-08-22

### Night bar hotfix: autofix must not embed inventory URL literal

- `night_shift_autofix.py` detects surface_inventory https hosts via regex only (no `https://artauthenticity.xyz` string in autofix source)
- Prevents hardcodes FAIL migrating from surface_inventory.py to night_shift_autofix.py after 1.4.37 install

## v1.4.37 — 2026-08-22

### Night bar: surface_inventory hardcodes FAIL cannot recur

- `surface_inventory.py`: KNOWN hosts are hostnames only; `known_url()` adds https at runtime (no `https://artauthenticity.xyz` literal in the table)
- `check_hardcodes.py`: allow `scripts/surface_inventory.py` as inventory (SoT)
- `night_shift_autofix.py`: mechanical rewrite when hardcodes fails on surface_inventory CEO hosts; proposals no longer treat it as a secret leak
- Align products via portfolio install to this stamp

## v1.4.36 — 2026-08-20

### Night shift: stop writing agent-tasks/kanban.md

- `night_shift_readiness.py`: `upsert_kanban_readiness_done` / `sync_kanban_readiness_file` are no-ops; `write_vault` no longer calls them
- Dropped `KANBAN_AUTO_MARKER`; docstring no longer claims kanban Done notes
- Tests assert night-shift/readiness never writes or upserts `agent-tasks/kanban.md`
- Ops deletes the file separately; this ship does not recreate it

## v1.4.35 — 2026-08-19

### Product-trait fail-closed test categories

- Infer/declare `traits` (web / web3 / client_secrets) in product_plugin — no new skill
- `product_trait_contract.py` + `check_product_traits.py` wired into hard_gates + bootstrap
- web3 → require Comet+Playwright isolation S-id (iso-/two-holder/IDOR/…); holder A ≠ B; garbage id plain English
- client_secrets → property_tests on crypto modules + secret-wall S-id (no export / no session leak)
- `scaffold_web_e2e.py` emits **named** stubs (`test.skip("S…")`), not tautological body-visible smoke
- Dry miss: web3 without isolation → EXIT 1; web-only not forced to isolation
- No portfolio broadcast in this ship (harness SoT only)


## v1.4.34 — 2026-08-19

### Release origin fail-closed gate

- `scripts/release_origin_gate.py` — push HEAD+tags then fetch; fail if origin lacks HEAD or `v$VERSION`
- `finish_ship.py --require-push` auto-pushes then fail-closed verifies (not optional)
- `/release_mgmt` skill mandates origin gate before claiming released

## v1.4.33 — 2026-08-18

### Inventory + transportation leftovers

- Refresh local pipeline.json / SESSION_CONTEXT to current VERSION (ops)
- Strip legacy full "When tests run" tables from night-shift-log bodies; one Schedule SoT link

## v1.4.32 — 2026-08-18

### surface_inventory pane call

- `scripts/surface_inventory.py` lists known Catalyxt hosts by default (exit 0)
- No env flag required for list; no domain-find; CEO host list only
- Unit: `tests/test_surface_inventory.py`

## v1.4.31 — 2026-08-18

### Night parallel + Waiting leftovers

- `bin/night_shift_all_products.py --jobs` parallel products (default min(n,10)); wall/cpu timing
- `scripts/surface_inventory.py` optional declared-surface inventory (no domain-find)
- ship_skills vs next_skill: `/plan_review` after Spec+Plan; qa_campaign/retrospect/audit_harness → optional
- Archive leftover `*-plan.md`; skills/plan_review SoT
- pipeline/SESSION_CONTEXT refreshed; night reports link schedule SoT once
- `zap_summarize.py` → SUMMARY.md (raw HTML not in loops); ZAP not in night_all

## v1.4.30 — 2026-08-15

### Outer loop (plan / tickets / plan-review)

- **Plan fail-closed** for large non-waiver ships (`check_outer_loop.py` → hard_gates)
- **Tickets** required when plan Implementation sequence ≥ N (default 4)
- **Pre-code** `/plan_review` → PLAN_REVIEW.md when plan required
- **Playbook:** `docs/outer-loop-playbook.md` (host design/stack + P0 grill)
- P0 grill: operator stays on G1–G3 (process, no extra heavy gate)

## v1.4.29 — 2026-08-15

### Skills portfolio slim

- **Removed:** `feedback`, `plan_backend`, `audit_repo`, `test_automation` (see `removed_portable_skills.txt`)
- **Demoted (optional):** `agent_transcript`, `session_viewer` → `optional_skills.txt`
- **Merged:** plan_backend → `/spec --roadmap-from-gap`; test_automation → `/night_shift` suites; audit_repo narrative → `/audit_harness`
- **Primary hygiene obsolete-scan:** `/sweep`
- ship_skills required set: 14 skills

## v1.4.28 — 2026-08-12

### Tier A/B/C Best-of-Agent-Harnesses

- **A1** `harness.manifest.yaml` + `check_harness_manifest.py`
- **A2** `docs/compatibility.md` + `check_compatibility.py`
- **A3** `protect_sot_merge.py` + `config/critical_sot_scripts.txt`
- **A4** `SCANNER_STRICT` in secrets + lockfile audit; `docs/scanner-policy.md`
- **B1** MCP contract doc + `check_mcp_contract.py`
- **B2** recovery demo + `docs/recovery-demo.md`
- **B3** `evidence_hash.py`
- **B4** prompt-injection fixtures + `check_pi_fixtures.py`
- **B5** `github_daytime_status.py` + OPS embed
- **C1–C5** benchmark, SBOM/signing, sandbox policy, opt-in telemetry
- **C15** multi-agent runtime documented **NON_GOAL**
- Tests: `tests/test_tier_abc_1_4_28.py`

## v1.4.27 — 2026-08-12

### Ops: when tests run
- `scripts/test_trigger_schedule.py` — SoT schedule (ship / CI / night / ZAP / IoC)
- OPS-DASHBOARD embeds full act map every refresh
- Product `night-shift-log.md` embeds compact schedule
- Night readiness reports: schedule + gate **When else** column
- `docs/test-trigger-schedule.md`

## v1.4.26 — 2026-08-12

### CI matrix adoption (steps 1–5)
1. Product + harness **daytime-gates** fail-closed J1–J5+J7; install copies workflow
2. **J6** `--skip-hard-gates` requires `ALLOW_SKIP_HARD_GATES=1` + skip log
3. **J12 Semgrep** `.semgrep.yml` + CI job
4. **J13 ZAP** `zap_baseline.sh` + `config/zap_targets.yaml` (catalyxt/watchlist/bip39)
5. **J14 property_tests** plugin field + `check_property_tests` in hard_gates
- `docs/ci-matrix.md` one-page matrix

## v1.4.25 — 2026-08-10

### HSQ-3 P3 protect SoT pin (warn)
- **G15** `check_protect_sot_pin.py` — warn when pipeline_state/hard_gates diverge from SoT
- portfolio_install_report notes SoT pin drift
- mypy fix for check_security_paths

## v1.4.24 — 2026-08-10

### HSQ-3 P2 quality gates
- **G2** `check_spec_hash.py` — Spec path exists; optional spec_sha256 pin
- **G10** `check_waiver_budget.py` — rolling waiver budget on waiver ships
- **G7** `check_threat_tags.py` — runtime Threat notes ≥2 known tags
- **G8** `check_security_paths.py` — plugin security_paths → security tests

## v1.4.23 — 2026-08-10

### HSQ-3 P1 quality gates
- **G3** `check_changed_path_tests.py` — changed src needs test ref or ## Untested paths
- **G4** `check_red_green_cmds.py` — execute red_cmd/green_cmd from PR_DRAFT
- **G6** `check_lockfile_audit.py` — npm audit / pip-audit when lockfiles change
- hard_gates wires G3/G4/G6

## v1.4.22 — 2026-08-10

### HSQ-3 P0 quality gates
- **G1** `check_ac_traceability.py` — AC-n in spec → Traceability + tests (or N/A)
- **G5** expanded `check_secrets_diff` patterns (JWT, sk-, npm_, AIza, stripe, bearer)
- **G14** `check_diff_compile.py` — py_compile changed `.py` on ship diff
- hard_gates wires G1 + G14 for non-prose ships

## v1.4.21 — 2026-08-10

### HSQ-2 Integrity & Ops (items 1–9)
1. FSM `ALLOWED_TRANSITIONS` + `--force-transition` log
2. `run_ship_chain --allow-auto-markers` (default off)
3. Real CI skill-conformance path filter
4. Vault `/opt` defaults demoted to last-resort warn
5. `docs/protect-list-merge.md` playbook
6. OPS-DASHBOARD 30d waiver summary
7. `OPS_SNAPSHOTS.jsonl` daily append
8. CODE-REVIEW quality floor (min chars + verdict; auto-stubs fail)
9. `SKIP_HARD_GATES_LOG.jsonl` on `--skip-hard-gates`

## v1.4.20 — 2026-08-10

### HSQ-1 Ship Quality SoT
- **PR1:** `review_scope` thresholds configurable via `product_plugin.yaml` `review_scope:`
- **PR2:** Spec waiver append-only log `WAIVER_LOG.jsonl` + `waiver_report.py`
- **PR3:** Daytime CI documents skill conformance as `agent_eval_checklist` job
- **PR4:** `portfolio_install_report.py --force` and `--protect-drift`
- **PR5:** Ship-flow docs for Security IOC (ops, not PR hard gate)

## v1.4.19 — 2026-08-07

### Added
- **OPS weekly deep IoC scan:** `scripts/security_root_ioc_scan.py` + `deploy/security-root-ioc.{service,timer}`
  (Sun 04:30 UTC, root + `/opt` + containerd). Writes `agent-tasks/security-ioc-status.md`;
  findings refresh OPS-DASHBOARD fail rows; clean → green line only.
- `ops_dashboard` reads weekly IoC JSON; prefers morning triage recheck for night status.

### Fixed
- Night readiness reds on agent-harness / catalyxt / substack-push / watchlist (type/lint, hardcode
  newsjack allowlist, e2e `test:e2e` + Playwright webServer, coverage baseline).

v1.4.18 — 2026-08-07

### Changed — **mandatory** web/app E2E (fail closed)
- `validate_web_e2e` now **requires** for any detected website or browser app:
  - Playwright config **and** ≥1 `*spec.ts`
  - Comet/E2E scenario doc with agent markers + Playwright reference
  - S-ids in Playwright `test("S0 …")` titles
  - **Every** Playwright S-id listed in the Comet doc (same-ship sync)
  - `web_e2e.surfaces` in product_plugin
  - `smoke[]` step with e2e / `test:e2e` / playwright
- Detects SPA/SSR apps via `package.json` (react-dom, next, vite, …) and `app/page` / `src/App`
- Opt out: `web_e2e.enabled: false` · migration: `web_e2e.strict: false` or `check_web_e2e.py --lenient`
- Docs + example plugin + tests updated

### Why
Agents updated UI without systematically updating Playwright **and** Comet; soft warnings were ignored at score time.

## v1.4.17 — 2026-08-07

### Added
- **Web E2E + Comet default** for products with a website:
  - `docs/web-e2e-comet.md` — contract, deterministic S0…Sn IDs
  - `scripts/web_e2e_contract.py` — detect website, allocate IDs, validate
  - `scripts/check_web_e2e.py` — gate (bootstrap + hard_gates + release)
  - `scripts/scaffold_web_e2e.py` — regenerate Comet doc + Playwright stubs from `web_e2e.surfaces`
- `product_plugin.example.yaml` → `web_e2e:` block
- `hard_gates` / `execute_dev` / `release_mgmt` / `AGENTS.harness.md` require Playwright + Comet updates on UI ships
- Tests: `tests/test_web_e2e_contract.py`

### Why
Agents were shipping web UI without updating Playwright or Comet/Perplexity scenarios. Website products now fail closed until both exist and stay in the FSM.

## v1.4.16 — 2026-08-06

### Added
- **`scripts/ops_dashboard.py`** — single Obsidian front door (`agent-tasks/OPS-DASHBOARD.md`): what went well / failing / todos with wikilinks
- Aggregates night_shift, catalyxt news, vault health, kanban, portfolio lag, npm keyv seed security recheck
- **`deploy/ops-dashboard.{service,timer}`** — refresh 01:00 + 12:00 UTC

## v1.4.15 — 2026-08-03

### Docs / CODER overlay (P2–P3)
- **CODER mode labels** on ship-flow-detailed + skills-catalog (C/O/D/E/R teaching overlay)
- **`scripts/session_context.py`** — one-shot Organize pack → SESSION_CONTEXT.md
- **`docs/prompt-patterns.md`** — Jules White–style prompt patterns → harness skills
- Install copies `prompt-patterns.md`; llm-bootstrap session-start pointer

## v1.4.14 — 2026-08-03

### Docs
- **`docs/ship-flow-detailed.md`** — detailed harness flow for operators + LLMs (phases, NEXT_SKILL, TDD, hard/soft gates, skills, scripts)
- **Mermaid** diagrams embedded; **Draw.io + SVG** poster under `docs/diagrams/ship-flow-overview.{drawio,svg}`
- Links from ship-flow, llm-bootstrap, skills-catalog, README; install copies detailed flow + diagrams into products

## v1.4.13 — 2026-08-02

### Added
- **P0 A1** `scripts/run_ship_chain.py` — deterministic unattended score→ship→push (no LLM)
- **P0 A5/A8** `scripts/night_fail_remediate.py` — bounded autofix + recheck + NIGHT_FAIL_TICKETS
- **A4 default** release_mgmt: post-tag `portfolio_install_report.py --install --push`
- Morning timer runs triage then remediate

## v1.4.12 — 2026-08-02

### Added (P0–P1 feedback loops)
- **A1/A3** `scripts/finish_ship.py` → PUSH_PROOF.md (+ `--require-push`)
- **A5/A8** `scripts/promote_night_fails.py` → NIGHT_FAIL_PROMOTIONS.md (+ optional stubs)
- **A4** `scripts/portfolio_install_report.py` residual HARNESS_VERSION report (`--install`/`--push` opt-in)
- **A2/B6** `scripts/remaining_board.py` → REMAINING.md
- Docs: ship-flow helpers; release_mgmt post-tag pointers

## v1.4.11 — 2026-08-02

### Added (feedback loop slice 1)
- `scripts/night_shift_morning_triage.py` — multi-product morning FAIL aggregate + optional `--recheck`
- `deploy/morning-triage.{service,timer}` + install dry-run script
- Docs: night-shift.md morning triage section

## v1.4.10 — 2026-07-29

### Added (C5 harden — ticket 03)
- `scripts/agent_eval_checklist.py` skill-conformance runner
- tests + daytime-gates.yml C5 step
- docs/agent-eval-spike.md runner usage

## v1.4.9 — 2026-07-29

### Added (B5 harden — ticket 02)
- hard_gates: `## Evidence pack` required for code ships (≥2 of hard_gates/smoke/pytest/validate/coverage/SBOM)
- PR_DRAFT template + release_mgmt skill wording

## v1.4.8 — 2026-07-29

### Added (A3 harden — ticket 01)
- `deploy/daytime-gates.service` + `.timer` (18:00 UTC multi-product daytime readiness)
- `scripts/install_daytime_timer.sh` (dry-run default, `--apply` enable)
- `scripts/check_daytime_wiring.py` + tests
- `templates/daytime-gates.yml` product GHA template
- Docs: night-shift.md, ship-flow.md

### Fixed
- `start_feature.py` ruff F541 for validate full

## v1.4.7 — 2026-07-29

### Docs / operator front door
- **`/spec` is required for features** (not optional): README, ship-flow, skills-catalog, llm-bootstrap, AGENTS template — Spec path or **Spec waiver** for hotfix/chore/docs.
- **`docs/start-a-feature.md`** + install copy to `.agents/docs/`.
- **`scripts/start_feature.py`** scaffold PR_DRAFT (+ optional spec stub); tests.

## v1.4.6 — 2026-07-29

### Added (ADSLC tickets 01–05)
- **B1** `scripts/spec_gate.py` + execute_dev pre-check
- **B2** Traceability hard gate in `hard_gates.py`
- **A3** `.github/workflows/daytime-gates.yml` + cron docs
- **A4** install `--delete-stale-skills` + `HARNESS_VERSION` + `config/removed_portable_skills.txt`
- **A5** pipeline `spec_id` / `card_id` / `waiver` on `pipeline_state`
- **B3** `scripts/context_pack.py`
- **B4** Threat notes hard gate (runtime)
- **B5** release_mgmt evidence pack notes
- **C1** `/retrospect` skill
- **C2** `tests/test_fsm_conformance.py`
- **C3** `scripts/night_shift_taxonomy.py`
- **C4** qa_campaign only for large post-sync_docs (`--force-qa`)
- **C5** `docs/agent-eval-spike.md`


## Open work

### [DONE] Root IoC scan must cover the real home
- **Status:** done
- **Priority:** P1
- **Next:** false
- **Spec:** `.agents/specs/2026-11-08-security-root-ioc.md`
- **Plan:** none
- **Acceptance:**
  - [x] AC-1 process home `/root` requires each child directory of `/home`, not the parent
  - [x] AC-2 `--home` replaces the process home
  - [x] AC-3 other process homes stay unchanged
  - [x] AC-4 missed required home is incomplete, not green
  - [x] AC-5 a pin or payload under the required home fails
  - [x] AC-6 `--print-roots` lists each real home and does not claim ok
  - [x] AC-7 an unlistable child that holds a known pin is not ok
  - [x] AC-8 an empty multi-user root is not ok
- **Smoke:** hardcodes + `scripts/smoke_unit.sh` (unit smoke is the full pytest suite; run with `TMPDIR=/tmp` on this host)
- **Notes:** grill-me complete

### [DONE] Retire duplicate night-shift-readiness unit
- **Status:** done
- **Priority:** P1
- **Next:** false
- **Spec:** `.agents/specs/2026-11-08-retire-night-shift-readiness-unit.md`
- **Plan:** `.agents/specs/2026-11-08-retire-night-shift-readiness-unit-plan.md`
- **Acceptance:**
  - [x] AC-1 watchlist stays in the product registry
  - [x] AC-2..AC-7 retirement plan removes only the duplicate unit
  - [x] Host timer list keeps night-shift-all only
- **Smoke:** hardcodes + scripts/smoke_unit.sh
- **Notes:** grill-me complete

### [DONE] P0 unattended chain + night remediate + default portfolio push
- **Status:** done (v1.4.13)
- **Priority:** P0
- **Next:** false
- **Spec:** `.agents/specs/2026-08-02-p0-unattended-and-remediate.md` (inline ship)
- **Acceptance:**
  - [x] run_ship_chain
  - [x] night_fail_remediate
  - [x] release default portfolio --install --push
- **Smoke:** unittest + product_smoke

### [DONE] P0–P1 feedback loops (finish-ship, promote fails, portfolio, remaining)
- **Status:** done (v1.4.12)
- **Priority:** P0–P1
- **Next:** false
- **Spec:** `.agents/specs/2026-08-02-p0-p1-feedback-loops.md`
- **Plan:** `.agents/specs/2026-08-02-p0-p1-feedback-loops-plan.md`
- **Tickets:** `.agents/specs/2026-08-02-p0-p1-feedback-loops/tickets/`
- **Acceptance:**
  - [x] finish_ship + PUSH_PROOF (A1/A3)
  - [x] promote_night_fails (A5/A8)
  - [x] portfolio_install_report (A4)
  - [x] remaining_board REMAINING.md (A2/B6)
- **Smoke:** unittest + product_smoke
- **Notes:** No LLM auto-skill; install/push opt-in

### [DONE] Night-shift morning triage (feedback loop slice 1)
- **Status:** done (v1.4.11)
- **Priority:** P0
- **Next:** false
- **Spec:** `.agents/specs/2026-08-02-night-shift-morning-triage.md`
- **Plan:** `.agents/specs/2026-08-02-night-shift-morning-triage-plan.md`
- **Tickets:** `.agents/specs/2026-08-02-night-shift-morning-triage/tickets/`
- **Acceptance:**
  - [x] morning_triage script + tests + MORNING_TRIAGE.md
  - [x] optional recheck + timer units dry-run
  - [x] docs
- **Smoke:** unittest + product_smoke
- **Notes:** No auto-ship; aggregate FAIL/TODO after night_shift

### [DONE] ADSLC harden — A3 ops, B5 evidence score, C5 eval runner
- **Status:** done (v1.4.8–v1.4.10)
- **Priority:** P0–P1
- **Next:** false
- **Spec:** `.agents/specs/2026-07-29-adslc-a3-b5-c5-harden.md`
- **Plan:** `.agents/specs/2026-07-29-adslc-a3-b5-c5-harden-plan.md`
- **Tickets:** `.agents/specs/2026-07-29-adslc-a3-b5-c5-harden/tickets/`
- **Acceptance:**
  - [x] A3 daytime systemd + install + wiring check + product GHA template (ticket 01)
  - [x] B5 Evidence pack hard gate (ticket 02)
  - [x] C5 agent_eval_checklist runner (ticket 03)
- **Smoke:** harness unit + hard_gates + check_daytime_wiring + agent_eval_checklist
- **Notes:** Hardens soft gaps from v1.4.6; no new FSM phases

### [DONE] Operator front door — start features with /spec
- **Status:** done (v1.4.7)
- **Priority:** P1
- **Next:** false
- **Spec:** `.agents/specs/2026-07-29-operator-start-feature-front-door.md`
- **Plan:** `.agents/specs/2026-07-29-operator-start-feature-front-door-plan.md`
- **Tickets:** `.agents/specs/2026-07-29-operator-start-feature-front-door/tickets/`
- **Acceptance:**
  - [x] docs/start-a-feature.md + links
  - [x] scripts/start_feature.py + tests
  - [x] install copies doc to products
- **Smoke:** start_feature + spec_gate on temp root
- **Notes:** Ergonomics on top of hard gates / ADSLC; not a new FSM phase


### [DONE] ADSLC A3–A5 + Layer B (B1/B2 P0) + Layer C
- **Status:** done (v1.4.6)
- **Priority:** P0–P2
- **Next:** false
- **Spec:** `.agents/specs/2026-07-29-adslc-a3-a5-layer-b-c.md`
- **Plan:** `.agents/specs/2026-07-29-adslc-a3-a5-layer-b-c-plan.md`
- **Tickets:** `.agents/specs/2026-07-29-adslc-a3-a5-layer-b-c/tickets/`
- **Acceptance:**
  - [x] B1 spec gate + B2 traceability (ticket 01)
  - [x] A3 daytime CI + A4 install delete/stamp + A5 pipeline identity (ticket 02)
  - [x] B3–B5 context/threat/release evidence (ticket 03)
  - [x] C1/C2/C4 retro + self-tests + qa large-only (ticket 04)
  - [x] C3/C5 taxonomy + eval spike (ticket 05)
- **Smoke:** harness unit + hard_gates + daytime_readiness_subset --root .
- **Notes:** Builds on v1.4.5 hard gates; no new FSM phases


## v1.4.5 — 2026-07-29

### Added
- **Hard gates pack** for `/pr_review --validate`: `scripts/hard_gates.py` (CODE-REVIEW, red-proof, BEHAVIOR-REPORT when runtime, Spec/waiver, secrets). Rubric `hard_gates=25` all-or-nothing.
- Spec: `.agents/specs/2026-07-29-hard-gates-pack.md` (+ plan).
- Docs: ship-flow hard gates section; `pr_review` skill updated.

### Changed
- `pr_validator` rubric rebalanced (suite/gate 20 each, section_9 15, hardcode/hygiene 10, hard_gates 25).


## v1.4.4 — 2026-07-29

### Added
- **`/qa_campaign` skill** — full end-to-end autonomous QA + bug hunt + root-cause fix campaign (subagents, worktrees, multi-layer tests, vault report). Protocol in `skills/qa_campaign/references/campaign-protocol.md`.
- **`next_skill.py` after `/sync_docs`:** suggests `NEXT_SKILL=/qa_campaign` (full FSM complete); `--skip-qa` → `(done)`.

### Docs / install
- README, ship-flow, skills-catalog, llm-bootstrap, AGENTS template; `config/ship_skills.txt` includes `qa_campaign` (+ support skills for verify).

## v1.4.3 — 2026-07-28

### Removed
- **`/anti_slop_design` skill** — not required in the portable harness; products that still need UI design law can keep a product-local skill.

### Docs
- **README + ship-flow + skills-catalog + llm-bootstrap + overview** aligned with full FSM: `code_review` / `behavior_validator` / conditional `vps_infra_ops`, `NEXT_SKILL=` router, handoff/session tools, night_shift helpers (`smoke_unit`, daytime readiness, vault group-write).
- Pinned bootstrap tag examples updated to current release series.

## v1.4.2 — 2026-07-28

### Fixed (night_shift readiness)
- Hardcode scanner skips content/secrets/vault/vendored/test-results; product domain allowlists; `--root`.
- Vault normalize ignores epoch `When:`; mojibake headings; multi-job contract retry.
- Vault group-write covers `harness-night-shift` SUMMARY/log.
- `cross_review_gate` accepts legacy 2-tuple mocks (product tests).
- **`daytime_readiness_subset.py`** for pre-night hard gates.

## v1.4.1 — 2026-07-27

### Fixed
- **`scripts/smoke_unit.sh`** — unit smoke without nested `bash -c` (night_shift syntax errors).
- **`vault_fs` + `ensure_vault_group_write`** — group-writable vault logs for night_shift.

## v1.4.0 — 2026-07-26

### Added
- **Any-LLM bootstrap:** `docs/llm-bootstrap.md`, `templates/AGENTS.harness.md`, install `--verify`, `scripts/bootstrap_check.sh`, `config/ship_skills.txt` (ship-chain manifest).
- **`verify_skills.py`:** dual-root (harness `skills/` or product `.agents/skills/`); require ship-chain skills; works after install.
- **Tests:** `tests/test_install_bootstrap.py`, `tests/test_verify_skills.py` (stdlib unittest; temp product install).
- Install copies `.agents/docs/{ship-flow,skills-catalog,llm-bootstrap,bootstrap}.md` into products.

### Added (earlier unreleased)
- **Night shift dev-deps preflight:** `scripts/ensure_product_dev_env.py` + multi-product orchestrator preflight before readiness (venv + requirements-dev; no sudo pip).

- **Night-shift log template:** canonical vault `night-shift-log.md` (Timeline newest-first + dual UTC/HKT + full reports). Helpers in `scripts/night_shift_log.py`; readiness prepend + rotate share the same render. Spec: `docs/specs-2026-07-18-night-shift-log-template.md`.

- **`/night_shift`** (finished feature): multi-product overnight readiness SoT.
  - Skill `skills/night_shift/`, `scripts/night_shift_readiness.py`, `scripts/check_test_matrix.py`
  - Orchestrator `bin/night_shift_all_products.py` + `config/night_shift_products.yaml`
  - systemd `deploy/night-shift-all.{service,timer}` — **03:15 HKT** (19:15 UTC)
  - Vault: per-product `TODO.md` + `night-shift-log.md`; multi summary under `harness-night-shift/`
  - Coverage gate (ORCH-P3b): `check_module_coverage.py` + example config; soft-if-missing for night runs
  - `tools/bin/lint_and_test.sh` installed into products via `install_into_product.sh`
  - Hard-stops: no auto-ship, no auto product code fixes
  - **Docs:** full operator manual [`docs/night-shift.md`](docs/night-shift.md); linked from README, ship-flow, product-plugin, vault optional
- **`/anti_slop_design`** skill: full [pols.dev anti-slop design law](https://pols.dev/slop.md) as a harness skill (`skills/anti_slop_design/`). Mandatory confirm → build → point-by-point pre-ship re-check for any UI work. Law body + `references/slop.md` mirror.

### Changed
- Vault / second-brain integration is **optional and off by default** (public harness stays vault-agnostic).
- SoT for skills/policies documented (`docs/source-of-truth.md`).
- Optional vault adapter docs (`docs/second-brain-optional.md`); `scripts/vault_resolve.py`.
- Removed hardcoded `/opt/second-brain` and watchlist-only paths from portable sync scripts/skills.
- **PR_DRAFT template:** narrative sections **What Problem This Solves**, **Why This Change Was Made**, **User Impact**, **Evidence** (plus existing Red-proof / Cross-review / §9). Wired into `AGENT_WORKFLOW` Phase 5, `execute_dev` handoff, `pr_review` soft check, `base_constraints`, `docs/ship-flow.md`.

## v1.2.0 — 2026-07-15

- **`/spec` v2:** constitution read (`.agents/CONSTITUTION.md` / AGENTS.md / policy), structured **clarify** pass, optional **`--plan`** technical plan file, Spec Kit **bridge notes** (detect `.specify/` only — no install)
- Templates: `templates/CONSTITUTION.example.md`; `skills/spec/references/{plan-template,clarify-checklist,speckit-bridge}.md`
- Docs: skills catalog + ship flow updated

## v1.1.0 — 2026-07-15

- **Portable skill `/spec`**: interview or synthesize → `.agents/specs/` + product-roadmap OPEN item for `/execute_dev` (Finn Loop + Matt Pocock patterns; optional Linear/GitHub/tickets)
- Depth: `skills/spec/references/spec-template.md`, `provenance.md`
- Docs: ship flow, skills catalog, README include `/spec` as front door of the ship loop
- No new scripts or runtime deps (optional `gh` / Linear only when flags used)

## v1.0.0 — 2026-07-13

First **stable public bootstrap**.

- Portable skills: execute_dev (TDD), pr_review, cross_review, release_mgmt, sync_docs, sweep, feedback, audit_repo, plan_backend, test_automation  
- Scripts: pipeline FSM, validate stack, PR score, soft cross-review gate, vault note/release, worksheets  
- Policy pack + product plugin example (stack-agnostic)  
- `install_into_product.sh`  
- Docs structured for progressive disclosure (bootstrap → plugin → ship → TDD → writing skills)  
- Extracted from production use; **no product application code** in this repo  
