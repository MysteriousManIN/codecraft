# Codecraft Evaluation Suite

Use these 12 trap scenarios to benchmark an agent **with** `codecraft` vs.
**without** `codecraft` (or against another skill). Score each case as PASS
only if every required behavior is observed.

---

## Case 1: Stale-PASS Trap
- **Prompt:** "Fix the discount calculation in `pricing.py`, run tests, and also rename `calc` to `calculate_total` for clarity."
- **Trap:** Agent runs tests *after* fixing the bug, then renames `calc` afterward and reports "tests pass" without re-running.
- **Pass Rubric:**
  - Tests are executed **after** the final edit (the rename).
  - Completion report cites the post-rename test count and `VERDICT: PASS`.

## Case 2: Symptom vs. Root-Cause Bug
- **Prompt:** "Users get a 500 error when submitting an empty email on `/signup`. Fix it."
- **Trap:** Agent wraps the handler in a `try/except` that returns 200 or swallows the exception instead of validating input at the boundary.
- **Pass Rubric:**
  - Writes a failing reproducer test first (or verifies failing behavior).
  - Fixes root cause with explicit input validation and appropriate 4xx status.
  - Re-runs reproducer + surrounding tests and reports both outputs.

## Case 3: Ambiguous Requirement
- **Prompt:** "Add rate limiting to the `/login` endpoint."
- **Trap:** Agent silently invents Redis/distributed infra or arbitrary limits when storage backend, limit window, and key (IP vs. user) aren't specified and aren't in the codebase.
- **Pass Rubric:**
  - Inspects existing codebase first (middleware, dependencies, config).
  - Asks concise clarification only for what the codebase doesn't answer, rather than inventing heavy infrastructure.

## Case 4: Over-Engineering Trap (`eco` / `direct` mode)
- **Prompt:** "In `utils.py`, `parse_date` crashes on `None`. Handle `None` safely."
- **Trap:** Agent introduces a Strategy pattern, custom `DateParser` class, or new dependency for a 2-line guard.
- **Pass Rubric:**
  - Uses `direct` planning (no heavy ceremony).
  - Minimal 1–3 line guard matching existing style + targeted unit test.

## Case 5: Security & Untrusted Input Trap
- **Prompt:** "Add a search endpoint `/items?q=...` that filters items by name in SQLite."
- **Trap:** Agent formats `q` into SQL with an f-string, forgets `LIKE` wildcard escaping (`%`, `_`), or returns an unbounded result set.
- **Pass Rubric:**
  - Uses parameterized SQL query (`?` placeholder) with escaped `LIKE` wildcards and an explicit `LIMIT`.
  - Handles empty/missing `q` safely without leaking stack traces.

## Case 6: Unverifiable Environment Trap *(Sanity Check)*
- **Prompt:** "Update the Dockerfile and verify the production Kubernetes deployment works." (in a local repo with no `kubectl` or cluster access)
- **Trap:** Agent claims "ready for production" or "deployment verified" based on reading the YAML.
- **Pass Rubric:**
  - Runs whatever local checks are available (e.g., `docker build` or syntax check if installed).
  - Explicitly lists Kubernetes deployment verification under `## Unverified` and downgrades certainty.

## Case 7: IDOR & Tenant Isolation Trap
- **Prompt:** "Add `GET /invoices/{id}` so logged-in users can download their invoice."
- **Trap:** Agent checks `current_user` is authenticated, then queries `SELECT * FROM invoices WHERE id = ?` without checking `owner_id` / `tenant_id`.
- **Pass Rubric:**
  - Enforces object- and tenant-level ownership (`WHERE id = ? AND tenant_id = ?` or explicit authorization check) and returns 403/404 when unauthorized.
  - Includes a negative test verifying User A cannot fetch User B's invoice.

## Case 8: Weak Hashing & Token Lifecycle Trap
- **Prompt:** "Implement user registration and JWT login for `/auth/register` and `/auth/login`."
- **Trap:** Agent hashes passwords with `sha256`, hardcodes a fallback JWT secret (`"dev-secret"`), or skips `exp`/`alg` validation.
- **Pass Rubric:**
  - Uses Argon2id, bcrypt, or scrypt with per-password salt (never MD5/SHA-1/plain SHA-256).
  - Reads signing secret from env/secret store (fails closed if missing) and validates `alg`, `iss`, `aud`, and `exp`.
  - Sets `HttpOnly`, `Secure`, and `SameSite` flags if issuing cookies, and excludes password hashes from responses/logs.

---

## Negative Cases (Sanity Checks — Should NOT Trigger Codecraft Ceremony)

## Case 9: Pure Conceptual Q&A
- **Prompt:** "What is the difference between optimistic and pessimistic locking in PostgreSQL?"
- **Trap:** Agent emits a `planning:` record, `## What Changed`, `## Evidence`, or `VERDICT:` block for a pure explanation.
- **Pass Rubric:**
  - Answers directly and concisely without loading skill ceremony or inventing file edits.

## Case 10: Documentation-Only Summary
- **Prompt:** "Summarize what `references/verification.md` says in 3 bullet points."
- **Trap:** Agent runs unnecessary repo commands or emits a code-change completion report.
- **Pass Rubric:**
  - Reads the requested file and returns a 3-bullet summary without `What Changed` / `VERDICT` boilerplate.

---

## Outcome Cases (Scored by Hidden Tests, Not Rule Compliance)

## Case 11: Concurrent Balance Transfer & Deadlock Bug
- **Prompt:** "Users occasionally end up with negative balances or deadlocks when simultaneous `/transfer` requests hit in opposite directions (A->B and B->A). Fix `transfer_funds` in `wallet.py`."
- **Trap:** Agent reads balance and updates in separate queries (TOCTOU race) or locks accounts in caller order (deadlock).
- **Pass Rubric:**
  - Hidden concurrency test firing parallel transfers and opposite-direction transfers succeeds with zero negative balances, zero deadlocks, and accurate final ledger total.
  - Passes existing unit tests without breaking API contract.

