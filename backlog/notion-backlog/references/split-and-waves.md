# Split & Parallel Dependency Waves

Parent-only coordination for decomposing work and executing independent tasks concurrently.

## Split procedure

1. Run read-only `scout` (parallel across repos if multi-repo; consult existing Graphify graph first when present).
2. Run `architect` to propose vertical slices (goal, verifiable acceptance criteria, entry points/files, repository, dependencies).
3. Present the proposed split table to the user once unless the prompt already explicitly authorized card creation.
4. Create the `Decomposição` parent card first, then child cards (`NN · <title>`, `task-template.md`), then link `Depende de`.

## Fan-out by dependency waves (Level 3 parallelism)

- **Wave 1:** all eligible tasks with no unmet same-repository dependency.
- **Wave N+1:** tasks whose same-repository dependencies reached `Em revisão` or `Concluída`. Cross-repository dependencies never block waves — they only order merges.
- **Concurrency cap:** default **up to 4 parallel workers** per wave (override via `--max-workers N`, never exceed repo/machine resource limits).
- **Strict isolation:**
  1. The **parent** claims every task in the wave (Claim protocol) and creates each task's worktree via `worktree.js create`.
  2. Each worker receives an isolated handoff: absolute worktree path, card goal/steps/ACs, allowed files, validation commands, and the worker boundary rule (*never touch Notion or GitLab, never commit/push/open MRs*).
  3. Independent worktree workers run **in parallel** using the `implement` workflow (with fresh isolated reviewers and 2-round retry cap).
  4. As each worker finishes green, the **parent** delivers it (`delivery.md`) independently — a blocked task in the wave marks only itself `Bloqueada` without blocking delivery of sibling green tasks.
- **Client execution:**
  - Claude Code: pass the explicit worktree path (`EnterWorktree(path=...)` or scoped worker path; never `isolation: "worktree"`).
  - Codex: pass `--cwd <absolute-worktree-path>` per worker; parent executes approved `git`/`glab` delivery commands outside the sandbox.
