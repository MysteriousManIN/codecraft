# Token Economy

Native terse output and command-output compression without relaxing evidence,
security, or scope rules.

## 1. Axes and Defaults

Three independent axes. Effort profile (`eco` / `balanced` / `deep`) is unchanged.

| Axis | Values | Default |
|---|---|---|
| `terse` | `off` / `lite` / `full` | `lite` |
| output compaction | use `compact_run.py` for noisy commands | on for commands expected to print > 50 lines |
| memory budget | `compress_memory.py --budget` | check when instruction files grow |

## 2. Terse Voice Levels

- **`off`**: normal prose.
  - *Example:* "I checked `auth/session.py` and noticed that the token expiry check was using `<` instead of `<=`, which caused expired tokens to be accepted on the boundary second. I updated line 42 and re-ran the auth tests."
- **`lite` (default)**: drop pleasantries, filler, hedging, and restating the question. Full sentences. Answer first, reason second, next step last.
  - *Example:* "Updated `auth/session.py:42` to reject boundary-expired tokens (`<=` instead of `<`). Re-ran auth tests: 14 passed, exit=0."
- **`full` (caveman style)**: fragments, no articles or connective filler, arrows and short labels allowed. Every line still unambiguous.
  - *Example:* "`auth/session.py:42`: `<` -> `<=` (reject boundary-expired token). Auth tests: 14 passed, exit=0."

**Activation & deactivation:**
- Activate: "caveman mode", `/caveman`, "terse" -> `full`.
- Deactivate: "normal mode", "stop caveman" -> `off`.
- Persists until changed. A terse request on a pure Q&A prompt still gets a terse answer only: no planning record, no completion report (`DO NOT TRIGGER` still holds).

## 3. Exempt List and Auto-Suspend

### Always exact (normal prose or verbatim; never shortened)
- Code, commands, paths, error messages, raw command output (exception: **never print secret values; redact them, even in "exact" or "verbatim" output**)
- `VERDICT` lines
- Every `Unverified` item (a full sentence with the reason)
- Security, data-loss, or irreversible-action warnings
- Confirmations for destructive operations
- Clarification questions (one sentence for the gap, 2-3 options)
- Impact Reports and approval questions
- Planning policy record fields

### Auto-suspend, then resume
Temporarily switch to normal prose for:
- Security warnings
- Destructive-action confirmations
- Clarification questions
- When the user seems confused or asks to repeat
- Any `Unverified` item

## 4. Precision Rules & Repo Hygiene

- Numbers, units, versions, and counts are exact.
- Negations and qualifiers are never dropped. Bad: "not run" -> "run"; "only on Linux" -> "on Linux"; "fails sometimes" -> "fails".
- "Not verified" is never shortened into anything that reads as verified.
- **Never leaks into the repo:** Commit messages, PR text, code comments, docstrings, README/docs, issue text, error messages, and log messages follow the project's own style, never terse voice.

## 5. `compact_run.py` Usage, Guarantees, Filters & Evidence

### Usage
```bash
python scripts/compact_run.py -- pytest -q            # filtered, exit code preserved
python scripts/compact_run.py --raw -- pytest -v      # full output (still logged)
python scripts/compact_run.py --timeout 300 --cwd services/api -- go test ./...
python scripts/compact_run.py --gain                  # recorded savings
```

Every run ends with a footer, which is what `Evidence` cites:
```text
[compact exit=1 filter=pytest bytes 24358->27 at 14:02:11 raw_log=/tmp/codecraft/raw/20261214-140211-ab12cd.log]
```

### Guarantees
- **G1**: Child exit code is returned unchanged and printed in the footer (`127` command not found, `124` timeout, `128+N` killed by signal N).
- **G2**: Full raw output is saved to a private log first; its path is in the footer.
- **G3**: Any filter exception falls back to raw output.
- **G4**: If the compact form is not smaller (including the footer), raw output is printed. Never more than raw.
- **G5**: A `WARNING:` line is never dropped, even when raw output is shorter.
- **G6**: Test runners with `exit 0` and **no passed-test count** produce `WARNING: ... Treat as UNVERIFIED`, never a PASS.
- **G7**: No shell is used; stdin is closed (`DEVNULL`) so commands cannot hang waiting for input.
- **G8**: Stats store only the first two words of the command plus byte counts.

### Filters

