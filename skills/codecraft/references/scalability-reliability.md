# Scalability & Reliability Checklist

Load this when touching hot paths, queues, caches, database schemas or
migrations, external calls, or when non-functional requirements (NFRs) apply.

---

## 1. NFR Intake

If the codebase or prompt does not state the scale targets, ask concisely
before designing:

- **Throughput:** expected and peak QPS / RPS, or job rate.
- **Latency:** p50 / p95 / p99 budget for the operation.
- **Data volume:** current row/object count, growth rate, and retention.
- **Read/write ratio** and **consistency model** (strong vs. eventual).
- **Availability SLO** and **cost/capacity** constraints.

For `deep` planning, include a back-of-the-envelope capacity & cost estimate
(memory, QPS per instance, DB connections, storage growth).
**Verify:** NFRs are recorded in the planning block (`nfr: ...`) and matched to
the design.

---

## 2. Concurrency & Distributed Correctness

- [ ] **Idempotency:** Mutating endpoints, webhooks, and consumers require
      idempotency keys (deduplicated atomically in storage).
- [ ] **Outbox pattern:** DB state + event/queue publish in the same system
      use a transactional outbox rather than dual writes.
- [ ] **Atomic state transitions:** Protect balances, inventory, and quotas
      with optimistic versioning, `SELECT ... FOR UPDATE`, or atomic conditional
      updates (`WHERE balance >= ?`).
- [ ] **Distributed locks:** Every lock has a bounded TTL and a monotonic
      fencing token validated by the downstream resource.
- [ ] **No wall-clock ordering:** Never rely on `time.time()` / `Date.now()`
      across nodes for ordering or uniqueness; use monotonic sequences or DB
      transactions.
- **Verify:** Concurrent/duplicate execution test proves zero lost updates or
  double-processing.

---

## 3. Resilience

- [ ] **Timeouts:** Every outbound HTTP, RPC, DB, and queue call has an
      explicit connect + read timeout.
- [ ] **Bounded retries:** Retry *only* idempotent operations using
      exponential backoff + jitter + a retry budget (cap total retries).
- [ ] **Circuit breakers & bulkheads:** Isolate slow dependencies so one
      failing downstream cannot exhaust all worker threads/connections.
- [ ] **Backpressure & load shedding:** Bound internal queues; reject excess
      load fast (429/503) instead of OOMing.
- [ ] **Graceful shutdown:** Stop accepting new work, drain in-flight requests
      within a deadline, and close pools cleanly.
- **Verify:** Failure-injection or timeout test confirms bounded latency and
  clean degradation.

---

## 4. Data Layer & Caching

- [ ] **Query plans:** Run `EXPLAIN` (or `EXPLAIN ANALYZE`) on every new or
      modified query against a realistic dataset.
- [ ] **Indexes & N+1:** Indexes match `WHERE`/`ORDER BY` clauses; loops do
      not issue per-item queries (batch or eager-load instead).
- [ ] **Keyset pagination:** Use cursor/keyset pagination for large tables —
      never unbounded `SELECT *` or deep `OFFSET`.
- [ ] **Batch writes & pool sizing:** Batch bulk inserts/updates; verify
      `pool_size * max_instances <= db_max_connections`.
- [ ] **Hot partitions:** Avoid monotonically increasing partition keys or
      single-tenant hot shards.
- [ ] **Cache discipline:** Every cache entry has a TTL, an explicit
      invalidation rule, and stampede protection (single-flight / request
      coalescing or jittered TTL).
- **Verify:** Query-count assertion or `EXPLAIN` output shows index usage and
  bounded rows scanned.

---

## 5. Zero-Downtime Rollouts & Migrations

- [ ] **Expand / migrate / contract:** Add new column/table -> dual-write or
      backfill -> switch reads -> drop old column in a *later* release.
- [ ] **No destructive same-release renames/drops:** Never drop or rename a
      column/enum in the same release that stops using it.
- [ ] **Throttled backfills:** Run data backfills in bounded batches with
      sleep/lag checks, never a single table-locking `UPDATE`.
- [ ] **Backward-compatible APIs:** New fields are optional; old clients
      continue working during rolling deploys.
- [ ] **Feature flags, canary & rollback:** High-risk changes ship behind a
      flag with a documented, tested rollback path.
- **Verify:** Migration runs cleanly against a non-empty schema and old/new
  code compatibility is confirmed.

---

## 6. Observability

- [ ] **Structured logs** with correlation/request IDs (never log secrets/PII).
- [ ] **RED / USE metrics:** Rate, Errors, Duration on services; Utilization,
      Saturation, Errors on resources/queues/pools.
- [ ] **Distributed tracing** spans on new hot paths and outbound calls.
- [ ] **Actionable alerts** defined for each new failure mode (saturation,
      dead-letter growth, elevated p99, error-budget burn).
- **Verify:** New critical path emits correlation IDs and key metrics/alerts
  are documented or tested.

---

## 7. Performance Proof

- [ ] **Before/after benchmark:** Run a repeatable benchmark or load test on
      the same data size before and after the change.
- [ ] **Report percentiles:** Include `p50`, `p95`, `p99`, and throughput
      (QPS) against the stated NFR target.
- **Verify:** Observed benchmark output matches or beats the NFR budget.
