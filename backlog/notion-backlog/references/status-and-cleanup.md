# Status, Write-Backs, Cleanup & Rate Limits

## Write-backs

| Stage | Notion write |
| --- | --- |
| Claim | `Status = Em implementação` + `Agente` (1 call); re-read |
| Worktree created | `Branch` + `Worktree` (1 call) |
| Phase milestones | Append-only progress comment (`notion-create-comment`) |
| Blocked | `Status = Bloqueada` + comment stating reason and status to return to |
| Delivery | `MR` URL, `Status = Em revisão`, replace `Preenchido na entrega.` under `Resultado e Como Testar`, delivery comment |
| Review | `Revisão automática · ...` comment (`aprovada` / `ajustada` / `bloqueada`) |
| Merge verified | `Status = Concluída` (only after verified merged MR) |

## Status overview ("resumo")

Read-only. Query the board with `notion-query-data-sources` (`rows` mode) and group by `Status` in board order showing `Nome`, `Tipo`, `Prioridade`, `Branch`, `Worktree`, `MR`, and `Atualizada em`.
Flag `Em implementação` cards that appear abandoned:
- `STALE`: old `Atualizada em` (note: comments do not bump `Atualizada em`). Show age for user judgment.
- `NO WORKTREE`: `worktree.js list` has no entry for `Branch` or reports `missing: true`.

## Cleanup ("limpa")

Never automatic.
1. Run `worktree.js list --repository <repo>`: candidates are `managed: true`, `dirty: false`, and card is `Concluída` or MR is merged (`glab mr list --merged`).
2. Print candidates and wait for explicit user confirmation.
3. Run `worktree.js remove --repository <repo> --branch <branch> --confirm <branch>` (add `--delete-branch` only if requested; uses `git branch -d`, never `-D`). Report exit 5 verbatim.

## Concurrency & rate limits

- Batch property updates into one `update_properties` call; re-read before and after writes.
- Array/relation writes replace the full list: read existing values first and write back complete.
- Notion returns text properties as Markdown (escaped brackets, auto-linked `user@host`): unescape before shell/path use and keep `@` out of `Repositório`.
- Rate limit: ~180 req/min (600 on Business/Enterprise). On HTTP 429 or `retry_after_seconds`, sleep and retry with backoff; after any timeout, re-read before re-writing.
