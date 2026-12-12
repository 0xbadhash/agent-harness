# First-class git worktree support

- **Product:** agent-harness
- **Created:** 2026-12-12
- **Status:** ready-for-agent
- **Priority:** P1
- **Roadmap:** CHANGELOG.md
- **Plan:** `.agents/specs/2026-12-12-git-worktree-isolation-plan.md`
- **Tickets:** `.agents/specs/2026-12-12-git-worktree-isolation/tickets`
- **Tracker:** local
- **Constitution:** AGENTS.md
- **Grill-me:** complete
- **Door:** two-way
- **Surface:** internal
- **Feature flag:** not-applicable (opt-in CLI/script tooling; no always-on runtime change)
- **Prototype:** none
- **Prototype verdict:** not-applicable (clear git worktree CLI contract)

## Problem Statement

Running multiple AI coding agents (or coding manually while an agent edits) in a single git checkout causes file, index, build, and branch-switch collisions. `agent-harness` already references git worktrees in `skills/qa_campaign/` and `scripts/run_tickets.py`, but lacks a deterministic lifecycle CLI and has live bugs in linked worktrees (`check_hardcodes.py` checking `.git.is_dir()`, `product_venv.py` missing the main `.venv`, and `check_comment_audit.py` scanning `.agents/`).

## Solution

Add `scripts/worktree.py` (`add`, `list`, `env`, `merge`, `remove`, `prune`, `bootstrap`), fix linked-worktree compatibility in `check_hardcodes.py`, `product_venv.py`, and `check_comment_audit.py`, add optional `worktree:` configuration to `product_plugin.py`, and wire `--worktree` into `start_feature.py` and `run_tickets.py`.

## User Stories

1. As an operator, I want `scripts/worktree.py add <slug>` to create an isolated worktree with `.env` copied, fresh `pipeline.json`, and unique port offsets so parallel agents do not collide.
2. As an operator, I want `scripts/worktree.py merge <target>` and `remove <target>` to fail closed on dirty trees or unmerged commits and clean up cleanly.
3. As an agent, I want `product_venv.py` and `check_hardcodes.py` to work inside linked worktrees without extra setup.

## Implementation Decisions

- **Reserved decisions:** `multi-agent-runtime` remains a non-goal in `harness.manifest.yaml`; no background daemon or agent loop is added.
- **Delegated decisions:** CLI subcommand names, `worktree.json` schema, slot allocation algorithm, and `product_plugin.yaml` `worktree:` keys.

## Testing Decisions

- External behavior only: real temporary git repositories exercising `add`, `list --stale`, `env`, `merge` (including conflict abort), `remove` guards, `prune`, `start_feature.py --worktree`, `run_tickets._worktree`, `product_venv.py` fallback, and `check_hardcodes._default_root()`.

## Acceptance Criteria

- [ ] AC-1: `check_hardcodes.py`, `product_venv.py`, and `check_comment_audit.py` work cleanly inside linked git worktrees.
- [ ] AC-2: `scripts/worktree.py` implements `add`, `list`, `env`, `merge`, `remove`, `prune`, and `bootstrap` handling branch collisions, untracked file hydration + isolated `pipeline.json`, and deterministic slot/port offsets.
- [ ] AC-3: `product_plugin.py` and `product_plugin.example.yaml` support the optional `worktree:` section without PyYAML.
- [ ] AC-4: `run_tickets.py` and `start_feature.py --worktree` use `worktree.create_worktree` and inject `worktree.json` env vars.
- [ ] AC-5: `docs/worktrees.md`, `skills/sweep/SKILL.md`, `skills/qa_campaign/`, `install_into_product.sh`, and `harness.manifest.yaml` are updated and all tests/gates pass.

## Out of Scope

- `multi-agent-runtime` / owning an inference or agent orchestration loop.

## Grill-me

**Status:** complete
**Date:** 2026-12-12

### G1 Outcome
- Q: What outcome does the operator get?
  - A: Isolated per-task git worktrees with hydrated `.env`, fresh `pipeline.json`, unique port offsets, and safe merge/cleanup.

### G2 Non-goal / kill
- Q: What is explicitly out?
  - A: Building a multi-agent runtime or daemon; `agent-harness` stays a deterministic CLI/skills kit.

### G3 Wrong product
- Q: Could this be solved outside the harness?
  - A: Raw `git worktree` leaves `.env`, `.venv`, `pipeline.json`, and port isolation unsolved for every product.

### G4 Cheapest alternative
- Q: Why not just document `git worktree add`?
  - A: Documentation alone does not fix `check_hardcodes.py`, `product_venv.py`, `run_tickets.py`, or `pipeline.json` isolation.

### G5 Abuse / failure
- Q: How could this fail?
  - A: Path traversal in `copy_files`, silent data loss on `remove`, or dirtying `main` on merge conflict; all are blocked fail-closed.

### G6 Verify
- Q: How is it verified?
  - A: `tests/test_worktree.py`, `tests/test_product_venv.py`, `ruff`, `mypy`, and `validate.py full`.

### G7 Priority
- Q: Why now?
  - A: Parallel agent runs and `/qa_campaign` already instruct agents to use worktrees.

### Pain ranking

1. `product_venv.py` and `check_hardcodes.py` failing in linked worktrees.
2. Parallel agents clobbering `.agents/state/pipeline.json` and ports.
3. Manual `git worktree` cleanup leaving stale branches or losing uncommitted work.

## Clarifications

### 2026-12-12
- Q: Should `worktree.py` symlink `.venv`?
  - A: No; `product_venv.py` falls back to the main checkout's `.venv` automatically.

## Handoff

- Next: `/execute_dev` → `/code_review` → `/cross_review` → `/behavior_validator` → `/pr_review --validate` → `/release_mgmt` (`v1.5.11`) → `/sync_docs`
