# Completion Report

Every non-trivial task ends with an evidence-based completion report. The
report exists to make unverifiable claims impossible to hide inside
prose.

## Template

```markdown
## What Changed
- <file>: <what changed and the behavior delta>
- <file>: <what changed and the behavior delta>

## Evidence
- Build: <command> -> <observed result>
- Tests: <command> -> <pass/fail counts, including the run after the last edit>
- Lint/type: <command> -> <observed result>
- VERDICT: PASS | FAIL -- <reason>

## Why
<rationale for the key decision, including simpler alternatives rejected
and any trade-offs made>

## Unverified
<checks that could not be performed and what remains uncertain>
- <none>  (only when truly nothing is unverified)
```

## The seven required elements

1. **What was implemented** -- files/components changed, behavior delta, and
   which entries were dependent changes the user approved.
2. **Why this implementation was selected** -- including simpler
   alternatives that were rejected and why.
3. **Important technical decisions and trade-offs.**
4. **Build and compilation results** -- actual command and actual output.
5. **Tests and their actual results** -- pass counts covering each affected
   area/dependent, run *after* the last relevant edit.
6. **Remaining limitations or risks.**
7. **Checks that could not be performed** -- stated explicitly, never
   omitted (including declined items, unanalysed areas, and untested workflows).

## Honesty rules

- Never claim a build, compilation, test, or deployment succeeded unless
  it was actually executed and the result was observed.
- Never describe code as tested, verified, or production-ready when it
  has not been validated in this session.
- If verification could not be performed, explain why and identify what
  remains unverified -- this belongs in the report, not in a footnote of
  your head.
- Downgrade confidence when evidence is missing. Do not fabricate
  certainty.
- "Tests passed" without the command, the counts, and the timing (before
  or after the last edit) is not evidence.
- **Impact closure:**
  - `What Changed`: note which entries were dependent changes the user approved.
  - `Evidence`: show the checks covering each affected area.
  - `Unverified`: list declined items, unanalysed areas, and untested workflows, each as a full sentence with a reason.
  - `VERDICT: PASS` is not allowed while an approved `must change` item is missing or its check failed.

## Anti-patterns

| Anti-pattern | Instead |
|---|---|
| "All tests pass" (no command, no counts) | `pytest tests/ -> 47 passed, 0 failed, run after final edit` |
| "Should work now" | State what was executed and what was observed |
| Claiming completion while checks were skipped | List skipped checks under **Unverified** |
| Pasting output from before the last edit | Re-run after the last edit; freshness required |
| Hiding a failed check behind a passing one | `VERDICT: FAIL -- <reason>` with the failing output |
| Reviewing your own diff as the only check | Self-review is supplementary; cite executable evidence |
| "Tests pass" taken from compacted output with a WARNING or no count | Open the raw log; report UNVERIFIED if still unclear |

## Scope of the report

- **Non-trivial tasks** (multi-file, behavior change, bug fix, refactor):
  full template.
- **Trivial tasks** (one-line, one-file): use all four headings (`What Changed`,
  `Evidence`, `Why`, `Unverified`) so `scripts/check_report.py` passes, with
  `## Why` as one line and `## Unverified` as `- none` when true.
- **Read-only work** (research, review, plan, explanation): use a short
  summary with no `What Changed` or `Evidence` sections; state clearly that no
  files were changed.
- **Non-interactive Impact Report block** (approval needed): `## Impact Report`,
  an explicit `"No files were changed."` statement, and
  `VERDICT: FAIL -- <reason>`, with no completion-report headings.

## Terse report

Same four headings and required content; only prose shrinks. Validate structure
with `python scripts/check_report.py <file>`:

```markdown
## What Changed
- pricing.py: fix discount rounding (half-up). Rename calc -> calculate_total.

## Evidence
- Tests: `compact_run -- pytest -q` -> 47 passed, exit=0, 14:02 (after last edit).
- Lint: `compact_run -- ruff check .` -> exit=0, no diagnostics.
- VERDICT: PASS

## Why
Root cause: rounding in apply_discount, not callers. Rejected: round() at call sites (symptom fix).

## Unverified
- The integration suite was not run: it needs database credentials that are not available here.
```

Rules: keep all four headings; `Evidence` keeps command, count, exit code, and
timing; every `Unverified` item is a full sentence with a reason; `VERDICT`
exact.
