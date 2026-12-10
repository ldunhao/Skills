---
name: implement
description: Adaptive 3-level coding pipeline (fast-path, parallel slices + fresh-context reviews, or worktree waves). Explicit /implement or $implement only.
argument-hint: "<task, spec, or plan> [--cross-model]"
disable-model-invocation: true
---

# Implement (Adaptive 3-Level Pipeline)

Pick the lightest level that matches the task scope. Do not force multi-agent ceremony onto trivial changes, and never parallelize two writers on overlapping files.

## Level selection

| Level | When to use | Flow |
| --- | --- | --- |
| **1 · Fast-path** | 1–3 files, clear scope, no cross-module contract changes | Parent implements directly, then runs the project's lint/test gate. No subagents unless discovery is noisy. |
| **2 · Feature (parallel internal)** | 4+ files, new feature, or multi-module refactor in one repo | Parallel discovery → `architect` slices → parallel `implementer`s on disjoint files → parallel `tester` + fresh `reviewer` + fresh `security-reviewer`. |
| **3 · Epic / Multi-task** | Multiple independent tasks or repositories | Hand off to `notion-backlog` waves (`worktree.js`, up to 4 parallel workers) or isolated worktrees, each running Level 1 or 2. |

If the user explicitly passed a confirmed spec (from `spec-driven`) or an approved plan (from `planner`), reuse it verbatim and skip redundant discovery/drafting. Never invoke `spec-driven` automatically.

## Level 2 procedure

Independent read-only subagents and disjoint-file workers can run in parallel; always verify side-effect boundaries before fanning out.

1. **Context (parallel, read-only):**
   - Spawn `scout` (fast/cheap model) to map relevant files (max 15 reads; consult existing Graphify graph first only if broad discovery is needed).
   - Spawn `researcher` **in parallel** only when external APIs, libraries, or versioned docs are involved. Skip for pure internal changes.
2. **Plan & File Ownership (`architect`):**
   - Pass the user request (or confirmed spec) and trimmed discovery summaries to `architect`.
   - Require explicit **slices with disjoint file ownership** (`Slice A -> files [...]`, `Slice B -> files [...]`) so independent slices can execute safely in parallel.
3. **Implementation (parallel when disjoint):**
   - For 1 slice (or dependent slices): spawn `implementer` with the scoped plan, allowed files, and repo conventions.
   - For ≥2 slices with **zero file overlap**: spawn one `implementer` per slice in parallel. Never let two workers edit the same file.
   - For broad bug fixes: run `tester` first to write and confirm a failing regression test (**red**), then run `implementer` to fix (**green**).
4. **Validation Gate (parallel — fresh context mandatory for reviewers):**
   - Capture the full `git diff` (never compress or truncate the diff).
   - Spawn **in parallel**:
     - `tester`: detect build tool and run build + test gate (`RESULT: PASS | FAIL | NO_TEST_HARNESS`).
     - `reviewer`: **MUST run as a fresh isolated subagent (never fork / never pass parent reasoning)** with only the request/spec, plan, and raw `git diff`.
     - `security-reviewer`: **MUST run as a fresh isolated subagent** whenever the diff touches auth, secrets, queries, external input, webhooks, or multi-tenant boundaries (optional for pure UI/docs).
   - If the user passed `--cross-model` (or asked for a cross-provider second opinion), invoke the optional router script for `reviewer`/`security-reviewer` instead of the native model.
5. **Fix loop (hard cap: 2 rounds):**
   - If `tester` returns `FAIL` OR any reviewer returns `CHANGES_REQUESTED`, send only the concrete failures/blocking findings to `implementer`, then re-run Step 4 on the updated diff.
   - After **2 failed rounds**, stop immediately and present the diff, test output, and remaining findings to the user.
6. **Finish:**
   - If the repo already has a `graphify-out/graph.json`, run `graphify update <project-root>` once after final edits and verify exit status.
   - Present a concise summary: level used, files changed, test result, and review verdicts (noting any non-blocking MINOR/LOW items).

## Rules

- Parent owns all user questions, git commits, pushes, and workflow control. Delegated workers never spawn subagents or expand scope.
- Never self-review on the implementing context. Every review verdict must come from a fresh, unbiased context.
- **Simple-first & zero explanatory comments:** keep implementations as simple as the settled plan allows, and never add narrative/inline/TODO comments to code (functional compiler/runtime directives or explicit repo doc mandates only; `reviewer` blocks new explanatory comments as `REQUIRED`).
- Read-only requests and Plan Mode stop before Step 3.

## Error recovery

| Failure condition | Recovery action |
| --- | --- |
| `tester` returns `NO_TEST_HARNESS` | Surface what is missing and ask the user whether to proceed without automated tests; still run fresh `reviewer`. |
| 2 fix rounds exhausted without green gates | Stop the loop, preserve local edits (no reset/stash), report exact blockers and ask the user how to proceed. |
| Parallel slices conflict on a shared file | Stop concurrent writes on that file, serialize the dependent slice after the first finishes, and re-run Step 4. |
| `--cross-model` router CLI unavailable or unauthorized | Report the missing CLI/auth error clearly; ask whether to fall back to the native fresh reviewer rather than substituting silently. |
| `graphify update` fails or refuses shrinking graph | Keep the existing graph untouched, report stderr briefly, and do not fail the code delivery solely on graph refresh. |
