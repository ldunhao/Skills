# Notion Backlog Scripts

Two deterministic, zero-dependency Node.js (18.16+) helpers keep git, worktree, and GitLab pre-hydration out of LLM loops:

## 1. `gitlab-preflight.mjs` (included here)

Deterministic pre-hydration for `/notion-next-task` and `/notion-review`. Collects personal `glab` identity, MR metadata, unresolved MR discussions, failing CI job excerpts (redacted & capped at 40 lines), and `worktree.js list` output in a single compact JSON line.

```bash
# Check personal GitLab identity (rejects project/group bot tokens)
node gitlab-preflight.mjs identity

# Inspect a single MR (+ failed CI traces)
node gitlab-preflight.mjs mr --repo org/service --iid 42 --with-ci

# Batch pre-hydrate multiple cards for /notion-review
node gitlab-preflight.mjs batch <<'EOF'
[{"cardId":"card-1","repo":"org/service","mrUrl":"https://gitlab.example.com/org/service/-/merge_requests/42","branch":"feature-PROJ-123-x-a1b2c3","localClone":"/abs/path/repo"}]
EOF
```

Run tests:

```bash
node --test test-gitlab-preflight.mjs
```

## 2. `dist/worktree.js` (included here — CLI contract v2)

Zero-dependency Node.js 18.16+ ESM implementation of the v2 contract documented in [`docs/cli-contract.md`](docs/cli-contract.md). Bundled directly in the repository so `npx skills@latest add ldunhao/Skills` and `npx skills update` always include a ready-to-run binary with no build step required:

```bash
node dist/worktree.js create --repository PATH --branch NAME [--base BRANCH] [--reuse] [--dry-run] [--no-fetch]
node dist/worktree.js list   --repository PATH
node dist/worktree.js remove --repository PATH --branch NAME --confirm NAME [--delete-branch]
```

Run tests:

```bash
node --test test-worktree.mjs
```

Exit codes: `0` ok · `2` invalid input · `3` missing prerequisite · `4` conflict · `5` unsafe state · `6` git/filesystem failure.
