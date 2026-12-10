---
# Copy this file to <your-project>/.claude/rules/code-style.md
# Adjust paths to match only the languages/modules where you want these conventions applied.
paths:
  - "**/*.java"
  - "**/*.kt"
  - "**/*.ts"
  - "**/*.tsx"
  - "**/*.py"
---

# Project Code Style (Scoped — Not Global)

Apply these rules **only to code you are creating or directly modifying for the current task**. Do **not** perform opportunistic refactoring on untouched methods or unrelated files (no automatic Boy Scout Rule — keep diffs focused and reviewable).

> Prefer deterministic linters/formatters (ESLint `max-depth`/`no-else-return`/`id-denylist`, Checkstyle/Spotless, Ruff) via `PostToolUse` hooks over relying on prose alone.

## 1. Object Calisthenics (core three)

- **Max one indentation level per method:** avoid nested `if`/`for`/`while`; extract inner blocks into well-named helper methods.
- **No `else` keyword:** prefer guard clauses / early returns; if genuine two-way branching cannot use early returns or polymorphism, extract that branching into a dedicated method.
- **No abbreviations:** use explicit domain names (`CustomerRepository` instead of `CustRepo`, `calculateTotalOrderValue` instead of `calcTotVal`).

## 2. Vertical spacing between logical blocks

Add exactly one blank line between distinct logical blocks inside a function body (guard clauses vs. next step, declarations vs. operations, distinct setup blocks, final `return`). Never add blank lines inside a single logical block.

## 3. Zero explanatory comments

Never add narrative, inline, or TODO comments to code — comments rot and bias future models reviewing or editing the file. Rely on explicit domain naming and small single-responsibility methods. Only functional compiler/runtime directives (e.g. shebangs, `//go:embed`) or public API docs explicitly required by the repository are allowed.
