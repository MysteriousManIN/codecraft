# Changelog

## 0.0.1 — 2026-12-05

- Initial release: 6 invariants, 7-step workflow, verification hierarchy, effort profiles, and evidence-based completion report format.
- `scripts/verify_gate.py`: content-hash stale-PASS detection, secret/debug/security pattern scanning, and blocking vs. warning severity tiers (`--strict`, `--security-strict`, `--warn-strict`).
- `tests/test_verify_gate.py`: 6 unit/integration tests covering secret detection, severity tiers, freshness (touch-proof, edit-catching), renames, and untracked files.
- 12-case A/B eval suite (`evals/cases.md`) with negative and outcome cases, plus recorded results (`evals/results.md`).
- References: weakness checklist, production security checklist, verification guide, completion report template, and mechanical hooks (CLI, CI, Claude Code, pre-commit).
