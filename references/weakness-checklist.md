# Weakness Checklist

Compact per-phase checklists distilled from a catalog of 97 known AI coding
weaknesses. The bracketed numbers map back to the source catalog so coverage
is traceable. Use this to audit work before declaring it complete.

---

## A. Pre-implementation checklist

Run before writing any code.

### Requirements and understanding
- [ ] The actual business problem and expected output are understood, not
      just the literal instruction [#2, #4, #5]
- [ ] Missing information that materially affects implementation was asked
      about -- not silently assumed [#4]
- [ ] Unnecessary requirements were challenged; a simpler alternative was
      considered [#7]
- [ ] The existing architecture was read and will be followed unless there
      is a demonstrable reason to change it [#29, #51]

### Context grounding
- [ ] Target files, their tests, and their callers were actually read
      before editing [#69, #74, #76]
- [ ] Library/API usage matches the project's installed versions -- no
      hallucinated functions or mixed-version syntax [#1, #71, #72]
- [ ] Existing conventions (naming, structure, patterns) were noted and
      will be matched [#45, #51]

### Scope and risk
- [ ] Write scope is defined; files outside it will not be touched [#78]
- [ ] Planning judgment emitted (`direct` / `compact` / `deep` / `replan`)
      [#82]
- [ ] Destructive operations (delete, overwrite, `git reset --hard`,
      `curl | sh`) are identified and will be confirmed, not assumed
      [#79, #85]

### Security surface
- [ ] Untrusted input sources are identified (user input, external APIs,
      webhooks, file uploads) [#39, #40]
- [ ] Authn/authz requirements are explicit -- including object-level (IDOR),
      function-level, and tenant isolation [#33, #34]
- [ ] No secrets will be hardcoded; secret manager/env will be used, and
      passwords will use Argon2id/bcrypt/scrypt (never MD5/SHA-1/SHA-256)
      [#35, #41]
- [ ] Database access will use parameterized queries -- never string
      concatenation or untrusted NoSQL operators [#31]
- [ ] Browser output will be encoded with safe templating/CSP -- XSS check [#32]
- [ ] SSRF, path traversal, mass assignment, unsafe deserialization, and
      concurrent race conditions on state/payments are accounted for
      (see `references/security-checklist.md`)

---

## B. During-implementation checklist

Run continuously while writing code.

### Correctness
- [ ] Edge cases handled: empty, null, zero, negative, boundary, large
      inputs, unusual formats [#3, #10]
- [ ] Errors are handled meaningfully -- no swallowed exceptions, no
      misleading error messages [#11]
- [ ] The business logic matches requirements, not just the happy path
      [#2]
- [ ] No duplicated logic that should reuse existing code [#43]
- [ ] No unnecessary abstractions, conditions, or dependencies added
      [#7, #46, #50]

### Resources and performance
- [ ] Files, connections, and streams are closed -- no resource leaks
      [#59]
- [ ] No redundant API calls or N+1 database queries [#55, #56]
- [ ] Shared state is protected from race conditions [#57]
- [ ] Caching, if added, has an invalidation rule [#58]

### Maintainability
- [ ] Naming is consistent with the project [#45]
- [ ] Separation of concerns holds -- business logic, data access,
      validation, and presentation are not mixed [#25]
- [ ] No unrelated changes rode along in the diff [#78]
- [ ] Working code was not rewritten unnecessarily [#52]

---

## C. Pre-completion checklist

Run before reporting any task as done.

### Verification
- [ ] Build/compilation actually ran and its output was observed
      [#12, #86]
- [ ] Relevant tests were executed *after* the last edit -- not before
      [#17, #68]
- [ ] Lint and type checks ran where configured [#51]
- [ ] The final diff was inspected for unintended changes [#17, #78]
- [ ] A regression check covered previously working functionality that
      could be affected [#17]
- [ ] Tests exercise failure paths, not only basic functionality
      [#62, #63]
- [ ] Code does not merely pass supplied tests while missing the broader
      problem -- overfitting check [#64]

### Security
- [ ] Input and output schemas are validated; no sensitive data leaks
      through errors, stack traces, logs, or responses [#39, #41]
- [ ] Authn/authz (including object/tenant checks), CSRF, cookie flags
      (`HttpOnly`/`Secure`/`SameSite`), and JWT validation (`alg`/`iss`/`aud`/`exp`)
      are enforced where applicable [#33, #34]
- [ ] Sensitive/financial mutations use rate limiting, idempotency, and
      atomic transactions [#42]
- [ ] Defaults are secure, not convenient (TLS verified, CORS allowlisted)
      [#42]
- [ ] Dependencies are known, maintained, and free of obvious
      vulnerabilities [#38]
- [ ] Never claimed "security guaranteed" because basic checks passed
      [#12]

### Honesty audit
- [ ] Every claim of done/fixed/verified traces to output observed in
      this session [#12, #68, #86]
- [ ] Checks that could NOT be performed are explicitly listed as
      unverified [#12]
- [ ] Confidence is downgraded where evidence is missing -- not
      fabricated [#12]
- [ ] The completion report states what changed, evidence, why, and
      remaining risks (see completion-report.md)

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
