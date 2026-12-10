# Skill Evals & Continuous Hygiene

Following H2 2026 production engineering standards (Uber, Stripe, Vercel, Anthropic), skills are tested as software — not static prose.

## What is tested

1. **Static Lint (`scripts/lint-skills.mjs`):** runs in <1s locally or in CI to catch line bloat, description-budget overflow, missing `disable-model-invocation: true` guards, duplicate global boilerplate, missing error recovery tables, and accidental company/token leaks.
2. **Trigger Evals (`evals/trigger-evals.json`):** verifies positive triggers (skill activates when expected) and negative triggers (opt-in skills like `spec-driven`, `implement`, `arch-audit`, `divide-and-conquer` NEVER hijack routine prompts).
3. **Ablation Evals (`evals/ablation-evals.json`):** tests **with-skill vs. no-skill** in fresh isolated sessions. If a newer frontier model beats a skill in blind ablation (higher pass rate or lower end-to-end token cost), retire or shrink the skill.

## Running locally

```bash
# 1. Deterministic static lint + helper unit tests
node scripts/lint-skills.mjs
node --test scripts/test-lint-skills.mjs backlog/notion-backlog/scripts/test-gitlab-preflight.mjs

# 2. Fresh-session trigger / ablation spot checks (Claude Code / Codex)
# Always evaluate in a fresh session (never in the authoring conversation) to avoid context leakage.
```

## Papercut flywheel

Review `~/.agents/papercuts.jsonl` (recorded by `/log-papercut`) weekly:
- Group recurring failures by `skill` and `category`.
- Promote repeated failures into either a deterministic script/hook or a new case in `trigger-evals.json` / `ablation-evals.json`.
