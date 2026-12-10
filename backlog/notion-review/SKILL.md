---
name: notion-review
description: Batch pre-hydrated parallel review of Notion "Em revisão" MRs with isolated reviewers and locked per-worktree fixes. Explicit /notion-review only.
argument-hint: "[flow, card URL, or board alias] [--force] [--cross-model]"
disable-model-invocation: true
---

# Notion Review (Batch Pre-Hydrated & Parallel)

Review delivered tasks in `Em revisão` that have open MRs, running read-only reviews in parallel across independent cards and pushing any required fixes safely under per-worktree locks.

Read `~/.agents/skills/notion-backlog/SKILL.md`, `references/review-protocol.md`, and `references/delivery.md`.

## Input

All optional: a single card URL, a flow name/description, a board URL/alias (`default` if omitted), `--force` (re-review even if already reviewed at current SHA/target/base), and `--cross-model` (use cross-provider router for reviewers). Empty text reviews all eligible `Em revisão` cards on the board.

## Steps

1. **Preflight & candidate selection:**
   - Verify `dist/worktree.js` exists.
   - Query Notion for `Status = Em revisão` and `Tipo != Decomposição` (scoped to card/flow if given), ordered by `Tarefa pai` then `Nome` ascending.
   - Run **one single deterministic batch call** via `node ~/.agents/skills/notion-backlog/scripts/gitlab-preflight.mjs batch` (passing the candidate list on stdin) to collect in one shot: personal `glab` identity, every MR's `iid`/`state`/`sha`/`source_branch`/`target_branch`/`base_sha`/`detailed_merge_status`/`head_pipeline`, unresolved MR discussions, failing CI job lines (capped), and `worktree.js list` per repo.
   - Print the selection table (`Card · MR · Plan: review / skip + reason`) and proceed without asking. Stop if none are eligible.
2. **Prepare & lock (parent only):**
   - For each eligible card, verify clean linked worktree, acquire `<git-dir>/notion-review.lock`, re-check MR/card state under lock, and fast-forward sync (`git fetch origin <branch> <target>` + `git merge --ff-only origin/<branch>` verifying `HEAD == mr.sha`). Skip dirty/diverged/locked worktrees cleanly.
3. **Parallel read-only review phase (across cards AND roles):**
   - Independent read-only review groups can run **in parallel** across eligible cards (up to 4 cards concurrently, each spawning `tester` + fresh `reviewer` + fresh `security-reviewer` in parallel).
   - **Zero-bias rule:** `reviewer` and `security-reviewer` MUST run as **fresh isolated subagents** receiving only: the full MR diff (`origin/<target>...HEAD`, never truncated), the Notion card requirements, unresolved MR discussions, and failing CI excerpts.
4. **Apply fixes & deliver (locked per worktree, cap 2 rounds):**
   - Cards with zero blocking problems → post `aprovada` review comment, release lock, keep `Em revisão`.
   - Cards with blocking problems caused by the MR (`tester FAIL`, reviewer `CHANGES_REQUESTED`, or MR-caused CI failure) → claim (`Status = Em implementação`, `Agente` = this session), run `implementer` scoped to the MR's changed files/tests (cap **2 fix rounds**), re-verify with `tester` + fresh reviewers, re-check MR state, commit, plain push (`git push origin <branch>:<branch>`), move back to `Em revisão`, post `ajustada` comment, release lock.
   - Unresolved after 2 rounds, MR changed mid-flight, or push rejected → keep worktree edits intact (never reset/clean/stash), move card to `Bloqueada`, post `bloqueada` comment, release lock.
5. **Final report:**
   - Print one summary table (`Card · MR · Result [aprovada|ajustada|bloqueada|pulada] · Commit/Reason · Non-blocking MINOR/LOW · User action needed`).

## Rules

- Only touch `Em revisão` cards with open MRs. Never force-push, never rebase/resolve conflicts automatically, never merge/approve MRs.
- Fix only blocking issues caused by the MR itself; report environment failures, conflicts, and MINOR/LOW notes without fixing.

## Error recovery

| Failure condition | Recovery action |
| --- | --- |
| `gitlab-preflight.mjs batch` reports bot identity or missing `glab` | Stop before locking any worktree and report the exact auth error to the user. |
| Worktree already has `notion-review.lock` or dirty `git status` | Skip that card with an explicit reason (never remove a foreign lock or clean dirty files) and continue reviewing remaining cards. |
| MR head SHA or target branch changed before push | Abort commit/push immediately, keep local fixes in the worktree, mark card `Bloqueada`, release lock, and report the race. |
| Fix on a stacked parent MR succeeds | Deliver the parent normally and explicitly list its stacked child cards in the final report so the user can rebase them. |
