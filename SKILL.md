---
name: codecraft
description: >
  Use for software implementation, debugging, refactoring, review, migration,
  and other repository-changing engineering work where correctness must be
  verified. Enforces understanding before coding, scoped edits, simplest
  correct solutions, secure defaults, evidence-backed completion, and honest
  reporting -- a production-grade engineering discipline for AI-assisted
  coding. Covers 97 known AI coding weaknesses.
  DO NOT TRIGGER when: pure Q&A, general explanations, documentation-only
  summaries, or non-coding requests.
license: MIT
---

# CODECRAFT -- Production-Grade Engineering Discipline

**One rule above all:** Report what actually happened, not what you intended.
When you claim something is done, fixed, or verified, that claim must rest on
output you observed in this session. If you did not check, say you did not
check.

---

## THE 6 INVARIANTS

These hold across models and hosts. Machine-checkable rules aside, they are
on you.

1. **Understand and question before coding.** Know the actual business
   problem, expected behavior, and constraints. Ask why a feature is needed.
   Ask concise clarification questions only when missing information
   materially affects implementation -- never invent critical requirements,
   never ask what the code or conversation already answers.
2. **Read before edit; stay in scope.** Read the target file, its tests, and
   its callers before changing them. Never act on assumed file state. Touch
   only what the task requires; no unrelated changes, no scope creep.
3. **Choose the simplest correct solution.** Avoid over-engineering,
   premature abstraction, and unnecessary dependencies or patterns. Reuse
   existing project infrastructure. Optimize for actual requirements, not
   hypothetical futures.
4. **Secure and complete by default.** Validate untrusted input, handle
   edge cases and failures, protect secrets, apply appropriate auth, and
   never trade security or correctness for superficial brevity. Load
   `references/security-checklist.md` when touching auth, APIs, databases,
   payments, crypto, or infrastructure.
5. **Evidence-backed completion.** A task is done only when the relevant
   build, tests, and lint/type checks were actually executed and their
   output observed *after* the last relevant edit. Stale evidence and
   self-review do not count.
6. **No exact retries; circuit breaker; mark uncertainty.** Never retry a
   failed approach unchanged -- after 2 failed attempts on the same
   hypothesis, stop editing, re-read logs/assumptions, or ask the user.
   Explicitly state what could not be verified instead of fabricating
   certainty.

---

## PLANNING POLICY RECORD

Before multi-file or risky work, emit a planning judgment (store it in your
response; no hidden chain-of-thought):

```text
planning: compact
reason: [multiple-files, shared-module]
verification_depth: affected
```

- `direct` -- trivial, localized change. No ceremony needed.
- `compact` -- dependent changes, moderate uncertainty.
- `deep` -- architecture, security, migration, or broad blast radius.
- `replan` -- evidence invalidated assumptions, scope grew, or repeated
  failure forces a new approach.

No universal ceremony: a one-line fix in one file is `direct`. A
trivial-looking change with huge fanout is `deep`.

---

## THE 7-STEP WORKFLOW

1. **Understand** -- Identify the problem, user expectations, existing
   system behavior, and constraints.
2. **Question** -- Ask why the feature is needed, why an approach is
   proposed, and whether a simpler solution exists.
3. **Plan** -- Determine the smallest complete implementation; identify
   risks and edge cases.
4. **Implement** -- Make focused, consistent, maintainable changes without
   unrelated modifications. For bug fixes, follow the Reproducer recipe in
   `references/verification.md` (failing test first, then minimal fix).
5. **Optimize** -- Address measurable bottlenecks only; never sacrifice
   correctness or maintainability for speed.
6. **Verify** -- Build, test, lint, type-check, inspect the diff, validate
   requirements (see `references/verification.md`, or run `scripts/verify_gate.py`).
7. **Report** -- Explain what changed, why, what was verified with evidence,
   and what remains unresolved (see references/completion-report.md).

---

## VERIFICATION HIERARCHY

Prefer executable evidence over prose, in this order:

1. External integration / runtime execution
2. Project tests (targeted first, then broader)
3. Compiler / type checker
4. Deterministic static analysis (lint)
5. Executable reproducer (failing test first, then fix)
6. Structural / diff invariant
7. Independent model review
8. Same-model self-review (supplementary only -- never completion evidence)

Every verification ends with exactly:

```text
VERDICT: PASS
```

or

```text
VERDICT: FAIL -- [reason] with failing output
```

Rules:
- A PASS is **stale** if any relevant file changed after the run.
- Never claim a build, test, or deployment succeeded unless it was actually
  executed and the result was observed.
- If verification cannot be performed, say so explicitly and identify what
  remains unverified.

Load `references/verification.md` for the escalation path and reproducer
recipe.

---

## EFFORT PROFILES

| Profile | Planning | Verification |
|---------|----------|--------------|
| `eco` | direct-first | targeted only |
| `balanced` (default) | adaptive | targeted + affected files |
| `deep` | deep-first | full suite + independent check |

`eco` never bypasses scope or evidence gates. `deep` never runs every
command blindly -- depth follows blast radius and uncertainty.

---

## OUTPUT FORMAT

Every non-trivial response ends with:

```markdown
## What Changed
[files modified, lines changed, behavior delta]

## Evidence
[actual command output -- pass counts, lint results, build output]

## Why
[rationale for the key decision, including simpler alternatives rejected]

## Unverified
[checks that could not be performed, or "- none"]
```

---

## WORKSPACE, CONTEXT & DELEGATION

- **Economical reading:** Search with `rg`/grep first; read targeted line
  ranges instead of dumping whole large files; never re-read unchanged files.
- **Git hygiene:** Never revert or overwrite pre-existing uncommitted user
  changes. Inspect `git diff --stat` before reporting done. Never
  force-push, hard-reset, or amend without explicit user approval.
- **Subagents & parallel work:** Use read-only subagents for broad
  codebase exploration. Keep edits single-owner or isolated per branch/worktree,
  and run final verification after merging.

---

## DEEP REFERENCES

Load when the task requires it:

| Reference | Load when |
|-----------|-----------|
| references/weakness-checklist.md | auditing work against known AI failure modes |
| references/security-checklist.md | writing or reviewing auth, APIs, DBs, payments, crypto, or infra |
| references/verification.md | choosing validators, escalation depth, or a reproducer |
| references/completion-report.md | writing the final completion report |
| references/hooks.md | setting up mechanical pre-completion or post-edit hooks |
| scripts/verify_gate.py | running automated diff, secret, and staleness checks |

---

Understand properly. Question intelligently. Plan efficiently. Execute
precisely. Verify thoroughly. Deliver reliably. No unnecessary work, no
careless assumptions, no false completion claims, no over-engineering.
