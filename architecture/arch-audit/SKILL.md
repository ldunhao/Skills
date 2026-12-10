---
name: arch-audit
description: Read-only backend/frontend architecture audit with optional phased migration plan (--plan). Explicit /arch-audit or $arch-audit only.
argument-hint: "[backend|frontend|full] [--plan] [target path or focus]"
disable-model-invocation: true
---

# Architecture Audit (Read-Only)

Consolidated architectural evaluation and phased refactoring planner. Never edits code.

## Scope & progressive references

Read **only** the reference file(s) matching the requested scope:
- Backend / API / services / events → `references/backend.md`
- Frontend / SPA / SSR / state / UI → `references/frontend.md`
- `--plan` (or turning a prior audit into a phased migration plan with approval gate) → `references/phased-plan.md`

If scope is omitted, infer it from repo manifest files (`pom.xml`/`go.mod`/`pyproject.toml` vs. React/Next/Vue/Vite in `package.json`) and load only what matches.

## Steps

1. **Orient first (low-token discovery):**
   - Check project root `CLAUDE.md`, `AGENTS.md`, or `docs/architecture.md` if present.
   - Consult existing `graphify-out/graph.json` when available; otherwise spawn `scout` (fast/cheap model) for targeted structure discovery. For `full` audits (backend + frontend in one repo), spawn two read-only `scout` subagents in parallel (one per stack).
2. **Analyze grounded in real code (`architect`):**
   - Load the matching stack reference (`backend.md` and/or `frontend.md`).
   - Cite concrete files, symbols, and observed coupling — zero generic textbook filler.
   - Explicitly list assumptions and unread modules whenever evidence is incomplete.
3. **Output:**
   - **Audit mode (default):** produce (1) Architecture Summary & Maturity, (2) Critical/High Structural Issues (with file references, severity, and impact), (3) Redundancy & Responsibility Smells, (4) Proposed Folder/Module Adjustments, and (5) Phased Roadmap (Low Risk → Moderate Risk → High Impact).
   - **Plan mode (`--plan` or given an existing audit):** follow `references/phased-plan.md` strictly, stop after the Approval Gate, and do not re-audit from scratch.

## Rules

- Strictly read-only: never generate final production code or modify files.
- Prefer actionable, migration-aware increments over greenfield rewrites.
- Independent read-only scouts can run in parallel across disjoint directories.

## Error recovery

| Failure condition | Recovery action |
| --- | --- |
| Monorepo too large for a single pass | Ask the user to pick 1–2 priority services/packages (recommending the core domain module) before deep inspection. |
| `--plan` invoked without a prior audit in context | Run the concise audit first (Steps 1–2) and immediately chain into `references/phased-plan.md` in the same run. |
| Missing manifests make stack ambiguous | Inspect top-level file extensions and state the detected stack + confidence level before listing findings. |
