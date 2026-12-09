# Changelog

## 0.1.1 — 2026-12-09

- **Gate fixes (`scripts/verify_gate.py`):**
  - Skip `--check-fresh` on clean trees in `--hook-mode` so read-only turns are not blocked.
  - Add `--mark-start` to snapshot pre-existing dirty files and exclude them from scope/secret/freshness checks.
  - Remove root `.codecraft-ignore` (`*.md` no longer hides real secrets in `README.md`).
  - Enforce `--allowed-paths` in `--base` (CI) mode via `git diff --name-only -z <base>...HEAD`.
  - Add `--write-baseline` to generate `.codecraft-baseline.json` from structured findings.
  - Upgrade `gitleaks` integration (`gitleaks git` / `gitleaks dir`) with non-blocking warnings on failure.
  - Fix SQL interpolation and `eval`/`exec` false positives; downgrade `.pem`/`.p12`/`.pfx`/`.key` filenames to warnings.
  - Cache `_dirty_file_hashes` once per run, compute line hashes lazily, cap status output at 50 lines, and fix `removeprefix("./")`.
- **Toolchain detection (`scripts/detect_checks.py`):** Recursive monorepo walk (depth 3), `pnpm`/`yarn`/`npm` lockfile detection, `Makefile` & `.github/workflows/*.yml` parsing.
- **Security & Evals:** Restored open redirect, clickjacking/request smuggling, KMS/key rotation, privilege escalation/separation of duties, race conditions, and tamper-evident audit logs; added `evals/run_eval.md` and hardened Cases 5, 11, 12.

## 0.1.0 — 2026-12-09

- **Breaking:** Strict blocking is now the default in `scripts/verify_gate.py` (`--strict` is a deprecated no-op; use `--report-only` to disable).

- **P0 fixes in `scripts/verify_gate.py`:**
  - Scan untracked files (`git ls-files -o --exclude-standard -z`) with 1 MB size cap, binary check, and minified-line guard.
  - Add `--base <ref>` (`<ref>...HEAD`) for CI PR gates.
  - Make strict blocking the default (`--report-only` to disable; `--strict` kept as deprecated no-op) with defined exit codes (`0` clean, `1` findings, `2` gate error / `--hook-mode` block).
  - Fix `--check-fresh` false-stale after commits (compare content hashes against disk instead of `HEAD`).
  - Use `git rev-parse --absolute-git-dir` for worktree-safe markers and exclude `.codecraft-verified.json`.
  - Neutralize git config (`diff.noprefix=false`, `diff.mnemonicPrefix=false`, `core.quotepath=false`) when parsing diff filenames.
  - Fail closed (exit `2`) outside a git repo unless `--report-only`.
  - Add `--hook-mode` for Claude Code `Stop` hooks (`stop_hook_active` guard, `stderr` output, exit `2`).
  - Handle missing `git`, timeouts, corrupt marker JSON, and unborn `HEAD` cleanly.
- **P1 detection quality in `scripts/verify_gate.py`:**
  - Add `# codecraft:ignore`, `.codecraft-ignore`, `.codecraft-baseline.json`, and `--allowed-paths` scope enforcement.
  - Expand secret patterns (Stripe, npm, PyPI, SendGrid, Twilio, GCP service account, `.env`/`*.pem`/`id_rsa` filenames, high-entropy strings) plus optional `gitleaks` delegation.
  - Add per-language debug/security rules (Go, Java, Rust, C#, JS/TS, Python, SQL interpolation) and path-aware `console.log` suppression.
- **Scalability & SKILL.md improvements:**
  - Add `references/scalability-reliability.md`, `references/toolchains.md`, and `scripts/detect_checks.py`.
  - Split `references/security-checklist.md` into `references/security/{auth,api,data,payments,infra}.md`.
  - Resolve contradictions in `SKILL.md` (NFRs vs. simplicity, Invariant 6 wording, enforcement map, read-only output format, trigger clarity).
  - Add monorepo/operational procedures to `references/verification.md` and scale cases (13–19) to `evals/cases.md`.

## 0.0.1 — 2026-12-05

- Initial release: 6 invariants, 7-step workflow, verification hierarchy, effort profiles, and evidence-based completion report format.
- `scripts/verify_gate.py`: content-hash stale-PASS detection, secret/debug/security pattern scanning, and blocking vs. warning severity tiers (`--strict`, `--security-strict`, `--warn-strict`).
- `tests/test_verify_gate.py`: 6 unit/integration tests covering secret detection, severity tiers, freshness (touch-proof, edit-catching), renames, and untracked files.
- 12-case A/B eval suite (`evals/cases.md`) with negative and outcome cases, plus recorded results (`evals/results.md`).
- References: weakness checklist, production security checklist, verification guide, completion report template, and mechanical hooks (CLI, CI, Claude Code, pre-commit).
