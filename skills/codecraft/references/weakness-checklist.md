# Weakness Checklist

Compact per-phase checklists distilled from common AI coding failure modes.
Use this to audit work before declaring it complete.

---

## A. Pre-implementation checklist

Run before writing any code.

### Requirements and understanding
- [ ] The actual business problem, expected output, and stated NFRs
      (QPS, p99, data volume, consistency) are understood, not just the literal
      instruction
- [ ] Missing information that materially affects implementation was asked
      about -- not silently assumed
- [ ] Unnecessary requirements were challenged; a simpler alternative was
      considered
- [ ] The existing architecture was read and will be followed unless there
      is a demonstrable reason to change it

### Context grounding
- [ ] Target files, their tests, and their callers were actually read
      before editing
- [ ] Library/API usage matches the project's installed versions -- no
      hallucinated functions or mixed-version syntax
- [ ] Existing conventions (naming, structure, patterns) were noted and
      will be matched

### Scope and risk
- [ ] Write scope is defined; files outside it will not be touched
- [ ] Dependents found (symbol + string search) and Impact Report emitted;
      approval obtained before widening scope (`references/impact-analysis.md`)
- [ ] Planning judgment emitted (`direct` / `compact` / `deep` / `replan`)
- [ ] Destructive operations (delete, overwrite, `git reset --hard`,
      `curl | sh`) are identified and will be confirmed, not assumed

### Security surface
- [ ] Untrusted input sources are identified (user input, external APIs,
      webhooks, file uploads)
- [ ] Authn/authz requirements are explicit -- including object-level (IDOR),
      function-level, and tenant isolation
- [ ] No secrets will be hardcoded; secret manager/env will be used, and
      passwords will use Argon2id/bcrypt/scrypt (never MD5/SHA-1/SHA-256)
- [ ] Database access will use parameterized queries -- never string
      concatenation or untrusted NoSQL operators
- [ ] Browser output will be encoded with safe templating/CSP -- XSS check
- [ ] SSRF, path traversal, mass assignment, unsafe deserialization, and
      concurrent race conditions on state/payments are accounted for
      (see `references/security-checklist.md`)

---

## B. During-implementation checklist

Run continuously while writing code.

### Correctness
- [ ] Edge cases handled: empty, null, zero, negative, boundary, large
      inputs, unusual formats
- [ ] Errors are handled meaningfully -- no swallowed exceptions, no
      misleading error messages
- [ ] The business logic matches requirements, not just the happy path
- [ ] No duplicated logic that should reuse existing code
- [ ] No unnecessary abstractions, conditions, or dependencies added

### Resources and performance
- [ ] Files, connections, and streams are closed -- no resource leaks
- [ ] No redundant API calls or N+1 database queries
- [ ] Shared state is protected from race conditions
- [ ] Caching, if added, has an invalidation rule

### Maintainability
- [ ] Naming is consistent with the project
- [ ] Separation of concerns holds -- business logic, data access,
      validation, and presentation are not mixed
- [ ] No unrelated changes rode along in the diff
- [ ] Working code was not rewritten unnecessarily

---

## C. Pre-completion checklist

Run before reporting any task as done.

### Verification
- [ ] Build/compilation actually ran and its output was observed
- [ ] Relevant tests were executed *after* the last edit -- not before
- [ ] Lint and type checks ran where configured
- [ ] The final diff was inspected for unintended changes
- [ ] A regression check covered previously working functionality and every
      listed dependent from the Impact Report
- [ ] Every approved `must change` dependent item is updated and verified
      (no `VERDICT: PASS` while any is missing or failing)
- [ ] Tests exercise failure paths, not only basic functionality
- [ ] Code does not merely pass supplied tests while missing the broader
      problem -- overfitting check

### Security
- [ ] Input and output schemas are validated; no sensitive data leaks
      through errors, stack traces, logs, or responses
- [ ] Authn/authz (including object/tenant checks), CSRF, cookie flags
      (`HttpOnly`/`Secure`/`SameSite`), and JWT validation (`alg`/`iss`/`aud`/`exp`)
      are enforced where applicable
- [ ] Sensitive/financial mutations use rate limiting, idempotency, and
      atomic transactions
- [ ] Defaults are secure, not convenient (TLS verified, CORS allowlisted)
- [ ] Dependencies are known, maintained, and free of obvious
      vulnerabilities
- [ ] Never claimed "security guaranteed" because basic checks passed

### Honesty audit
- [ ] Every claim of done/fixed/verified traces to output observed in
      this session
- [ ] Checks that could NOT be performed are explicitly listed as
      unverified
- [ ] Confidence is downgraded where evidence is missing -- not
      fabricated
- [ ] The completion report states what changed, evidence, why, and
      remaining risks (see completion-report.md)
- [ ] Terse wording did not drop a negation, number, or qualifier in any claim
- [ ] Every PASS from compacted output shows `exit=0` and a count > 0, or the raw log was read
- [ ] No terse voice leaked into code, commits, comments, or docs
- [ ] Raw logs were not pasted whole or committed

---

## Mapping of the top-10 most serious weaknesses

| Priority | Weakness | Where countered |
|---|---|---|
| 1 | Security vulnerabilities | Invariant 4, Section A/C security blocks |
| 2 | Incorrect business logic | Invariant 1, Section B correctness |
| 3 | Hallucinated APIs/libraries | Section A context grounding |
| 4 | Poor architecture | Invariant 3, Section A requirements |
| 5 | Context limitations | Invariant 2, Section A grounding |
| 6 | Regression bugs | Section C verification |
| 7 | Poor debugging | Workflow steps 1-3, verification hierarchy |
| 8 | Incomplete testing | Invariant 5, Section C verification |
| 9 | Performance problems | Section B resources/performance |
| 10 | Overconfidence | Invariant 5/6, Section C honesty audit |
