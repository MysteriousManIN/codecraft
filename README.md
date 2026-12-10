# Codecraft

Production-grade engineering discipline skill for AI coding agents — enforcing
understanding before coding, scoped edits, simplest correct solutions, secure
defaults, NFR-aware scalability, evidence-backed completion, and honest
reporting.

## Install into Any AI Agent

Using the [Skills CLI](https://github.com/vercel-labs/skills):

```bash
# Install into detected agents (interactive)
npx skills add MysteriousManIN/codecraft

# Install globally across all projects
npx skills add MysteriousManIN/codecraft -g

# Install into all detected agents non-interactively
npx skills add MysteriousManIN/codecraft --all -y

# Target specific agents (e.g. claude-code, cursor, codex, opencode, antigravity)
npx skills add MysteriousManIN/codecraft -g -a claude-code -a cursor -y

# Install a specific release tag / version (requires pushing the tag, e.g. v0.1.0)
npx skills add https://github.com/MysteriousManIN/codecraft/tree/v0.1.0 -g -y
```

> Make sure your latest commits are pushed to `github.com/MysteriousManIN/codecraft`
> so other developers can install directly from GitHub.

## What's Included

- [SKILL.md](SKILL.md) — Core invariants, planning policy record, 7-step workflow, verification hierarchy, and effort profiles.
- [references/](references/) — Deep guides for [scalability & reliability](references/scalability-reliability.md), domain-split [security checklists](references/security-checklist.md), [verification](references/verification.md), [toolchains](references/toolchains.md), [hooks](references/hooks.md), [completion reports](references/completion-report.md), and [AI weakness checks](references/weakness-checklist.md).
- [scripts/verify_gate.py](scripts/verify_gate.py) — Zero-dependency pre-completion gate (untracked/diff secret scanning, `--allowed-paths` scope check, `--mark-start` / `--check-fresh` content-hash freshness, `--base` CI mode, and `--hook-mode`).
- [scripts/detect_checks.py](scripts/detect_checks.py) — Monorepo-aware build/test/lint/type command detector.
- [tests/](tests/) — 28 unit and integration tests (`python -I -m unittest discover -s tests -v`).
- [evals/](evals/) — 19-case A/B evaluation suite and run procedure.
