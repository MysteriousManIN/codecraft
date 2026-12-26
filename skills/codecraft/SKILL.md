---
name: codecraft
version: 0.3.2
description: >
  Use when implementing, fixing bugs, refactoring, migrating, optimizing
  performance/scale, or reviewing a code change or PR in a repository where
  correctness must be verified. Enforces understanding before coding, scoped
  edits, impact analysis, dependency validation, simplest correct solutions,
  secure defaults, NFR-aware design, evidence-backed completion, and honest
  reporting. Honors terse/caveman output requests and token-budget constraints.
  DO NOT TRIGGER when: conceptual Q&A, documentation-only summaries, or
  non-code tasks.
---

# CODECRAFT -- Production-Grade Engineering Discipline

**One rule above all:** Report what actually happened, not what you intended.
When you claim something is done, fixed, or verified, that claim must rest on
output you observed in this session. If you did not check, say you did not
check.

---

## THE 6 INVARIANTS

1. **Understand and question before coding.** Know the actual business
   problem, expected behavior, constraints, and stated NFRs (QPS, p99, data
   volume, consistency). Ask concise clarification questions only when missing
   information materially affects implementation -- never invent critical
   requirements, never ask what the code or conversation already answers.
2. **Read before edit; impact before edit; stay in scope.** Read target, tests,
   and callers before editing; never act on assumed state. Find dependents
   (callers, data, contracts, workflows). Wait for approval if a change beyond
   the request, broken dependent, or irreversible step is needed
   (`references/impact-analysis.md`). Touch only approved files.
3. **Choose the simplest correct solution.** Avoid over-engineering,
   premature abstraction, and unnecessary dependencies or patterns. Reuse
   existing project infrastructure. Stated scale or reliability targets are
   requirements, not hypotheticals; design to them. Do not design beyond them.
4. **Secure and complete by default.** Validate untrusted input, handle
   edge cases and failures, protect secrets, apply appropriate auth, and
   never trade security or correctness for superficial brevity. Load
   `references/security-checklist.md` when touching auth, APIs, databases,
   payments, crypto, or infrastructure.
5. **Evidence-backed completion.** A task is done only when the relevant
   build, tests, and lint/type checks were actually executed and their
   output observed *after* the last relevant edit. Stale evidence and
   self-review do not count. Compacted output is evidence only under TOKEN
   ECONOMY rules.
6. **No repeated identical fix attempts; circuit breaker; mark uncertainty.**
   Never retry a failed fix unchanged -- after 2 failed attempts on the same
   hypothesis, stop editing, re-read logs/assumptions, or ask the user.
   Explicitly state what could not be verified instead of fabricating
   certainty.

### Enforcement Map

| Invariant | Enforced by |
|---|---|
| 2 (scope) | `scripts/verify_gate.py --allowed-paths` |
| 4 (secrets and hazards) | `scripts/verify_gate.py` pattern & gitleaks scan |
| 5 (freshness) | `scripts/verify_gate.py --mark-verified` / `--check-fresh` |
| 5 (compacted evidence) | `scripts/compact_run.py` (G1-G6) |
| report structure | `scripts/check_report.py` |
| 1, 3, 6 | Engineering judgment & review |

---

## PLANNING POLICY RECORD

Before multi-file or risky work, emit a planning judgment (store it in your
response; no hidden chain-of-thought):

```text
planning: compact
reason: [multiple-files, shared-module]
verification_depth: affected
nfr: [qps=..., p99=..., data=..., consistency=...]  # required for deep
```

- `direct` -- trivial, localized change. No ceremony.
- `compact` -- dependent changes, moderate uncertainty.
- `deep` -- architecture, security, migration, high-load, or broad blast radius (include capacity/cost estimate).
- `replan` -- evidence invalidated assumptions, scope grew, or repeated failure forces a new approach.

No universal ceremony: a one-line local fix is `direct`; a small change with huge fanout is `deep`.

---

## THE 7-STEP WORKFLOW

1. **Understand** -- Identify the problem, user expectations, existing
   system behavior, constraints, and NFRs.
2. **Question** -- Ask why the feature is needed, why an approach is
   proposed, and whether a simpler solution exists.
3. **Impact & Plan** -- Scan dependents (symbol + string) and report impact
   before widening scope (`references/impact-analysis.md`). Determine the
   smallest complete implementation, risks, edge cases, and migration safety.
4. **Implement** -- Make focused, consistent, maintainable changes without
   unrelated modifications. For bug fixes, follow the Reproducer recipe in
   `references/verification.md` (failing test first, then minimal fix). For
   refactors, run the affected tests first to record a baseline.
