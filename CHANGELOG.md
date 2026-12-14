# Changelog

## 0.2.0 — 2026-12-14

- **Token Economy (`references/token-economy.md`, `SKILL.md`):**
  - Add native `terse: off / lite / full` (default `lite`) voice mode for chat narration, with strict exemptions (code, paths, errors, `VERDICT`, `Unverified`, security/destructive warnings, questions, and all repo-written text) and negation/number preservation.
  - Add baseline-before-refactor rule to workflow step 4 and stop-after-`VERDICT: PASS` rule to workflow step 7.
  - Add `<= 30`-line subagent report format (`path:line - fact`, no file dumps).
- **Command Output Compression (`scripts/compact_run.py`):**
  - Zero-dependency stdlib wrapper for noisy commands (`pytest`, `go test`, `cargo test`, `jest`/`vitest`, `tsc`/`eslint`/`ruff`/`mypy`/`flake8`/`pylint`, `git status`, `grep`/`rg`, and generic dedupe/cap).
  - Preserves exit codes (`127` not found, `124` timeout, `128+N` signal), saves full raw logs to private `0600` files in a `0700` directory outside the repo (`$CODECRAFT_HOME`), never prints more than raw (except `WARNING:` lines), flags `exit 0` with no passed-test count as `WARNING ... UNVERIFIED`, and tracks savings with `--gain`.
- **Memory & Report Tooling (`scripts/compress_memory.py`, `scripts/check_report.py`):**
  - Add deterministic, lossless trimmer for `CLAUDE.md`/`AGENTS.md`/`SKILL.md` with `--write` (`.bak` backup) and `--budget N` enforcement.
  - Add `scripts/check_report.py` to validate completion report headings, `VERDICT`, `Evidence` citations, and `Unverified` items.
- **Gate & Detector Enhancements:**
  - Add `--format {full,compact,json}` to `scripts/verify_gate.py` with identical exit codes across all formats.
  - Add `--wrap` to `scripts/detect_checks.py` for `build`/`test`/`lint`/`types` commands without shell operators.
- **Tests, References & Evals:**
  - Add `tests/test_compact_run.py`, `tests/test_check_report.py`, and `--wrap`/`--format` tests.
  - Update `references/completion-report.md`, `references/verification.md`, `references/weakness-checklist.md`, `references/hooks.md`, and `references/security/infra.md`.
  - Add eval Cases 20–30 to `evals/cases.md` and three-arm procedure to `evals/run_eval.md`.

## 0.1.0 — 2026-12-09

- **Breaking:** Strict blocking is now the default in `scripts/verify_gate.py` (`--strict` is a deprecated no-op; use `--report-only` to disable) with defined exit codes (`0` clean, `1` findings, `2` gate error / `--hook-mode` block).
- **Gate reliability & CI (`scripts/verify_gate.py`):**
  - Scan untracked files (`git ls-files -o --exclude-standard -z`) with 1 MB size cap, binary check, and 4,000-char minified-line guard.
  - Add `--base <ref>` (`<ref>...HEAD`) for CI PR gates and enforce `--allowed-paths` in both local and `--base` modes.
  - Add `--mark-start` to snapshot pre-existing dirty files and exclude them from scope, secret, and freshness checks.
  - Fix `--check-fresh` false-stale after commits (compare content hashes against disk instead of `HEAD`).
  - Use `git rev-parse --absolute-git-dir` for worktree-safe markers and exclude `.codecraft-verified.json`.
  - Neutralize git config (`diff.noprefix=false`, `diff.mnemonicPrefix=false`, `core.quotepath=false`) when parsing diff filenames.
  - Fail closed (exit `2`) outside a git repo unless `--report-only`.
  - Add `--hook-mode` for Claude Code `Stop` hooks (`stop_hook_active` guard, `stderr` output, exit `2`, and clean-tree `--check-fresh` skip).
  - Handle missing `git`, timeouts, corrupt marker JSON, and unborn `HEAD` cleanly.
  - Cache `_dirty_file_hashes` once per run, compute line hashes lazily, cap status output at 50 lines, and fix `removeprefix("./")`.
- **Detection quality (`scripts/verify_gate.py`):**
  - Add `# codecraft:ignore`, `.codecraft-ignore` support, `.codecraft-baseline.json`, and `--write-baseline`.
  - Expand secret patterns (Stripe, npm, PyPI, SendGrid, Twilio, GCP service account, `.env`/`id_rsa` blocking filenames, `.pem`/`.p12`/`.pfx`/`.key` warnings, high-entropy strings) plus `gitleaks` integration (`gitleaks git` / `gitleaks dir`) with non-blocking warnings on failure.
  - Add per-language debug/security rules (Go, Java, Rust, C#, JS/TS, Python), tightened SQL interpolation and `eval`/`exec` patterns, and path-aware `console.log` suppression.
- **Scalability, Toolchains & Security:**
  - Add `references/scalability-reliability.md`, `references/toolchains.md`, and `scripts/detect_checks.py` (monorepo walk to depth 3, `pnpm`/`yarn`/`npm` lockfile detection, `Makefile` & `.github/workflows/*.yml` parsing).
  - Split `references/security-checklist.md` into `references/security/{auth,api,data,payments,infra}.md` and include open redirect, clickjacking/request smuggling, KMS/key rotation, privilege escalation/separation of duties, race conditions, and tamper-evident audit logs.
  - Resolve contradictions in `SKILL.md` (NFRs vs. simplicity, Invariant 6 wording, enforcement map, read-only output format, trigger clarity).
  - Add monorepo/operational procedures to `references/verification.md`, switch docs to `references/hooks.md`, scale cases (13–19) to `evals/cases.md`, and `evals/run_eval.md`.

## 0.0.1 — 2026-12-05

- Initial release: 6 invariants, 7-step workflow, verification hierarchy, effort profiles, and evidence-based completion report format.
- `scripts/verify_gate.py`: content-hash stale-PASS detection, secret/debug/security pattern scanning, and blocking vs. warning severity tiers (`--strict`, `--security-strict`, `--warn-strict`).
- `tests/test_verify_gate.py`: 6 unit/integration tests covering secret detection, severity tiers, freshness (touch-proof, edit-catching), renames, and untracked files.
- 12-case A/B eval suite (`evals/cases.md`) with negative and outcome cases, plus recorded results (`evals/results.md`).
- References: weakness checklist, production security checklist, verification guide, completion report template, and mechanical hooks (CLI, CI, Claude Code, pre-commit).
