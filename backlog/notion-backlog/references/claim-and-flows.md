# Claim, Resume, Flows & Branch Naming

Parent-only procedures. Notion tool names carry client prefixes (`setup.md`).

## Pick / claim

1. Re-read the card (`notion-fetch`). Require `Status = Aguardando implementação` (or this session resuming) and every same-repository card in `Depende de` at `Em revisão` or `Concluída`. Cross-repository dependencies never block claims — they only order merges.
2. Preflight (fail early): locate the local clone of `Repositório` (`repositories` in `~/.config/notion-backlog/config.json`, else search workspace clones matching `origin`; ask once and cache if missing), verify `git ls-remote origin`, and verify personal GitLab auth via `gitlab-preflight.mjs identity`.
3. Notion claim (single `update_properties` call): `Status = Em implementação`, `Agente = <claude|codex>-<short-id>` (plus `Entrega = Draft MR` when required). Re-read to confirm both persisted.
4. Real lock: run `worktree.js create --repository <clone> --branch <branch> [--base <parent-branch>]`. On non-zero exit: revert `Status` and `Agente`, report the helper's `error_code`/`message`, and stop.
5. Write `Branch` and `Worktree` in one `update_properties` call and post the initial progress comment.

Notion lacks compare-and-set; re-reading reduces races and the deterministic branch lock catches collisions on the same machine. Never take over another session's claim without user approval.

## Resume

1. Re-read the card. Confirm `Agente` matches this session; if owned by another session, ask the user once before updating `Agente`.
2. Call `worktree.js create --repository <repo> --branch <branch> --reuse` **without `--base`** (passing `--base` on a deleted stacked parent fails with `BASE_BRANCH_NOT_FOUND`). On non-zero exit, report and stop; never recreate manually.
3. Continue in the returned worktree.

## Flows

A flow is one `Decomposição` parent card and its child cards (`Tarefa pai`).
- Child naming: `NN · <title>` (two-digit order `01`–`99`), sorted by `Nome` ascending. Branch slugs never include `NN`.
- Finding a flow: `rows` query on `Tipo = Decomposição` and `Status != Concluída`; match request against names (then content if needed). One clear match → use; several → ask once; none → list open flows and stop.
- Reading a flow: `rows` query where `Tarefa pai` contains the parent URL, sorted by `Nome` ascending (fallback: read parent `Subtarefas` and fetch children).
- Next eligible task: first, any child `Em implementação` owned by this session; otherwise the first `Aguardando implementação` child whose same-repo `Depende de` cards are all `Em revisão` or `Concluída`.

## Branch naming & dependencies

CI convention uses hyphens only (never `/`). `<KEY>` = optional issue key (`PROJ-123`); `<slug>` = short lowercase ASCII hyphenated words; `<hex6>` = last 6 hex chars of the Notion page id.

| Tipo | Prefix | Format | Example |
| --- | --- | --- | --- |
| Funcionalidade, Melhoria | `feature-` | `feature-<KEY>-<slug>-<hex6>` | `feature-PROJ-123-filtro-a1b2c3` |
| Correção | `fix-` | `fix-<KEY>-<slug>-<hex6>` | `fix-PROJ-123-erro-login-d4e5f6` |
| Hotfix | `hotfix-` | `hotfix-<KEY>` only | `hotfix-PROJ-123` |

- Without an issue key, omit `<KEY>-` (for `Hotfix` without a key, ask once).
- **Cross-repository `Depende de`:** branch from each repo's own default branch; never stack across repos.
- **Same-repository `Depende de`:** stack via `worktree.js create --base <parent-branch>` once the parent is `Em revisão` or `Concluída`.

## Worktree helper CLI summary

```bash
node ~/.agents/skills/notion-backlog/scripts/dist/worktree.js create --repository PATH --branch NAME [--base BRANCH] [--reuse] [--dry-run] [--no-fetch]
node ~/.agents/skills/notion-backlog/scripts/dist/worktree.js list --repository PATH
node ~/.agents/skills/notion-backlog/scripts/dist/worktree.js remove --repository PATH --branch NAME --confirm NAME [--delete-branch]
```

Exit codes: `0` ok · `2` invalid args/branch · `3` missing prerequisite · `4` conflict · `5` unsafe state · `6` git/fs failure. Full contract: `scripts/docs/cli-contract.md`.
