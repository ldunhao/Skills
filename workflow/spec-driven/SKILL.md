---
name: spec-driven
description: Opt-in Phase 0 spec gate (adaptive grill-me + confirmed ACs + final AC audit) feeding into implement. Explicit /spec-driven or $spec-driven only.
argument-hint: "<feature or change request> [--cross-model]"
disable-model-invocation: true
---

# Spec-Driven (Opt-In Phase 0 + AC Verification)

Never select this skill automatically. Use it only when explicitly requested, to lock down a testable specification before delegating execution to `implement`.

## Step 0 — Reuse check

If an unchanged, user-confirmed spec already exists in this conversation or a project artifact for the same request, reuse it and jump directly to Step 3 (or the next unfinished gate). Re-confirm only on material scope changes.

## Step 1 — Adaptive intake (simple-first + grill-me for large/ambiguous specs)

1. Run quick read-only discovery (`scout`, fast/cheap model) to ground facts in the codebase before asking the user anything.
2. **Simple / unambiguous request:** keep the design as simple and direct as possible and draft the spec directly in Step 2 without extra rounds.
3. **Large or ambiguous request:** run a `grill-me` interview in rounds on the unsettled decision frontier (edge cases, error codes/failure modes, validation rules, tenant/auth boundaries, backwards compatibility, and material complexity trade-offs such as async vs. sync, dual-write mitigation, or architectural patterns):
   - Always default to the **simplest synchronous solution**; when raising a more complex option, explicitly state **(a)** the simple baseline, **(b)** the complex alternative, and **(c)** the concrete risk/reason why you thought of it (no generic hypotheticals).
   - Format each frontier question with a concrete recommendation worded so `"yes"` accepts it (`❓ **Q1** - **<Title>**` / `➡️ <recommendation>`).
   - Continue rounds until no material requirement remains assumed.

## Step 2 — Spec drafting & confirmation gate

Draft the spec (via `architect` for complex domains, or directly from settled answers when straightforward) using this compact schema:

```markdown
## Goal
## In Scope
## Out of Scope
## Acceptance Criteria (numbered, observable, testable)
## Constraints (security / performance / compatibility / style)
```

**Hard gate:** present the spec and wait for **explicit user confirmation** before writing any code. If the session is read-only or in Plan Mode, stop after confirming the spec and producing the reviewed plan via `planner`.

## Step 3 — Delegate execution to `implement`

Pass the confirmed spec verbatim into the `implement` skill (preserving any `--cross-model` flag).
- Every downstream role (`architect`, `implementer`, `tester`, `reviewer`, `security-reviewer`) treats the confirmed spec as binding.
- For broad bug fixes, preserve the red-green regression test sequence (`tester` confirms red before `implementer` fixes, then green).
- Do not duplicate `implement`'s internal pipeline rules here — let `implement` run its adaptive level and 2-round retry cap.

## Step 4 — Independent Acceptance Criteria (AC) audit

After `implement` reports green tests and approved code/security reviews:
- Spawn a **fresh isolated `plan-reviewer` (or `reviewer`)** with zero parent reasoning history, passing only: the confirmed spec, the final `git diff`, and the `tester` output.
- Require a `PASS / FAIL` verdict with concrete file/test evidence for **every numbered AC** (missing evidence = `FAIL`).
- On any `FAIL`, send only the failing AC back through `implement` (capped at **2 AC-fix rounds** total).

## Step 5 — Summary

Present: confirmed spec link/summary, execution level used, test + review verdicts, and the final numbered AC checklist with evidence.

## Error recovery

| Failure condition | Recovery action |
| --- | --- |
| User changes scope mid-implementation | Pause coding, update only the affected spec sections/ACs, and obtain re-confirmation before resuming `implement`. |
| AC remains `FAIL` after 2 fix rounds | Stop looping, preserve workspace state, and present the failing ACs with concrete gaps for user decision. |
| `tester` reports `NO_TEST_HARNESS` | Mark automated-test ACs as needing manual verification steps and ask the user whether to accept manual evidence. |
| Read-only / Plan Mode active after confirmation | Run `planner` against the confirmed spec, present the reviewed plan, and stop before any edit. |