| Command | On success | On failure |
|---|---|---|
| `pytest`, `python -m pytest` | one summary line (`40 passed in 0.03s`) | failure blocks (max 25 lines each), `short test summary info`, summary |
| `go test` | `N packages ok, M without test files` | `--- FAIL`, `FAIL`, `panic:`, `*_test.go:line` lines |
| `cargo test` | summed pass/fail/ignored counts | `FAILED`, `panicked`, failure names |
| `jest`, `vitest`, `npm/pnpm/yarn test` | `Test Suites`/`Tests`/`Test Files` lines | failing blocks (max 25 lines each) plus summary |
| `tsc`, `eslint`, `ruff`, `mypy`, `flake8`, `pylint` | grouped by file, 3 per file, 15 files max | same |
| `git status` | runs `git status -sb`, branch, counts per status code, first 30 paths | n/a |
| `grep`, `rg`, `ag` | `N matches in M files`, 2 per file, 25 files max (when >= 70% parseable) | n/a |
| anything else | dedupe repeated lines (`(xN)`), collapse blank runs, head 20 + tail 30 if > 60 lines | lines matching error/fail/traceback/panic with context, plus tail |

### When to use it, and when not
- **Use** for tests, builds, linters, type checkers, `grep`/`rg` over many files, `git status`, `git log`, `find`, any command likely to print > 50 lines.
- **Do not use** for: `git diff` (review needs every line), `verify_gate.py` (already compact, and findings must be read in full), secret or security review, commands whose output you must quote verbatim, or interactive commands.
- **Quiet-by-default rules for everything else** (built-in Read/Grep, small commands): summary before detail (`git diff --stat` then one file), `rg` first, ranged reads, cap output, say when output was truncated, never use flags that hide failures (e.g. do not use stop-on-first-failure when you need the full failure list).

### Evidence rules
1. Cite the command, the footer's `exit=`, the count, and the time relative to the last edit:
   ``Tests: `compact_run -- pytest -q` -> 47 passed, exit=0, 14:02 (after last edit).``
2. PASS needs `exit=0` and a passed count > 0. `WARNING`, no count, a `raw(...)` fallback with an unclear result, or any failure: open the `raw_log` path from the footer (a ranged read, not a re-run) and quote the real failing lines.
3. The raw log is output of that run, so freshness rules are unchanged: any edit after the footer time makes it stale.
4. Do not paste whole raw logs into replies. Quote the failing lines only.
5. `compact_run.py` redacts common secret patterns before printing or writing raw logs, but pattern redaction is **best effort** — logs must still be treated as sensitive. They are `0600` in a `0700` directory outside the repo (`$CODECRAFT_HOME`, default system temp dir), pruned to the newest 30 and 24 hours (note: POSIX `0600`/`0700` mode bits do not apply on Windows). Never commit them, never paste them.

## 6. Terse Formats

### Commit message
Follow the repo's convention (use Conventional Commits only if the repo does). Subject <= 72 chars, imperative, no trailing period; add a body only for the non-obvious *why*. Append any required attribution lines.

### Review finding (one per line)
`path:line SEVERITY problem. fix.` with `SEVERITY` one of `BLOCKER`, `MAJOR`, `MINOR`, `NIT`.
Example: `api/orders.py:42 BLOCKER missing tenant check on get_order. Add tenant_id filter + negative test.`
Security findings keep full sentences.

### Subagent report
At most 30 lines. Findings as `path:line - fact`. Then `Unverified:` (full sentences), then `Next:`. No file dumps, no copied code beyond 5 lines. The parent agent verifies anything it will rely on.

### Terse completion report
Same four headings, same required content; only prose shrinks. See `references/completion-report.md` and validate structure with `python scripts/check_report.py <file>`.

## 7. Measuring Savings

- Run `python scripts/compact_run.py --gain` for recorded byte savings and a `bytes/4` token estimate.
- For rigorous evaluation, use the three-arm A/B method (`neither`, `terse only`, `terse + compact_run`) in `evals/run_eval.md` (located in the source repository, not in the installed skill) and compare tokens in/out, pass rates, and false-claim rates across models.

## 8. Memory Trimming (`compress_memory.py`)

Deterministic, lossless size trimmer for `CLAUDE.md`, `AGENTS.md`, `SKILL.md`:

```bash
python scripts/compress_memory.py SKILL.md --budget 9500   # dry run + byte budget check
python scripts/compress_memory.py CLAUDE.md --write        # writes trimmed file; keeps .bak
```

What it removes: trailing whitespace, runs of blank lines, exact consecutive duplicate prose lines.
What it **never** touches: fenced code blocks (` ``` ` / `~~~`), table/list/heading lines (`|`, `-`, `*`, `#`), or prose meaning.
