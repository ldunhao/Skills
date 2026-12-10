---
name: planner
description: Read-only planning with adaptive grill-me intake (for large/ambiguous tasks), parallel discovery, and fresh plan review. Use for planning or /planner.
argument-hint: "<task description> [--cross-model]"
---

# Planner (Read-Only)

Produce an execution-ready, slice-bounded implementation plan without editing any source files.

## Step 1 — Adaptive intake (simple-first + grill-me for complex decisions)

Start from the **simplest, synchronous, direct design** that solves the request. Assess before drafting:
- **Simple / well-specified task** (clear goal, bounded scope, no unresolved architectural trade-offs): skip the interview and proceed directly to Step 2.
- **Large or ambiguous task** (multiple modules, unclear edge cases, API/schema contracts, or real complexity trade-offs):
  1. **Check facts first** (Step 2 discovery) — never ask the user anything the codebase can answer.
  2. Map open decisions as a **design tree** and interview in **rounds** covering the current frontier (every decision whose prerequisites are settled).
  3. **Escalate complexity with a concrete reason (never inject silently):** before adding any complex pattern (e.g. async flow/queue, dual-write mitigation such as Outbox, distributed cache, or architectural pattern X vs. Y), ask in the frontier round stating **(a)** the simple baseline, **(b)** the complex alternative, and **(c)** the concrete failure mode or code/requirement reason why it matters. Skip generic hypotheticals.
  4. Group related frontier questions in one round using this format, worded so `"yes"` accepts your recommendation:
     - `❓ **Q1** - **<Title>**: <concise question with simple default, option, and concrete reason>`
     - `➡️ <recommended answer>`
  5. Stop interviewing as soon as the frontier is empty (no material unknowns left).

## Step 2 — Context gathering (parallel, read-only)

Independent read-only subagents can run in parallel.
- Spawn `scout` (fast/cheap model, max 15 file reads) to map entry points, conventions, and affected modules (consult existing Graphify graph first if present).
- Spawn `researcher` **in parallel** only when external APIs, libraries, or third-party docs are involved.

## Step 3 — Plan drafting (`architect`)

Pass the settled requirements, trimmed `scout` summary, and (if run) `researcher` summary to `architect`.
Require the plan to include:
- **Simplest-viable baseline:** include complex patterns (async, outbox/dual-write, caches, extra layers) only when explicitly approved in Step 1 or required by an existing constraint.
- **Execution level recommendation** (Level 1 fast-path, Level 2 parallel slices, or Level 3 multi-worktree).
- **Ordered slices with explicit file ownership** (marking which slices are file-disjoint and safe to run in parallel).
- **Exact validation commands** (build, lint, test) and rollback notes for risky changes.

## Step 4 — Independent plan review (`plan-reviewer`)

- Spawn `plan-reviewer` as a **fresh isolated subagent (never fork / zero parent reasoning history)** with only: the user request/settled decisions, trimmed codebase facts, and the draft plan.
- If the user passed `--cross-model`, route `plan-reviewer` through the optional cross-provider script instead of the native model.
- **Refinement cap: 2 rounds.** Only revise if `VERDICT: NEEDS_REVISION` with `CRITICAL` or `REQUIRED` findings. Send findings to `architect`, then re-run a **fresh** `plan-reviewer` pass on the revised plan. Skip refinement if `APPROVED` or only `MINOR` notes exist.

## Step 5 — Present and stop

Present the reviewed plan, file-ownership table, open MINOR notes, and next-step command (`/implement` or `/divide-and-conquer`). Stop here — never write code in `planner`.

## Error recovery

| Failure condition | Recovery action |
| --- | --- |
| Plan still `NEEDS_REVISION` after 2 rounds | Stop refining; present the latest plan alongside the reviewer's unresolved `CRITICAL`/`REQUIRED` critique and ask the user to decide. |
| User skips or defers an interview question | Record it explicitly under `Open Assumptions` in the plan with the conservative default chosen so `plan-reviewer` can check its risk. |
| External docs cannot be fetched by `researcher` | State the version/API uncertainty explicitly in the plan and flag verification as Step 0 before coding. |
| `--cross-model` router unavailable | Report the CLI/auth failure and ask whether to use the native fresh `plan-reviewer`. |
