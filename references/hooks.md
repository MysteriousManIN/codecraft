# Mechanical Hooks for Codecraft

Markdown rules are soft guidance; hooks turn them into deterministic checks.
Use these snippets to wire `scripts/verify_gate.py` into your workflow.

> **Path note:** Replace `scripts/verify_gate.py` below with the actual path
> where `codecraft` is installed or vendored in your repo (for example,
> `~/.gemini/config/skills/codecraft/scripts/verify_gate.py` or
> `codecraft/scripts/verify_gate.py`).

## 1. Manual / Agent Pre-Completion Command

Run before writing the final completion report:

```bash
python scripts/verify_gate.py --strict
```

- `--strict` blocks on secrets, private keys, and stale verification (debug
  leftovers and security review hints are printed as non-blocking warnings).
- Add `--security-strict` to fail on security review warnings (disabled TLS
  verification, subprocess shell execution, raw JWTs, unsafe deserialization),
  or `--warn-strict` to fail on all warnings including `console.log` / `pdb.set_trace`.

To use **content-hash stale-PASS detection**:

```bash
# 1. Run your test suite, and if it passes, record the content-hash snapshot:
pytest && python scripts/verify_gate.py --mark-verified

# 2. Before reporting done, verify no file content changed after the test run:
python scripts/verify_gate.py --check-fresh --strict
```

## 2. GitHub Actions CI Gate (Agent-Agnostic)

Add to `.github/workflows/codecraft-gate.yml` to enforce the gate on pull
requests regardless of which editor or agent authored the code:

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
        run: python scripts/verify_gate.py --strict --security-strict
```

## 3. Claude Code `Stop` Hook Example

Add to `.claude/settings.json` to block completion if secrets or stale
verification are detected:

```json
{
  "hooks": {
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python scripts/verify_gate.py --strict"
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
python scripts/verify_gate.py --strict
```
