# agent-harness

<!-- CURRENT_RELEASE -->
**Current release:** `v1.5.10` (docs synced via `/sync_docs`)
<!-- /CURRENT_RELEASE -->


**Reusable agent workflows for shipping software.**  
Not a framework. Not an app stack. A small set of **skills**, **scripts**, and **policy** you install into *any* product repo so the agent follows the same process every time.

> A prompt is a one-time instruction.  
> A **skill** is a reusable workflow file the agent loads when the task matches.  
> This repo is a **harness**: the skills + ship pipeline that sit beside your product—never inside another product’s domain code.

**Tech stack is not prescribed.** Python, TypeScript, Go, Rust, PHP—whatever you choose is declared at **bootstrap** in the product plugin. The harness only cares about: tests exist, gates pass, releases are intentional.

---

## Quickstart (2 minutes)

```bash
# 1. Clone the harness (once per machine)
git clone https://github.com/0xbadhash/agent-harness.git
export AGENTS_HARNESS_ROOT="$PWD/agent-harness"   # or install path

# 2. Create or open a product repo
mkdir my-product && cd my-product && git init

# 3. Install the harness into that product (+ verify ship skills)
"$AGENTS_HARNESS_ROOT/install_into_product.sh" . --verify

# 4. Bootstrap product identity + stack (edit the generated file)
$EDITOR .agents/product_plugin.yaml

# 5. Optional health check later
bash scripts/bootstrap_check.sh
python3 scripts/verify_skills.py
```

Then open the product in **any** coding LLM and ship:

1. **Start features with `/spec`** (required for code work — or an explicit **Spec waiver** for hotfix/chore/docs). Grill-me interview is **mandatory by default** (answer questions; do not skip to invent product).  
n**Outer loop (large ships):** plan + PLAN_REVIEW (+ tickets if sequence ≥4). See [docs/outer-loop-playbook.md](docs/outer-loop-playbook.md).
   Guide: **[docs/start-a-feature.md](docs/start-a-feature.md)** · scaffold: `python3 scripts/start_feature.py --slug my-feature --write-spec-stub`
2. `/execute_dev` → follow **`NEXT_SKILL=`** (`/code_review` → … → `/pr_review --validate` → `/release_mgmt` → `/sync_docs`).

**Any LLM bootstrap:** [docs/llm-bootstrap.md](docs/llm-bootstrap.md)  
**Full FSM map:** [docs/ship-flow.md](docs/ship-flow.md)  
**Detailed flow (skills · gates · TDD · Mermaid/SVG):** [docs/ship-flow-detailed.md](docs/ship-flow-detailed.md)  
**Start a feature:** [docs/start-a-feature.md](docs/start-a-feature.md)

**Pinned bootstrap:** use a release tag so every product gets a known-good harness:

```bash
git clone --branch v1.4.27 --depth 1 https://github.com/0xbadhash/agent-harness.git
```

---

## Website / browser-app products (mandatory E2E)

If the product has a **website or browser app**, Playwright + Comet/Perplexity scenarios are **fail-closed** (not optional). Detection is automatic unless you opt out.

| Detected when any of… | Examples |
|----------------------|----------|
| `web/`, `index.html`, SPA (`src/App`, `app/page`) | Static lab, Vite/Next app |
| `playwright.config.*` + `e2e/*spec.ts` | Already on Playwright |
| `package.json` browser deps / `test:e2e` | react-dom, next, vite, … |
| `web_e2e.enabled: true` | Explicit |

**Required contract** (`python3 scripts/check_web_e2e.py --root .`):

1. Playwright config **and** ≥1 `*spec.ts`  
2. Comet/E2E doc (`docs/E2E_COMET_SCENARIOS.md`) with agent report markers  
3. Test titles use **S-ids** (`test("S0 smoke …")`) and **every** S-id appears in the Comet doc  
4. `web_e2e.surfaces` in `.agents/product_plugin.yaml`  
5. `smoke[]` includes e2e (e.g. `cmd: [npm, run, test:e2e]`)

This gate runs inside **`hard_gates` / `/pr_review --validate`** and **`/release_mgmt`**. UI ships that skip Playwright or Comet **cannot** score ≥95 or tag.