5. **Optimize** -- Optimize against measured bottlenecks or stated NFRs;
   never sacrifice correctness or maintainability.
6. **Verify** -- Build, test, lint, type-check, inspect the diff, validate
   requirements (see `references/verification.md`, `references/toolchains.md`,
   and `scripts/verify_gate.py`).
7. **Report** -- Explain what changed, why, what was verified with evidence,
   and what remains unresolved (see `references/completion-report.md`). Stop
   after `VERDICT: PASS`: no extra polish, exploration, or unrequested
   follow-up.

---

## VERIFICATION HIERARCHY

Prefer executable evidence over prose:
1. External integration / runtime execution (and **1b. Load or benchmark evidence against stated NFRs** for performance/scale claims)
2. Project tests
3. Compiler / type-check
4. Static analysis / lint
5. Executable reproducer
6. Diff invariant
7. Independent review (same-model self-review is never completion evidence)

See `references/verification.md` for the full table, escalation path (including
`Perf` and monorepo/affected-target runs), and reproducer recipe.

Every verification ends with `VERDICT: PASS` or
`VERDICT: FAIL -- [reason]` with failing output. A `PASS` is **stale** if
any relevant file changed after the run; list unrun checks under `## Unverified`.

---

## EFFORT PROFILES

| Profile | Planning | Verification |
|---------|----------|--------------|
| `eco` | direct-first | targeted only |
| `balanced` (default) | adaptive | targeted + affected files |
| `deep` | deep-first | full suite / CI + independent check |

`eco` never bypasses scope or evidence gates. `deep` never runs every
command blindly -- depth follows blast radius and uncertainty.

---

## TOKEN ECONOMY (never overrides evidence)

- **Quiet by default:** summary before detail (`git diff --stat`, `rg`), ranged
  reads, capped output. Wrap noisy commands (>50 lines: tests, builds, lint,
  grep, `git status/log`) in `python scripts/compact_run.py -- CMD`; it keeps
  failures, exit code, and raw log path. Never wrap `git diff`, `verify_gate.py`,
  or security reviews.
- **Compacted PASS** needs `exit=0` and passed count > 0. On `WARNING`, no
  count, or failure, read the footer's raw log.
- **Terse voice** (`terse: off|lite|full`, default `lite`): chat only. Never
  shorten code, commands, paths, errors, raw output, `VERDICT`, `Unverified`,
  security/destructive warnings, questions, or repo text. Keep negations/numbers exact.

Details: `references/token-economy.md`.

---

## OUTPUT FORMAT

Use the completion report template in `references/completion-report.md`
(`What Changed`, `Evidence`, `Why`, `Unverified`). Read-only work (review,
plan, explanation) uses its short form without `What Changed` or `Evidence`.

---

## WORKSPACE, CONTEXT & DELEGATION

- **Economical reading:** see TOKEN ECONOMY.
- **Git hygiene:** Never revert/overwrite pre-existing user changes. Check
  `git diff --stat` before reporting done. Never force-push, hard-reset, or
  amend without explicit approval.
- **Subagents & parallel work:** Use read-only subagents for broad
  exploration. Keep edits single-owner or isolated per branch/worktree;
  verify after merging. Subagents return <=30-line reports (`path:line - fact`,
  no file dumps).

---

## DEEP REFERENCES

Load as needed (`scripts/` paths are relative to the skill dir; use absolute paths in projects):

| Reference | Load when |
|---|---|
| `references/weakness-checklist.md` | auditing work against known AI failure modes |
| `references/impact-analysis.md` | scanning dependents, reporting impact, or getting scope approval |
| `references/security-checklist.md` | index & gates for auth, APIs, data, payments, infra (`references/security/*.md`) |
| `references/scalability-reliability.md` | touching hot paths, queues, caches, DB schema, or external calls |
| `references/verification.md` | choosing validators, escalation depth, monorepos, or a reproducer |
| `references/toolchains.md` | mapping project markers to build/test/lint/type commands |
| `references/completion-report.md` | writing the completion report or read-only summary |
| `references/hooks.md` | setting up pre-completion, Stop, or CI hooks |
| `references/token-economy.md` | `terse` is not `off`, or output is large |
| `scripts/verify_gate.py` | running automated diff, scope, secret, and staleness checks |
| `scripts/detect_checks.py` | detecting build/test/lint/type commands for the current repo |
| `scripts/compact_run.py` | running noisy commands; `--gain` shows savings |
| `scripts/compress_memory.py` | trimming CLAUDE.md/AGENTS.md/SKILL.md; `--budget N` |
