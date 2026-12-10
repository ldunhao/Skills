# Model Tiering & Optional Cross-Provider Routing

Default execution is **100% native per client** to preserve prompt-cache hits, avoid bridge-agent latency, and keep configuration portable.

## Native role-to-tier mapping

| Role | Context isolation | Claude Code (`model:`) | Codex equivalent tier (family, versionless) |
| --- | --- | --- | --- |
| `scout`, `researcher` | Fresh, read-only | `haiku` | Lightweight / mini tier (e.g. `luna` family) |
| `implementer`, `tester` | Scoped worktree/files | `sonnet` | Balanced coding tier (e.g. `terra` / `sol` family) |
| `architect` | Fresh, read-only | `opus` | Frontier planning tier (e.g. `sol` / `astra` family) |
| `plan-reviewer`, `reviewer`, `security-reviewer` | **Strict fresh (never fork)**, read-only | `opus` | Frontier reasoning tier (e.g. `sol` / `astra` family) |

Pin the exact Codex model version only in your local `~/.codex/config.toml` so these skill and config docs stay version-agnostic across releases.

## Prompt caching hygiene (H2 2026)

- Keep interactive parent sessions on one model and effort level (switching mid-session invalidates the prefix cache).
- When supported by your client, use a **1-hour prompt-cache TTL** for interactive sessions (engineers pause >5 minutes between turns) and **5-minute TTL** for short-lived subagents.
- Never use `fork` for reviewers — reviewers intentionally trade cache sharing for **zero confirmation bias**.

## Optional `--cross-model` second opinion (`route.py`)

When you explicitly pass `--cross-model` to `/implement`, `/planner`, `/spec-driven`, or `/notion-review` (for high-risk PRs or architectural decisions):
- Run `python3 ~/.agents/skills/model-workflow/scripts/route.py <role> --cwd <abs-root>` directly from the parent session (do **not** spawn an intermediate Haiku bridge agent).
- Pass only the clean artifact (plan + spec, or full `git diff` + requirements) on stdin.
- If `route.py` or the secondary CLI is unavailable, report the error and ask the user whether to fall back to the native fresh reviewer.