| Action | Command |
|--------|---------|
| Check | `python3 scripts/check_web_e2e.py --root .` |
| Scaffold stubs | `python3 scripts/scaffold_web_e2e.py --root . --write` |
| Full contract doc | [docs/web-e2e-comet.md](docs/web-e2e-comet.md) |
| **Opt out** (CLI-only product mis-detected) | `web_e2e.enabled: false` in product_plugin |
| Temporary migration | `web_e2e.strict: false` or `check_web_e2e.py --lenient` |

**Install into many products** (portfolio host):

```bash
export AGENTS_HARNESS_ROOT=~/agent-harness
# reinstall lagging products (includes web_e2e scripts)
python3 "$AGENTS_HARNESS_ROOT/scripts/portfolio_install_report.py" --install
# or one product:
"$AGENTS_HARNESS_ROOT/install_into_product.sh" /path/to/product --verify
python3 /path/to/product/scripts/check_web_e2e.py --root /path/to/product
```

---

## What you get

| Piece | Role |
|-------|------|
| **Skills** (`skills/*/SKILL.md`) | On-demand workflows: spec, TDD implement, code/cross/behavior review, PR score, release, sync docs, night readiness, handoff/session tools |
| **Scripts** (`scripts/`) | Deterministic gates: **pipeline FSM** ([ship-flow.md](docs/ship-flow.md)), validate, PR score, `next_skill`, **web E2E/Comet** (`check_web_e2e`), hardcodes, vault writers, daytime readiness |
| **Policy** (`policy/`) | Always-on engineering rules the skills inherit |
| **Product plugin** | *Your* stack, smoke commands, vault path—never hard-coded in the harness |

### What you do **not** get

- A web framework or UI kit  
- A forced language or package manager  
- Another product’s source tree  
- Secrets, hosts, or deploy topology (those stay product-local)


## Source of truth (skills & policies)

**This repository** is the SoT for shared agent **skills** and **policies**.  
Products install a copy via `install_into_product.sh`; re-run install to refresh.

**Script protect (reinstall-safe):** `config/default_protect_scripts.txt` and optional
product `.agents/harness_protect_scripts.txt` list forks that must not be overwritten.
Protect applies **only when the destination file already exists** (fresh install still
gets full harness scripts). Without this, reinstall can clobber product FSM/hardcodes
and break night_shift.


Personal knowledge vaults (e.g. second-brain / Obsidian) are **optional** and **off by default**.  
See `docs/source-of-truth.md` and `docs/second-brain-optional.md`. Never commit host-only vault paths as harness defaults.


---

## Mental model (push vs pull)

```text
┌─────────────────────────────────────────────────────────┐
│  Always-on (push)                                       │
│  policy/  ·  product AGENTS.md  ·  product_plugin.yaml  │
└─────────────────────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│  On demand (pull) — skills                              │
│  /spec  /execute_dev  /code_review  /cross_review       │
│  /behavior_validator  /pr_review  /release_mgmt         │
│  /sync_docs  /night_shift  /handoff  /sweep             │
└─────────────────────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│  Product code (your repo only)                          │
│  src / app / services / …  chosen by you at bootstrap   │
└─────────────────────────────────────────────────────────┘
```

---

## Ship flow

Canonical detail: **[docs/ship-flow.md](docs/ship-flow.md)** (phases + skill branches + `NEXT_SKILL=`).

```text
init
  → /spec                      # REQUIRED for features (or Spec waiver: hotfix|chore|docs-only)
                               # does not change phase, but hard gates / spec_gate require it
  → /execute_dev               # TDD; runs spec_gate; set ready_for_review after reviews
       ├─ prose-only ──────────► /pr_review --validate
       └─ non-prose ──► /code_review
              ├─ large ──► /cross_review
              └─ runtime ► /behavior_validator
                    └──► /pr_review --validate   # only skill → approved|blocked
  → (if required) /vps_infra_ops --verify   # product-owned; phase stays approved
  → /release_mgmt              # smoke + tag → shipped
  → /sync_docs                 # → init
  → /qa_campaign               # optional deep QA if large ship (--force-qa)
```

Router (do not invent the next skill):

```bash
python3 scripts/next_skill.py --after execute_dev --base HEAD~1 --head HEAD
# → NEXT_SKILL=/code_review   (typical)

python3 scripts/next_skill.py --after sync_docs
# → NEXT_SKILL=/qa_campaign   (post full FSM; --skip-qa to finish)
```

