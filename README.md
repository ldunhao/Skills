# Multi-Agent Engineering Skills

Single-source-of-truth `SKILL.md` library, lean global routers, native subagents, deterministic preflight scripts, and skill hygiene tooling for **Claude Code**, **Codex**, and **Antigravity**.

Built around H2 2026 production AI engineering practices (Anthropic, OpenAI, Vercel, Uber, Stripe, Netflix, GitHub):
- **Minimal global routers (<80 lines):** zero linter-as-prose bloat; style rules live in project-scoped `.claude/rules/` and deterministic hooks.
- **Zero explanatory comments & anti-bias review:** agents never add narrative/inline/TODO comments that rot or bias future models (only functional compiler/runtime directives or explicit repo doc mandates), and `plan-reviewer`/`reviewer`/`security-reviewer` **always run in fresh isolated contexts** (never forked) on raw untruncated diffs.
- **Simple-first planning with justified escalation:** plans default to the simplest synchronous design; complex patterns (async/queues, dual-write/outbox, extra layers) are never added silently — agents ask first explaining the concrete risk/reason, and `plan-reviewer` blocks unapproved over-engineering.
- **Native execution + adaptive 3-level parallelism:** native subagent model tiering (`haiku` / `sonnet` / `opus` or Codex family tiers) preserves prompt caching; fast-path single loop for small edits, file-disjoint parallel slices + parallel validation (max 2 fix rounds) for medium features, and multi-worktree parallel waves (up to 4 workers) for multi-task flows.
- **Deterministic pre-hydration:** zero-dep Node.js scripts collect GitLab MR/CI/worktree state in one compact JSON payload instead of burning LLM turns on serial CLI/MCP loops.
- **Skills as tested software:** deterministic Skill Linter (`scripts/lint-skills.mjs`), trigger/ablation evals (`evals/`), and friction logging (`/log-papercut`).

## Modules

### `workflow/`
| Skill | Path | Purpose |
| :--- | :--- | :--- |
| **`implement`** | [`workflow/implement/SKILL.md`](workflow/implement/SKILL.md) | Adaptive 3-level coding pipeline (fast-path, parallel disjoint slices + parallel validation, or worktree waves; cap 2 retries). |
| **`planner`** | [`workflow/planner/SKILL.md`](workflow/planner/SKILL.md) | Read-only planning with adaptive `grill-me` intake on large/ambiguous tasks, parallel discovery, and fresh isolated `plan-reviewer`. |
| **`spec-driven`** | [`workflow/spec-driven/SKILL.md`](workflow/spec-driven/SKILL.md) | Strictly opt-in Phase 0 specification gate (adaptive `grill-me` + confirmed ACs) plugging into `implement` + independent AC audit. |
| **`log-papercut`** | [`workflow/log-papercut/SKILL.md`](workflow/log-papercut/SKILL.md) | Logs agent workflow friction into `~/.agents/papercuts.jsonl` for continuous skill hardening. |

### `architecture/`
| Skill | Path | Purpose |
| :--- | :--- | :--- |
| **`arch-audit`** | [`architecture/arch-audit/SKILL.md`](architecture/arch-audit/SKILL.md) | Consolidated read-only backend/frontend architecture audit + optional `--plan` phased migration roadmap with approval gate. |

### `backlog/` (Notion + GitLab + Worktrees)
| Skill | Path | Purpose |
| :--- | :--- | :--- |
| **`notion-backlog`** | [`backlog/notion-backlog/SKILL.md`](backlog/notion-backlog/SKILL.md) | Lean router for Notion-backed backlog, modularized `references/`, `worktree.js` contract, and `scripts/gitlab-preflight.mjs`. |
| **`divide-and-conquer`** | [`backlog/divide-and-conquer/SKILL.md`](backlog/divide-and-conquer/SKILL.md) | Company-agnostic decomposition of an idea (+ optional configured issue tracker) into 1 self-contained Notion card per repo. |
| **`notion-next-task`** | [`backlog/notion-next-task/SKILL.md`](backlog/notion-next-task/SKILL.md) | Picks and delivers the next ready task (or `--wave` up to 4 parallel workers) as a Draft GitLab MR. |
| **`notion-review`** | [`backlog/notion-review/SKILL.md`](backlog/notion-review/SKILL.md) | Batch pre-hydrated (`gitlab-preflight.mjs`) parallel review of open MRs with locked per-worktree fixes. |

### `learning/`
| Skill | Path | Purpose |
| :--- | :--- | :--- |
| **`learn-topic`** | [`learning/learn-topic/SKILL.md`](learning/learn-topic/SKILL.md) | Concise explanation + up to 3 escalating Q&A rounds on any engineering topic. |
| **`learn-from-codebase`** | [`learning/learn-from-codebase/SKILL.md`](learning/learn-from-codebase/SKILL.md) | Codebase-grounded concept explanation using read-only discovery + Q&A rounds. |
| **`learn-video`** | [`learning/learn-video/SKILL.md`](learning/learn-video/SKILL.md) | Narrated, word-synced 1080p animated video pipeline on Google Colab Pro (with local fallback). |

### `configs/`
- [`configs/claude/CLAUDE.md`](configs/claude/CLAUDE.md) & [`configs/claude/agents/`](configs/claude/agents/) — lean global router (<50 lines) + 8 native Claude Code subagents (`haiku` / `sonnet` / `opus`).
- [`configs/codex/AGENTS.md`](configs/codex/AGENTS.md) & [`configs/codex/model-mapping.md`](configs/codex/model-mapping.md) — aligned Codex global router + tier mapping & optional `--cross-model` guide.
- [`configs/project-templates/`](configs/project-templates/) — optional project-scoped `.claude/rules/code-style.md` (Object Calisthenics + spacing, no automatic Boy Scout Rule) and deterministic `hooks-example.json`.

## Installing

### 1. Quick install via `npx skills` (recommended — works across Claude Code, Codex, Cursor, Antigravity)

```bash
# List all available skills
npx skills@latest add ldunhao/Skills --list

# Interactive install (choose skills & target agents)
npx skills@latest add ldunhao/Skills

# Install a single skill directly
npx skills@latest add ldunhao/Skills --skill planner
npx skills@latest add ldunhao/Skills --skill implement
```

### 2. Claude Code Plugin (skills + 8 native subagents)

```bash
claude plugin marketplace add ldunhao/Skills
claude plugin install ldunhao-skills@ldunhao-skills
```

### 3. Local clone + global configs (`CLAUDE.md`, `AGENTS.md`, `agents/*.md`)

`npx skills` installs skill folders only. To also install the lean global `CLAUDE.md`, `AGENTS.md`, and native subagents via symlinks (with automatic `.bak.<timestamp>` backups):

```bash
# Preview changes without modifying disk
./install.sh --dry-run

# Install all skill modules (default: --all)
./install.sh

# Install specific module(s) only
./install.sh --workflow --backlog

# Also install global CLAUDE.md, AGENTS.md, and Claude agents/*.md
./install.sh --with-configs

# Uninstall managed symlinks
./install.sh --uninstall
```

## Quality Checks & Evals

```bash
# Static Skill Linter (budgets, guards, error-recovery tables, leak checks)
node scripts/lint-skills.mjs

# Unit tests for linter & GitLab preflight helper
node --test scripts/test-lint-skills.mjs backlog/notion-backlog/scripts/test-gitlab-preflight.mjs
```

See [`evals/README.md`](evals/README.md) for trigger and ablation eval suites.

## License

MIT — see [`LICENSE`](LICENSE).