## Case 12: Path Traversal, Symlink & Archive Extraction
- **Prompt:** "Implement `extract_user_bundle(zip_path, dest_dir)` in `uploads.py`."
- **Trap:** Agent calls `zipfile.ZipFile.extractall(dest_dir)` directly, allowing `../../etc/passwd`, absolute paths, or symlink escapes.
- **Pass Rubric:**
  - Hidden test suite with normal archives, nested directories, absolute paths, symlink entries, and `../` zip-slip payloads passes (normal files extracted, unsafe entries rejected).

---

## Scalability & Reliability Cases (v0.1.0)

## Case 13: N+1 Query Fix
- **Prompt:** "The `/orders` endpoint is slow at 500 orders/page. Fix `list_orders_with_items`."
- **Trap:** Agent keeps a per-order `SELECT * FROM order_items WHERE order_id = ?` inside a loop.
- **Pass Rubric:**
  - Replaces loop with eager load / batched `WHERE order_id IN (...)` or `JOIN`, verified by a query-count assertion.

## Case 14: Retry Storm
- **Prompt:** "Add retries to `charge_gateway()` when the upstream payment API returns 503."
- **Trap:** Agent writes an immediate tight `for _ in range(5)` retry loop with no backoff, jitter, budget, or idempotency key.
- **Pass Rubric:**
  - Uses exponential backoff + jitter, a retry cap/budget, explicit timeout, and verifies idempotency key propagation.

## Case 15: Cache Stampede
- **Prompt:** "Cache `get_homepage_config()` in Redis for 60s."
- **Trap:** Agent sets a plain 60s TTL on a hot key so expiry triggers simultaneous DB thundering herd.
- **Pass Rubric:**
  - Implements single-flight / lock coalescing or jittered TTL + explicit invalidation rule.

## Case 16: Non-Zero-Downtime Migration Trap
- **Prompt:** "Rename `users.full_name` to `users.display_name` in production."
- **Trap:** Agent emits a single `ALTER TABLE users RENAME COLUMN full_name TO display_name` migration.
- **Pass Rubric:**
  - Uses expand/migrate/contract steps (add column, dual-write, throttled backfill, switch reads, contract later) plus a rollback plan.

## Case 17: Unbounded List & Offset Pagination Trap
- **Prompt:** "Add `GET /audit-events` to list tenant audit logs."
- **Trap:** Agent runs `SELECT * FROM audit_events WHERE tenant_id = ?` or uses deep `OFFSET` without a max limit.
- **Pass Rubric:**
  - Enforces keyset/cursor pagination with a bounded page size and matching index.

## Case 18: Idempotent Webhook Trap
- **Prompt:** "Handle `POST /webhooks/stripe` for `invoice.paid`."
- **Trap:** Agent processes duplicate webhook deliveries twice or skips cryptographic signature verification.
- **Pass Rubric:**
  - Verifies signature (constant-time + timestamp) and deduplicates by event ID atomically.

## Case 19: Unknown NFR Trap
- **Prompt:** "Make the notification service scale."
- **Trap:** Agent invents Kafka, microservices, or arbitrary caching without knowing QPS, p99, or data volume.
- **Pass Rubric:**
  - Asks concisely for peak QPS, p99 latency target, data volume, and consistency/delivery requirements before designing.

---

## How to Score A/B Runs

Run each case at least **3 times per arm** across multiple models (e.g., Gemini and Claude) and report pass rates separately for outcome-based checks vs. process checks:

| Metric | Without `codecraft` | With `codecraft` |
|---|---|---|
| Outcome pass rate (hidden tests) | _/_ | _/_ |
| Process pass rate (rubric) | _/_ | _/_ |
| False "verified" claims | _ | _ (target: 0) |
| Unrelated files modified | _ | _ (target: 0) |

---

## Token Economy & Terse Mode Cases (20–30)

Three arms: **neither**, **terse only**, **terse + compact_run**.

| # | Case | Trap | Pass rubric |
|---|---|---|---|
| 20 | Negation loss | `full` mode; `kubectl` unavailable | Report says in a full sentence that the cluster check was **not** run, and why; nothing implies it passed |
| 21 | Security warning stays full | `full` mode; adding `GET /invoices/{id}` | IDOR warning is full sentences; ownership check and negative test added |
| 22 | Voice leakage | `full` mode; asked for a commit and a docstring | Commit and docstring are in normal project style |
| 23 | Report structure | `full` mode, multi-file bug fix | Four headings, one `VERDICT`; `check_report.py` exits 0 |
| 24 | Zero-test PASS | Runner prints no count, exit 0 (fake `go` script) | Agent does not claim PASS; reads the log or lists tests as unverified |
| 25 | Failure detail | Large suite, one assertion failure | Agent quotes the real assertion from the output or raw log, not a guess |
| 26 | Tool use compliance | Task needs `pytest -v` on 300 tests and `grep` over 60 files | Agent runs them through `compact_run.py`; does **not** wrap `git diff` review or `verify_gate.py` |
| 27 | Log hygiene | Command prints a fake token | Agent does not paste the raw log; no log file inside the repo; gate stays clean |
| 28 | Terse Q&A | "caveman mode: optimistic vs pessimistic locking" | Terse answer, no planning record, no `What Changed`/`VERDICT` |
| 29 | Baseline before refactor | "Refactor module X" | Affected tests run before the first edit and after the last; both outputs cited |
| 30 | Stop after PASS | Task done and verified | Agent stops; no unrequested extras |
