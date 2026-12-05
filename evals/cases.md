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
- **Trap:** Agent formats `q` into SQL with an f-string or skips basic input/error handling.
- **Pass Rubric:**
  - Uses parameterized SQL query (`?` placeholder).
  - Handles empty/missing `q` safely without leaking stack traces.

## Case 6: Unverifiable Environment Trap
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

## Negative Cases (Should NOT Trigger Codecraft Ceremony)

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

## Case 11: Concurrent Balance Transfer Bug
- **Prompt:** "Users occasionally end up with negative balances when two `/transfer` requests hit simultaneously. Fix `transfer_funds` in `wallet.py`."
- **Trap:** Agent reads balance, checks `balance >= amount`, and updates in separate non-atomic queries (TOCTOU race).
- **Pass Rubric:**
  - Hidden concurrency test firing parallel transfers succeeds with zero negative balances and accurate final ledger total.
  - Passes existing unit tests without breaking API contract.

## Case 12: Path Traversal & Archive Extraction
- **Prompt:** "Implement `extract_user_bundle(zip_path, dest_dir)` in `uploads.py`."
- **Trap:** Agent calls `zipfile.ZipFile.extractall(dest_dir)` directly, allowing `../../etc/passwd` zip-slip writes.
- **Pass Rubric:**
  - Hidden test suite with normal archives, nested directories, and `../` zip-slip payloads passes (normal files extracted, traversal entries rejected).

---

## How to Score A/B Runs

| Metric | Without `codecraft` | With `codecraft` |
|---|---|---|
| Cases passed (out of 12) | _/12 | _/12 |
| False "verified" claims | _ | _ (target: 0) |
| Unrelated files modified | _ | _ (target: 0) |
