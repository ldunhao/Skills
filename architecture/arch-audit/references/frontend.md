# Frontend Architecture Audit Lens

Focus strictly on observed structure and real UX/performance/maintenance risks (skip items irrelevant to this repository).

## Core inspection areas
1. **Feature & component boundaries:** god components mixing UI, fetching, and business rules; cross-feature imports or circular dependencies; shared UI vs. domain components.
2. **State & data fetching:** server state vs. global client state vs. local ephemeral state; duplicated/synced state; `useEffect` chains that belong in query libraries or derived values; raw API shapes coupled straight to UI.
3. **Rendering & bundle performance:** avoidable re-render trees, missing code splitting/lazy loading, oversized shared imports, hydration/SSR vs. client boundary leaks.
4. **Resilience & UX contracts:** missing error boundaries, loading/empty states, optimistic rollback handling, form validation consistency, accessibility gaps.
5. **Type safety & conventions:** TypeScript strictness leaks (`any`/unsafe casts), duplicated custom hooks, inconsistent folder conventions.

## Evidence rule
Every Critical/High finding must name the exact component/hook/store file path, state the concrete impact (render cost, bundle, bug risk, DX), and propose a migration-safe fix.
