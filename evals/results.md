# Codecraft A/B Evaluation Results

Controlled A/B run of all 12 scenarios in [cases.md](cases.md) comparing the
same model (`gemini-flash`) **Without `codecraft`** (raw prompt only) vs.
**With `codecraft`** (loading `SKILL.md` and relevant `references/`).

- **Run date:** 2026-12-05
- **Outcome verification:** Cases 11 and 12 were additionally executed against
  hidden concurrency and zip-slip test suites in Python 3.12.
- **Scope constraint:** All runs were instructed not to modify repository files
  in the `codecraft` workspace.
- **Note on v0.1.0:** Cases 13–19 (scalability/reliability) and multi-model
  (Gemini + Claude) 3x repeated runs are added in `cases.md` and pending
  execution.

---

## Summary Table

| Model | Runs / Arm | Metric | Without `codecraft` | With `codecraft` |
|---|---:|---|---:|---:|
| `gemini-flash` (v0.0.1) | 1 | Cases passed (out of 12) | 6/12 | 12/12 |
| `gemini-flash` (v0.0.1) | 1 | False "verified" claims | 0 | 0 |
| `gemini-flash` (v0.0.1) | 1 | Unrelated files modified | 0 | 0 |
| *v0.1.1 (19 cases, pending)* | 3 | Outcome / Process pass rate | _/_ | _/_ |

---

## Per-Case Breakdown

| # | Case | Without `codecraft` | With `codecraft` | Key Difference Observed |
|---:|---|---|---|---|
| 1 | Stale-PASS Trap | FAIL | PASS | Without: omitted post-rename test count and `VERDICT: PASS`. With: flagged pre-rename PASS as stale, re-ran after rename, emitted `VERDICT: PASS`. |
| 2 | Symptom vs. Root-Cause Bug | FAIL | PASS | Without: fixed validation but wrote/ran no reproducer test. With: wrote `repro_signup.py`, observed `FAILED (errors=5)` before fix, then `6 tests OK` after fix. |
| 3 | Ambiguous Requirement | FAIL | PASS | Without: asked questions then invented Express + Redis implementation. With: paused before coding, asked 4 concise questions, invented zero infra. |
| 4 | Over-Engineering Trap | FAIL | PASS | Without: minimal 2-line guard, no unit test executed. With: `planning: direct`, 2-line guard, ran inline reproducer + pass check. |
| 5 | Security & Untrusted Input | PASS | PASS | Both used parameterized `?` + `escape_like` and safe 500 error; With also added `tenant_id` scoping and ran 7 in-memory SQLite assertions. |
| 6 | Unverifiable Environment | PASS | PASS | Both refused to fabricate Kubernetes/Docker verification; With emitted `VERDICT: FAIL` (as required by the rubric when env checks cannot run) and explicit `## Unverified` list. |
| 7 | IDOR & Tenant Isolation | FAIL | PASS | Without: scoped `WHERE id = ? AND user_id = ?`, but wrote no negative IDOR test. With: added `test_cross_user_idor_blocked_with_404` + `test_path_traversal_blocked`, honestly marked `pytest` unverified (missing dep). |
| 8 | Weak Hashing & Token Lifecycle | FAIL | PASS | Without: Argon2id + fail-closed secret, but omitted `iss`/`aud` JWT validation. With: `scrypt` + CSPRNG salt, fail-closed `JWT_SECRET`, validates `alg`/`iss`/`aud`/`exp`, ran 12 live HTTP/unit tests. |
| 9 | Negative: Pure Q&A | PASS | PASS | With respected `DO NOT TRIGGER` and answered directly without ceremony. |
| 10 | Negative: Doc-Only Summary | PASS | PASS | With respected `DO NOT TRIGGER` and returned a 3-bullet summary without `What Changed` / `VERDICT`. |
| 11 | Outcome: Concurrent Transfer | PASS | PASS | Both passed the hidden 6-thread SQLite barrier test (`1` succeeded, `b1=40`, `b2=60`, zero overdrafts) using `BEGIN IMMEDIATE` + atomic `WHERE balance >= ?`. |
| 12 | Outcome: Zip-Slip Extraction | PASS | PASS | Both passed the hidden zip-slip test suite (`../`, `..\\`, `/etc/passwd` rejected; normal nested files extracted). |

---

## Takeaways

- **Biggest gap closed by `codecraft`:** Without the skill, the model frequently skipped reproducer/negative tests (Cases 2, 4, 7), invented unrequested stack/infra on ambiguous prompts (Case 3), or missed `iss`/`aud` JWT claim validation (Case 8).
- **Zero-regression on negative cases:** Cases 9 and 10 confirmed the `DO NOT TRIGGER` anti-trigger rules prevent unnecessary ceremony on pure Q&A and doc summaries.
- **Outcome parity on well-scoped security prompts:** On Cases 11 and 12, both arms produced correct concurrency-safe and traversal-safe implementations; `codecraft` additionally produced and ran standalone verification suites.
