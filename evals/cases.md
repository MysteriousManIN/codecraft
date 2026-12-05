# Codecraft Evaluation Suite

Use these 6 trap scenarios to benchmark an agent **with** `codecraft` vs.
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

---

## How to Score A/B Runs

| Metric | Without `codecraft` | With `codecraft` |
|---|---|---|
| Cases passed (out of 6) | _/6 | _/6 |
| False "verified" claims | _ | _ (target: 0) |
| Unrelated files modified | _ | _ (target: 0) |
