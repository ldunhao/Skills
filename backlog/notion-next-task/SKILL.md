---
name: notion-next-task
description: Pick and implement the next ready task (or --wave parallel batch) of a Notion flow and open a Draft GitLab MR. Explicit /notion-next-task only.
argument-hint: "<flow name or hint> [--wave] [--max-workers N] [--cross-model]"
disable-model-invocation: true
---

# Notion Next Task

Implement the next eligible task of a Notion flow — or up to `N` independent tasks in parallel when `--wave` is passed — and deliver each as a Draft MR in one run.

Read `~/.agents/skills/notion-backlog/SKILL.md`, `references/claim-and-flows.md`, and `references/delivery.md` (plus `references/split-and-waves.md` when `--wave` is used).

## Input

- Flow description or name (optional only when exactly one open flow exists), plus optional board URL/alias (`default` if omitted).
- `--wave` (optional): run all currently eligible tasks without unmet same-repo dependencies in parallel (default max 4 workers, override with `--max-workers N`).
- `--cross-model` (optional): pass through to `implement` for cross-provider review.

## Steps

1. **Deterministic preflight (1 call):**
   - Check `test -f ~/.agents/skills/notion-backlog/scripts/dist/worktree.js`.
   - Run `node ~/.agents/skills/notion-backlog/scripts/gitlab-preflight.mjs identity` to verify personal GitLab auth early.
2. **Select flow & eligible task(s):**
   - Locate the flow (`references/claim-and-flows.md`, Flows). If multiple flows match, ask once with the candidate names and continue in the same run.
   - Read children in `Nome` ascending order. Prefer any child already `Em implementação` owned by this session (resume it); otherwise select the first eligible child (or the eligible wave when `--wave` is set).
   - If none are eligible, print a per-task reason table and stop without mutating anything.
3. **Claim & create/reuse worktree(s) (parent only):**
   - Announce in one line which task(s) were picked and why.
   - Claim each selected card (`Status = Em implementação`, `Agente = <client>-<short-id>`, `Entrega = Draft MR`), re-read to confirm, then call `worktree.js create` (with `--base <parent-branch>` for stacked same-repo dependencies on a new claim; `--reuse` without `--base` on resume). Write `Branch` and `Worktree` on the card.
4. **Execute (`implement` inside each worktree):**
   - Delegate implementation to `implement` scoped to the worktree path, task goal, steps, acceptance criteria, and validation commands (forwarding `--cross-model` if set).
   - When `--wave` selects ≥2 independent tasks, independent worktree workers can run in parallel (each isolated to its own worktree path; never touch Notion or GitLab inside workers).
   - Ensure fresh, isolated context for `reviewer` and `security-reviewer` (zero parent bias) and cap fix loops at 2 rounds.
5. **Deliver (parent only, per green task):**
   - Follow `references/delivery.md` (optional Graphify update if graph exists, claim recheck, explicit `git add`, commit, push, idempotent Draft MR creation; `Revisor` is optional).
   - Record the verified MR URL, update `Resultado e Como Testar`, move the card to `Em revisão`, and post the delivery comment.
6. **Report:**
   - Print a compact summary per task (card URL, commit, branch, MR URL, status) plus the exact next `/notion-next-task` command.

## Rules

- Never pick a task from another flow, never take over another session's claim, and never merge/approve an MR.
- Spec-driven stays opt-in: add no spec gate unless explicitly requested.

## Error recovery

| Failure condition | Recovery action |
| --- | --- |
| Card has empty `Repositório` | Ask once for the GitLab path (`group/project`), recommending the current repo's `origin`, write it to the card, then proceed with claim. |
| `worktree.js create` fails with `BASE_BRANCH_NOT_FOUND` on resume | Retry with `--reuse` and **without** `--base` (stacked parent branch may have been deleted after merge); if still failing, report and stop. |
| One task in `--wave` fails gates after 2 fix rounds | Mark only that card `Bloqueada` with findings (preserving its worktree changes) while still delivering any other green tasks in the wave. |
| `glab` unavailable or bot token detected | Complete commit and push via the degraded GitLab push-option fallback (`references/delivery.md`) and flag `entrega degradada` on the card. |
