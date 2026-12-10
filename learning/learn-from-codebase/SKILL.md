---
name: learn-from-codebase
description: Explain a software engineering concept, design pattern, or architectural mechanism already implemented in the current project using real code evidence, followed by codebase-anchored Q&A rounds. Supports both explaining a named concept and discovering patterns present in the repository.
---

Explain how and why a technical concept is applied in the **current codebase**, strictly grounded in real files and symbols, then reinforce understanding with codebase-specific Q&A rounds.

## Core Principles

- **Implemented code only — zero fabrication.** This skill explains ONLY concepts that are genuinely implemented in the current repository.
- **Honest refusal on missing concepts.** If the user asks about a concept that is **not** actually implemented in the codebase, clearly report that no real implementation was found (listing where you looked) and **stop**. Never invent a fake connection or fall back to a generic textbook lecture (you may suggest running `learn-topic` or switching to Discovery Mode instead).
- **Language:** Always respond, explain, and quiz in the **same language as the user's prompt** (e.g., Brazilian Portuguese when prompted in Portuguese).
- **Token efficiency:** Never read the entire codebase into the main context. Scope first using the cheapest available model, then read only the files that compose the chosen concept.

## Phase 1 — Low-Cost Discovery & Scoping (Cheapest Model Subagent)

Before reading implementation files in the main context, delegate initial triage to a **read-only subagent running on the cheapest/fastest model available in your host agent**:

- **Antigravity:** `invoke_subagent` with `TypeName: "research"` and `Model: "flash_lite"`
- **Claude Code:** subagent/Task with `model: "haiku"`
- **Codex / Gemini / other agents:** lightweight/cheapest available model (e.g., Lua, Hydrogen, mini, flash-lite). If subagents are unavailable, run targeted read-only search commands (`rg`, glob/tree) without reading full unrelated files.

Instruct the discovery subagent to inspect **only** the directory layout, project manifests/dependencies (`package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, `pom.xml`, `docker-compose*`, etc.), and targeted keyword/symbol searches (`rg`/grep) — **never** reading the entire repo.

### Mode A — Guided Discovery (user did not name a specific concept)
Example triggers: *"What interesting patterns exist in this project?"*, *"Help me learn from this codebase"*.
1. Have the cheap subagent identify **5 to 8 concrete, genuinely implemented concepts/patterns** in the project (e.g., Saga Pattern, Outbox Pattern, Circuit Breaker, CQRS, Dependency Injection container, Event Bus, Rate Limiter, Repository + Unit of Work), returning for each: name, 1-line role in this project, and the exact key file paths.
2. Present the numbered list to the user and ask them to pick **one** concept to study. Wait for their choice before Phase 2.

### Mode B — Specific Concept (user named a concept)
Example triggers: *"Explain how the Saga Pattern is implemented here"*, *"Why did we use Event Sourcing in this project?"*.
1. Have the cheap subagent search specifically for files, symbols, and entrypoints implementing that concept.
2. Require the subagent to return either:
   - `NOT_FOUND` (with the search terms and directories checked), OR
   - A minimal, scoped list of the exact files and line ranges that implement the concept plus its direct entrypoints/boundaries.
3. If `NOT_FOUND`: inform the user honestly, summarize what was checked, and **stop** (offering Discovery Mode or `learn-topic`).

## Phase 2 — Scoped Deep Read (Main Agent)

Once a real concept is confirmed (from Mode A selection or Mode B match):

- Read **only the specific files/sections that compose the concept** (and immediate interfaces/callers/config if needed to understand why it exists).
- Do **not** read unrelated modules of the repository.

## Phase 3 — Concise Project-Grounded Explanation

Deliver a crisp, high-signal explanation following this exact structure:

1. **Why It Exists in This Project**: **1–2 short paragraphs (at most ~5 lines each)** explaining what problem this pattern solves *in this specific system* and how it fits the project's domain/architecture.
2. **How It Is Implemented**: Concise step-by-step execution flow (short bullets + optional brief ASCII/Mermaid diagram) with **mandatory citations to real files, symbols, and line ranges** (e.g., `src/orders/order.saga.ts:42-95`).
3. **Real Tradeoffs in This Project**:
   - **Benefits gained here**: concrete advantages observed in this codebase.
   - **Downsides & Overhead here**: actual complexity, latency, coupling, or maintenance costs introduced by this implementation.
4. **Theory vs. Reality (Deviations & Risks)**: Explicitly note where this implementation differs from the textbook pattern (e.g., missing idempotency key, in-memory state instead of durable log, partial compensation, simplified abstraction) and any resulting technical debt or edge cases.

## Phase 4 — Codebase-Anchored Interactive Quiz Rounds

Immediately after the explanation, begin **Round 1, Question 1** grounded strictly in the **real files, symbols, and flows of this project**.

### Quiz Rules

- **One question at a time.** Wait for the user's answer before moving on.
- **3 to 5 questions per round** (capped at 5), **maximum of 3 rounds total**:
  - **Round 1 — Codebase Mechanics**: tracing the actual flow, responsibilities of specific files/classes, and state transitions in this repo.
  - **Round 2 — Rationale, Tradeoffs & Deviations**: why this design choice was made here, what overhead it introduces, and where it diverges from theory.
  - **Round 3 — Failure Modes & Evolution**: *"In `<File/Symbol>`, what happens if step X fails or times out?"*, *"What breaks if we change Y?"*, or how to safely fix a deviation/tech debt spotted in the code.
- **Short feedback after every answer**: confirm or correct concisely, pointing back to the exact file/symbol when helpful.
- **Retest weak spots**: track missed or partial answers and retest them from a new angle in the next round.
- **Between-round checkpoint**: show a brief mini-recap (score + gaps) and ask whether to continue to the next round or stop. Respect early exit at any time.

## Phase 5 — Wrap-Up & Optional Export

When the quiz ends:

1. Show a short final recap: **Mastered** vs **To Review** (anchored to the codebase).
2. **Chat-only by default**: never write files to the user's project automatically.
3. Offer to export a clean Markdown study note if the user asks for one (and ask where they want it saved so it doesn't clutter the repo unintentionally).
