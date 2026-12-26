# Mechanical Hooks for Codecraft

> **Consent required:** Set up hooks only when the user explicitly asks. Show
> the exact change first. Never add or edit `.claude/settings.json` or
> `.git/hooks/` on your own. Explain how to remove the hook.

Markdown rules are soft guidance; hooks turn them into deterministic checks.
Use these snippets to wire `scripts/verify_gate.py` into your workflow.

> **Path note:** Replace `scripts/verify_gate.py` below with the actual path
> where `codecraft` is installed or vendored in your repo.

## Exit Codes

- `0`: clean (no blocking findings)
- `1`: blocking findings (or strict warnings with `--security-strict` / `--warn-strict`)
- `2`: gate could not run (not a git repo, `git` missing/timed out, invalid `--base`), or blocking finding in `--hook-mode`

## 1. Manual / Agent Pre-Completion Command

Run before writing the final completion report (strict blocking is the default;
pass `--report-only` to print findings without failing):

```bash
python scripts/verify_gate.py
```

- Blocks on secrets, sensitive files (`.env`, `*.pem`, `id_rsa`), and
  `--allowed-paths` scope violations.
- Add `--security-strict` to fail on security warnings (disabled TLS,
  unvalidated shell execution, raw JWTs, `innerHTML`, SQL interpolation, high-entropy strings),
  or `--warn-strict` to also fail on debug leftovers.

To use **content-hash stale-PASS detection**:

```bash
# 1. Run your test suite, and if it passes, record the content-hash snapshot:
pytest && python scripts/verify_gate.py --mark-verified

# 2. Before reporting done, verify no file content changed after the test run:
python scripts/verify_gate.py --check-fresh
```

## 2. GitHub Actions CI Gate (Agent-Agnostic)

On CI, the working tree is clean after checkout, so pass `--base` to diff
the PR against its target branch:

```yaml
name: Codecraft Gate
on: [pull_request]

jobs:
  verify-gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Run codecraft verification gate
        run: python scripts/verify_gate.py --base origin/${{ github.base_ref }} --security-strict
```

## 3. Claude Code `Stop` Hook Example

Add to `.claude/settings.json`. `--hook-mode` reads stdin JSON (`stop_hook_active`
guard prevents infinite loops), prints findings to `stderr`, and exits `2` on
blocks:

```json
{
  "hooks": {
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python scripts/verify_gate.py --hook-mode --check-fresh"
          }
        ]
      }
    ]
  }
}
```

## 4. Git `pre-commit` Hook Example

Add to `.git/hooks/pre-commit`:

```sh
#!/bin/sh
python scripts/verify_gate.py
```

## 5. Configuration, Ignores, Baseline & Scope Switches

- **`--mark-start` flow:** Run `python scripts/verify_gate.py --mark-start` at
  task/session start (e.g., `SessionStart` hook). Pre-existing dirty files
  unchanged since that snapshot are ignored by scope, secret, and freshness
  checks, while commits created, merged, or pulled after `--mark-start` are
  checked (and reported as out of scope if outside `--allowed-paths`). On a
  clean tree with no commits since the verify/start snapshot,
  `--hook-mode --check-fresh` passes automatically so read-only turns are never
  blocked.
- **`.codecraft-ignore`:** Repo-root file with one `fnmatch` glob per line
  (`#` comments and blank lines ignored), e.g. `tests/fixtures/**`.
- **Inline suppression:** Add `# codecraft:ignore` (or `// codecraft:ignore`)
  on a line to skip scanning that line.
- **Baseline (`.codecraft-baseline.json`):** Run
  `python scripts/verify_gate.py --write-baseline` after reviewing existing
  findings. The file stores `{"findings": [{"file", "label", "line_hash"}]}`
  and should be committed for code review.
- **Approval required for suppressions:** An agent may add or change a
  suppression (`.codecraft-ignore`, `# codecraft:ignore`) or baseline
  (`.codecraft-baseline.json` / `--write-baseline`) only after the user
  approves the exact finding and line.
- **`--allowed-paths`:** Space-separated `fnmatch` globs or exact file paths (e.g.
  `--allowed-paths "src/a.py" "tests/test_a.py"`). Exact string matches are
  checked before `fnmatch`. Note that in Python `fnmatch`, `*` crosses `/`,
  so `src/*` also matches `src/a/b.py`. Works in both local mode and `--base`
  (CI) mode. Without `--mark-start` or `--base`, local mode does not see
  committed changes.

## 6. Token Economy

- The `Stop` hook and `verify_gate.py` are unchanged; do **not** wrap
  `verify_gate.py` in `compact_run.py` (its findings must be read in full, or
  use `--format compact`).
- `compact_run.py` raw logs live outside the repo (`$CODECRAFT_HOME` or system
  temp dir), so the gate's untracked-file scan never sees them.
- Optionally add `python scripts/compress_memory.py CLAUDE.md --budget 9500`
  to pre-commit or CI as a size check.
