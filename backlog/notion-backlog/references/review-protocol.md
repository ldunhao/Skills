# Review Protocol (Batch Pre-Hydrated & Parallel)

Procedure behind `/notion-review`: MR-level final check on `Em revisão` cards, with parallel read-only reviews and locked per-worktree fixes.

## 1. Selection & batch pre-hydration

1. Query Notion (`rows` mode): `Status = Em revisão` and `Tipo != Decomposição`, narrowed to requested card/flow, ordered by `Tarefa pai` then `Nome` ascending (stacked parents before children).
2. Run **one** batch preflight call:
   ```bash
   node ~/.agents/skills/notion-backlog/scripts/gitlab-preflight.mjs batch <<'EOF'
   [
     {"cardId": "...", "repo": "group/project", "mrUrl": "...", "branch": "...", "worktree": "...", "localClone": "..."}
   ]
   EOF
   ```
3. Skip (with explicit reason) any card where:
   - `Entrega != Draft MR` (there `Em revisão` means user review);
   - no open MR exists, or MR is `merged` (suggest closing) / `closed`;
   - `source_branch` is not a valid task branch or mismatches the card's `Branch`;
   - already reviewed (unless `--force`): latest `Revisão automática` comment matches exact `iid`, `sha7`, `target_branch`, `base7` and `head_pipeline` did not fail.

## 2. Per-card prepare & lock (parent only)

For each eligible card:
1. Confirm the branch is checked out in a linked worktree (`worktree.js list`, never main checkout). Reuse legacy linked worktrees as-is; skip if missing.
2. Acquire lock before reading/modifying the worktree:
   `mkdir "$(git -C <worktree> rev-parse --absolute-git-dir)/notion-review.lock"` and write `<Agente> <ISO-timestamp>` to `owner` inside it. Already exists → skip (never remove foreign locks). Always remove on exit.
3. Under lock, verify: card still `Em revisão`, worktree clean (`git status --porcelain` empty), `git fetch origin <branch> <target>` + `git merge --ff-only origin/<branch>`, and `HEAD == mr.sha`. Otherwise release lock and skip.

## 3. Parallel read-only review phase

Independent locked cards can run their read-only review pass **in parallel** (up to 4 cards concurrently). Inside each card's worktree, run **in parallel**:
- `tester`: runs `Validação` (or project test gate) without writing new tests.
- `reviewer` (**fresh isolated subagent, zero parent context**): reviews the full `git diff origin/<target>...HEAD` against the card (goal, scope, ACs, constraints), repo rules, unresolved MR discussions, and failing CI job excerpts from preflight.
- `security-reviewer` (**fresh isolated subagent, zero parent context**): security pass over the full diff.

**Blocking problems:** `tester RESULT: FAIL`, reviewer `CHANGES_REQUESTED`, or failed CI caused by the MR's changes.
**Report only (do not fix):** environment/credential failures, out-of-scope findings, MINOR/LOW items, `conflict`/`need_rebase`, or still-running pipeline.

## 4. Resolution & delivery (per card, under lock)

- **No blocking problems:** post review comment (`aprovada`), keep `Em revisão`, release lock.
- **Blocking problems:**
  1. Re-read card; set `Status = Em implementação`, `Agente` = this session (+ fill missing `Repositório`/`Branch`/`Worktree`) in one `update_properties` call; re-read to confirm; post findings comment.
  2. Run `implementer` scoped to MR changed files + tests (for unclear root causes, run `architect` first), then re-run `tester` + fresh `reviewer` + fresh `security-reviewer` on the full new diff. **Hard cap: 2 fix rounds.**
  3. **Green:** re-verify MR state via `gitlab-preflight.mjs mr` (still open, same `source_branch`, `target_branch`, `base_sha`), then deliver per `delivery.md` (explicit `git add`, commit naming the fix, plain `git push origin <branch>:<branch>`), move card to `Em revisão`, post `ajustada` comment, release lock.
  4. **Not green / MR changed / push rejected:** commit/push nothing more, preserve worktree edits (no reset/clean/stash), set `Status = Bloqueada`, post `bloqueada` comment, release lock.

## Review comment format (pt-BR)

First line verbatim (used for idempotent selection):
`Revisão automática · MR !<iid> · head <sha7> · alvo <target> · base <base7> · <aprovada|ajustada|bloqueada>`

Follow with: fixes applied (if `ajustada`), remaining findings, test results, and any conflict/pipeline/stacked-child note. Never paste secrets or full raw logs.
