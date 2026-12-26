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

- [SKILL.md](skills/codecraft/SKILL.md) — Core invariants, planning policy record, 7-step workflow, verification hierarchy, effort profiles, and token economy rules.
- [references/](skills/codecraft/references/) — Deep guides for [change impact analysis](skills/codecraft/references/impact-analysis.md), [token economy](skills/codecraft/references/token-economy.md), [scalability & reliability](skills/codecraft/references/scalability-reliability.md), domain-split [security checklists](skills/codecraft/references/security-checklist.md), [verification](skills/codecraft/references/verification.md), [toolchains](skills/codecraft/references/toolchains.md), [hooks](skills/codecraft/references/hooks.md), [completion reports](skills/codecraft/references/completion-report.md), and [AI weakness checks](skills/codecraft/references/weakness-checklist.md).
- [scripts/verify_gate.py](skills/codecraft/scripts/verify_gate.py) — Zero-dependency pre-completion gate (untracked/diff secret scanning, `--allowed-paths` scope check, `--mark-start` / `--check-fresh` content-hash freshness, `--base` CI mode, `--hook-mode`, and `--format {full,compact,json}`).
- [scripts/detect_checks.py](skills/codecraft/scripts/detect_checks.py) — Monorepo-aware build/test/lint/type command detector (with `--wrap` for `compact_run.py`).
- [scripts/compact_run.py](skills/codecraft/scripts/compact_run.py) — Zero-dependency command-output compressor with private raw log preservation, zero-test `WARNING` detection, and `--gain` stats.
- [scripts/compress_memory.py](skills/codecraft/scripts/compress_memory.py) — Deterministic, lossless trimmer and `--budget` checker for `SKILL.md` / `CLAUDE.md` / `AGENTS.md`.
- [scripts/check_report.py](skills/codecraft/scripts/check_report.py) — Completion report structure validator.
- [tests/](tests/) — 77 unit and integration tests (`python -B -I -m unittest discover -s tests -v`).
- [evals/](evals/) — 40-case A/B evaluation suite and run procedure.

## Token Economy (Zero External Dependencies)

Codecraft v0.2.0 includes native terse output (`terse: off|lite|full`, default `lite`) and command-output compression (`skills/codecraft/scripts/compact_run.py`) using only the Python standard library — no external binaries, hooks, network calls, or telemetry. Inspired by the feature concepts of [caveman](https://github.com/JuliusBrussee/caveman) and [RTK](https://github.com/rtk-ai/rtk), reimplemented natively with Codecraft's evidence and security invariants intact.

## What This Skill Runs and Reads

- **Network behaviour:** None of the scripts in `skills/codecraft/scripts/` make network calls or send telemetry (Python standard library only).
- **`skills/codecraft/scripts/verify_gate.py`**
  - *Commands executed:* `git` (`rev-parse`, `status`, `diff`, `ls-files`) and optionally `gitleaks` (`gitleaks dir .` or `gitleaks git`) if installed on `PATH`.
  - *Files read/written:* Reads tracked/untracked repo files, `.codecraft-ignore`, `.codecraft-baseline.json`, and git-dir markers (`.codecraft-verified.json`, `.codecraft-start.json`); writes markers only with `--mark-start`/`--mark-verified` and `.codecraft-baseline.json` only with `--write-baseline`.
- **`skills/codecraft/scripts/compact_run.py`**
  - *Commands executed:* Runs the single command passed after `--` directly (`subprocess` with `stdin=DEVNULL`, no shell). Redacts common secret patterns before printing and before writing raw logs (best effort).
  - *Files read/written:* Writes raw logs (`0600` on POSIX) and `gain.jsonl` **outside the repo** under `$CODECRAFT_HOME` (default `<system-temp>/codecraft/raw/`), pruned to the newest **30** files and **24 hours**.
- **`skills/codecraft/scripts/detect_checks.py`**
  - *Commands executed:* None.
  - *Files read:* Walks the repo up to `--depth` (default `3`) reading project markers (`package.json`, `pyproject.toml`, `Makefile`, `go.mod`, `Cargo.toml`, `pom.xml`, `build.gradle*`, `*.csproj`/`*.sln`, `Gemfile`, `composer.json`, `mix.exs`, `Package.swift`, `CMakeLists.txt`, `pubspec.yaml`, `deno.json*`, `build.sbt`, and `.github/workflows/*.yml`). Workflow-derived commands are labelled `untrusted, review before running` and never wrapped by `--wrap`.
- **`skills/codecraft/scripts/compress_memory.py`**
  - *Commands executed:* None.
  - *Files read/written:* Reads the target markdown file; dry-run by default, writes the trimmed file and a `.bak` backup only when `--write` is passed.
- **`skills/codecraft/scripts/check_report.py`**
  - *Commands executed:* None.
  - *Files read:* Reads the specified report markdown file or `stdin`.
