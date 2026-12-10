# Phased Migration Plan Format (`--plan`)

Treat the preceding audit as authoritative input — do not re-audit and do not write implementation code.

## Required sections
1. **Planning Overview:** approach, sequencing rationale, explicit out-of-scope items, assumptions, and unknowns.
2. **Phased Plan:**
   - **Phase 1 — Safe Structural Refactors** (behavior-preserving, low blast radius)
   - **Phase 2 — Behavior-Preserving Logic Extraction** (moderate risk)
   - **Phase 3 — Architectural Shifts** (high impact, requires safety nets)
3. **Change Breakdown Table:** change, impacted files/packages, change type (`move | extract | rename | refactor`), risk (`Low | Medium | High`), rollback strategy, validation command.
4. **Trade-Offs & Rejected Alternatives:** why certain refactors are prioritized or deferred.
5. **Safety Nets:** tests, feature flags, or compatibility checks required before starting each phase.
6. **Approval Gate:** end with an explicit checkpoint asking whether to proceed with Phase 1 only (e.g., *"Approve Phase 1 to proceed with `/implement` or `/divide-and-conquer`?"*). Stop and wait.
