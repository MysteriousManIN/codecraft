# Mechanical Hooks for Codecraft

Markdown rules are soft guidance; hooks turn them into deterministic checks.
Use these snippets to wire `scripts/verify_gate.py` into your coding agent.

## 1. Manual / Agent Pre-Completion Command

Run before writing the final completion report:

```bash
python codecraft/scripts/verify_gate.py --strict
```

To use **stale-PASS detection**:

```bash
# 1. Run your test suite, and if it passes, mark the timestamp:
pytest && python codecraft/scripts/verify_gate.py --mark-verified

# 2. Before reporting done, verify no file was edited after the test run:
python codecraft/scripts/verify_gate.py --check-fresh --strict
```

## 2. Claude Code `Stop` Hook Example

Add to `.claude/settings.json` to block completion if debug leftovers,
possible secrets, or stale verification are detected:

```json
{
  "hooks": {
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python codecraft/scripts/verify_gate.py --strict"
          }
        ]
      }
    ]
  }
}
```

## 3. Git `pre-commit` Hook Example

Add to `.git/hooks/pre-commit`:

```sh
#!/bin/sh
python codecraft/scripts/verify_gate.py --strict
```
