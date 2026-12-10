# Backend Architecture Audit Lens

Focus strictly on observed structure and real runtime/maintenance risks (skip items irrelevant to this repository).

## Core inspection areas
1. **Boundaries & layers:** controller/handler vs. domain/service vs. persistence/infrastructure; DTOs leaking into domain or ORM entities leaking to APIs.
2. **Cohesion & smells:** god services, anemic domain logic scattered across helpers, circular dependencies, duplicated validation/mapping/orchestration.
3. **Data & consistency:** transaction boundaries, N+1 or unbounded queries, multi-tenant isolation, idempotency on retries/webhooks/consumers.
4. **Async & integrations:** sync vs. event/webhook flow mixing, missing retry/DLQ/backoff contracts, signature verification or secret handling gaps.
5. **Evolution & testability:** hard-to-mock static/global dependencies, package layout friction (layer-based vs. feature-based trade-off).

## Evidence rule
Every Critical/High finding must name the exact package/file path, explain the concrete failure or velocity impact, and propose an incremental migration step.
