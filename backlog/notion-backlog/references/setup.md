# Setup

One-time setup. User completes authentication; parent verifies and registers config. Back up config files before editing and never print credentials from `~/.codex/config.toml`.

## Prerequisites

| # | Requirement | Check |
| --- | --- | --- |
| 1 | `glab` installed | `glab --version` |
| 2 | `glab` authenticated with a personal token (`api`, `write_repository`), never a bot token | `node ~/.agents/skills/notion-backlog/scripts/gitlab-preflight.mjs identity` |
| 3 | Notion MCP authenticated (OAuth) | See below |
| 4 | Node.js 18.16+ on PATH | `node --version` |
| 5 | `dist/worktree.js` built on the target machine | `test -f ~/.agents/skills/notion-backlog/scripts/dist/worktree.js` |

## Notion MCP registration

- **Claude Code:** authenticate the hosted Notion connector via `/mcp`. In `~/.claude/settings.json`, allow read tools (`mcp__claude_ai_Notion__notion-search`, `notion-fetch`, `notion-get-self`, `notion-query-data-sources`, `notion-get-comments`) and explicitly **deny** `notion-delete-pages`, `notion-delete-databases`, `notion-delete-comment`, and `notion-restore-version`.
- **Codex:** append to `~/.codex/config.toml` and run `codex mcp login notion`:

```toml
[mcp_servers.notion]
url = "https://mcp.notion.com/mcp"
disabled_tools = ["notion-delete-pages", "notion-delete-databases", "notion-delete-comment", "notion-restore-version"]

[mcp_servers.notion.tools.notion-search]
approval_mode = "approve"

[mcp_servers.notion.tools.notion-fetch]
approval_mode = "approve"

[mcp_servers.notion.tools.notion-get-self]
approval_mode = "approve"

[mcp_servers.notion.tools.notion-query-data-sources]
approval_mode = "approve"

[mcp_servers.notion.tools.notion-get-comments]
approval_mode = "approve"
```

## Codex sandbox note

Codex's default `workspace-write` sandbox keeps `.git` read-only and blocks network access. Worker edits/tests inside a worktree work normally; parent calls to `worktree.js create/remove`, `git add/commit/push`, and `glab` run as user-approved commands outside the sandbox. Never widen sandbox permissions silently.

## Verified Notion MCP notes (free/Plus workspace)

- `notion-query-data-sources` works reliably in `rows` mode (SQL mode is plan-limited).
- `notion-create-comment` / `notion-get-comments` are append-only on non-Business plans.
- Text properties return escaped Markdown and auto-link `user@host`; unescape before path/branch usage and keep `@` out of `Repositório`.
- OAuth access tokens last ~8h (refresh token up to 180d); re-run `/mcp` or `codex mcp login notion` on expiry.
