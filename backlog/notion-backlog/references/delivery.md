# Delivery

Parent-only, once per executable task, after every gate is green. `Decomposição` parents have no delivery.

## Entrega policy

| Entrega | Commit | Push | MR |
| --- | --- | --- | --- |
| `Draft MR` (padrão) | yes | yes | Draft |
| `Só commit` | yes | no | no |
| `Só local` | no | no | no |

For `Só commit` / `Só local`, stop after the corresponding step, fill `Branch`, `Worktree`, and `Resultado e Como Testar`, and move to `Em revisão` (meaning ready for user inspection).

## Procedure

1. **Gates green:** `implement` finished with `tester RESULT: PASS` and fresh isolated `reviewer` + `security-reviewer` `VERDICT: APPROVED` (within the 2-round retry cap). Not green → no delivery.
2. **Optional Graphify refresh:** if `graphify-out/graph.json` exists in the repo, run `graphify update <worktree>` once and check exit status.
3. **Recheck claim & scope:** confirm Notion `Agente` matches this session, current branch equals task branch, worktree path matches, and diff stays in scope. Stage only task files with explicit `git add <file>` (never `git add -A` or `git add .`).
4. **Commit:** follow repository convention, else `feat:`, `fix:`, or `refactor:` + pt-BR subject. Add `Refs :#KEY` when an issue key exists.
5. **Push:** `git push origin <branch>:<branch>` (SSH). Never push to default or protected branches. Use `--force-with-lease` only on a stacked task branch after rebase.
6. **Idempotent MR check:** `glab mr list --repo <group>/<project> --source-branch <branch> --target-branch <target> -F json`. If an MR already exists, reuse it and skip step 7.
7. **Create Draft MR:** verify identity via `node ~/.agents/skills/notion-backlog/scripts/gitlab-preflight.mjs identity` (must not be a bot token), then run:
```bash
glab mr create --repo <group>/<project> --source-branch <branch> --target-branch <target> \
  --title "<KEY> - <descrição>" --draft --assignee <assignee> [--reviewer <reviewer>] \
  --description-file - --yes --no-editor <<'EOF'
<description>
EOF
```
8. **Update Notion:** one `update_properties` call with `MR` and `Status = Em revisão`, replace `Preenchido na entrega.` under `Resultado e Como Testar`, and add a delivery comment.

## Title, description & targets

- **Title:** pt-BR, lowercase except the issue key, <80 chars, `<KEY> - <descrição>` (omit `<KEY> - ` if none). Never type `Draft:` (handled by `--draft`).
- **Description:** use `.gitlab/merge_request_templates/` if present; else sections `Descrição`, `Tipo`, `Tickets relacionados` (Notion URL), `Como Testar`, `Checklist`.
- **Target:** default branch (independent task) or parent task branch (stacked same-repo task). For `Hotfix`, confirm if the repo uses a distinct production branch.

## Degraded fallback (missing `glab` or bot token)

```bash
git push -o merge_request.create -o merge_request.target=<target> -o merge_request.title="Draft: <title>" origin <branch>:<branch>
```

Record `entrega degradada` in `Resultado e Como Testar` and instruct the user to complete the MR description in GitLab.

## Stacked MRs & closing

- **After parent merges:** retarget child (`glab mr update <branch> --target-branch <default>` preserving `--assignee` and `--reviewer`), rebase, re-validate, and push with `--force-with-lease`.
- **Closing (`Em revisão` → `Concluída`):** only after `glab mr list --repo <group>/<project> --source-branch <branch> --merged -F json` confirms merge. A `Decomposição` parent closes when all children reach `Concluída`.

## NEVER

- Merge or approve an MR.
- Use `--fill`, bare `--force`, `git add -A`, or commit `.env`/secrets.
- Remove a worktree automatically or open a duplicate MR for the same branch.