Blocked path: `ready_for_review` → `blocked` → `/execute_dev` (remediation) → reviews → `/pr_review` again.

---

## Documentation (start here)

Docs are **progressive**: short skill bodies, deep material only when linked.

| Doc | When to read |
|-----|----------------|
| [docs/overview.md](docs/overview.md) | Architecture & boundaries |
| [docs/bootstrap.md](docs/bootstrap.md) | Clone → install → plugin → first task |
| [docs/product-plugin.md](docs/product-plugin.md) | Stack, smoke, vault (bootstrap choices) |
| [docs/ship-flow.md](docs/ship-flow.md) | FSM, phases, artifacts |
| [docs/worktrees.md](docs/worktrees.md) | Parallel agent worktrees, env/port isolation, merge & cleanup |
| [docs/skills-catalog.md](docs/skills-catalog.md) | Each skill: purpose, when to fire |
| [docs/night-shift.md](docs/night-shift.md) | Overnight readiness, gates, systemd 03:15 HKT, hard-stops |
| [docs/tdd.md](docs/tdd.md) | How `/execute_dev` enforces red→green |
| [docs/writing-skills.md](docs/writing-skills.md) | How to add a skill (Pocock-style minimal) |
| [docs/security.md](docs/security.md) | Third-party skills & secrets |
| [CHANGELOG.md](CHANGELOG.md) | Versions |

---

## Skills catalog (one line each)

Full table: **[docs/skills-catalog.md](docs/skills-catalog.md)**.

| Skill | Job |
|-------|-----|
| `/spec` | **Front door for features** — constitution + **grill-me** + clarify → checkable acceptance (+ plan/tickets); Spec waiver for hotfix/chore/docs |
| `/execute_dev` | One task, **TDD mandatory**; non-prose requires `/code_review` closeout; `NEXT_SKILL=` |
| `/code_review` | P0-first closeout after implement (required unless prose-only) |
| `/cross_review` | Multi-persona + obsolete scan when `NEXT_SKILL` says so |
| `/behavior_validator` | Source-blind behavior contract when runtime surface |
| `/pr_review` | Deterministic score (≥95) → `approved` / `blocked` |
| `/release_mgmt` | Smoke (plugin), version, tag → `shipped` |
| `/sync_docs` | Docs + optional vault release entry → `init` |
| `/qa_campaign` | Post-FSM deep E2E QA + bug hunt + root-cause fixes (suggested after `/sync_docs`) |
| `/night_shift` | Overnight readiness; vault TODO; **no** auto-ship — [night-shift.md](docs/night-shift.md) |
| `/handoff` | Clipboard handoff for a fresh agent |
| `/sweep` | Hygiene + primary obsolete scan |
| `/audit_harness` | Process harness scorecard + policy-gap narrative |
| `/session_viewer` / `/agent_transcript` | **Optional** (not ship_skills) — session HTML / sanitized transcript |

Product-only skills (`/vps_infra_ops`, deploy, host topology) live **in the product repo**, not here.

---

## Updating the harness

```bash
cd "$AGENTS_HARNESS_ROOT" && git pull   # or checkout a newer tag
cd /path/to/product
"$AGENTS_HARNESS_ROOT/install_into_product.sh" .
# commit refreshed scripts/skills in the product if you vendor them
```

---

## Design principles

1. **Skills over prompts** — encode process once; reuse forever.  
2. **Product never owns another product** — plugin + install only.  
3. **Stack at bootstrap** — harness stays language-agnostic.  
4. **Progressive disclosure** — name/description first; full skill when needed.  
5. **Small skills** — one job per `SKILL.md`; link out for depth.  
6. **Deterministic gates** — scripts score; agents don’t freestyle release.  
7. **TDD for code** — red before green in `/execute_dev`.

Inspired by the Agent Skills open format and the “workflow in markdown” approach popularized by engineering skill packs (e.g. composable, failure-mode-driven skills).

---

## License

MIT — see [LICENSE](LICENSE).

## Version

See the **Current release** stamp at the top of this README (and [CHANGELOG.md](CHANGELOG.md)).  
Pin installs with `git clone --branch vX.Y.Z`.
