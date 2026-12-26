#!/usr/bin/env python3
"""Validate completion report structure so terse wording cannot drop required parts.

Checks either:
  * Read-only short form: no What Changed / Evidence / Why / Unverified headings,
    and explicitly states that no files were changed.
  * Full/terse report: all four headings (What Changed, Evidence, Why, Unverified),
    exactly one VERDICT: PASS or VERDICT: FAIL -- <reason>, Evidence with a
    backticked command and a number, and non-empty Unverified (or `- none`).
Warns (without failing) on Unverified lines that are under 4 words or lack a
negation/limit word.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REQUIRED_HEADINGS = ("What Changed", "Evidence", "Why", "Unverified")
HEADING_RE = re.compile(r"^##\s+(.+?)\s*$")
VERDICT_LINE_RE = re.compile(r"^(?:-\s*)?VERDICT:\s*(.+?)\s*$")
VALID_VERDICT_RE = re.compile(r"^(?:PASS|FAIL\s+--\s+\S.*)$")
LIMIT_WORD_RE = re.compile(
    r"(?i)\b(not|no|could not|cannot|can't|couldn't|unavailable|skipped|missing|untested|unverified|without|unable)\b"
)
READONLY_NO_CHANGE_RE = re.compile(r"(?i)\bno files (?:were )?changed\b")


def _split_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current: str | None = None
    in_fence = False
    for ln in text.splitlines():
        if ln.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
        if not in_fence:
            m = HEADING_RE.match(ln)
            if m:
                current = m.group(1)
                sections.setdefault(current, [])
                continue
        if current is not None:
            sections[current].append(ln)
    return sections


def _extract_verdicts(text: str) -> list[str]:
    verdicts: list[str] = []
    in_fence = False
    for ln in text.splitlines():
        if ln.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = VERDICT_LINE_RE.match(ln.strip())
        if m:
            verdicts.append(m.group(1))
    return verdicts


def check_report(text: str) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for a completion report."""
    errors: list[str] = []
    warnings: list[str] = []
    sections = _split_sections(text)

    if not any(h in sections for h in REQUIRED_HEADINGS):
        if "Impact Report" in sections:
            if not READONLY_NO_CHANGE_RE.search(text):
                errors.append(
                    "Impact Report without completion headings requires an explicit 'no files changed' statement."
                )
            verdicts = _extract_verdicts(text)
            if len(verdicts) != 1 or not verdicts[0].startswith("FAIL -- ") or not verdicts[0][8:].strip():
                errors.append(
                    "Non-interactive Impact Report requires exactly one 'VERDICT: FAIL -- <reason>' line."
                )
            return errors, warnings
        if READONLY_NO_CHANGE_RE.search(text):
            return [], []
        errors.append(
            "Missing required headings (What Changed, Evidence, Why, Unverified) "
            "and no read-only 'no files changed' statement found."
        )
        return errors, warnings

    for h in REQUIRED_HEADINGS:
        if h not in sections:
            errors.append(f"Missing required heading: ## {h}")

    verdicts = _extract_verdicts(text)

    if len(verdicts) == 0:
        errors.append("Missing VERDICT line (expected 'VERDICT: PASS' or 'VERDICT: FAIL -- <reason>').")
    elif len(verdicts) > 1:
        errors.append(f"Expected exactly 1 VERDICT line, found {len(verdicts)}.")
    elif not VALID_VERDICT_RE.match(verdicts[0]):
        errors.append(f"Invalid VERDICT format: {verdicts[0]!r} (expected 'PASS' or 'FAIL -- <reason>').")

    if "Evidence" in sections:
        ev_text = "\n".join(sections["Evidence"])
        if not re.search(r"`[^`\n]+`", ev_text):
            errors.append("Evidence section must cite at least one backticked command.")
        if not re.search(r"\d+", ev_text):
            errors.append("Evidence section must include at least one observed count/number.")
        if len(verdicts) == 1 and verdicts[0] == "PASS":
            if re.search(r"\bexit[= ]+[1-9]\d*\b|\b[1-9]\d*\s+(?:failed|failures?|errors?)\b|\bFAILED\b", ev_text):
                errors.append("Contradiction: VERDICT is PASS but Evidence shows a non-zero exit or failure.")

    if "Unverified" in sections:
        unv_lines = [ln.strip() for ln in sections["Unverified"] if ln.strip()]
        if not unv_lines:
            errors.append("Unverified section must be non-empty (or '- none').")
        else:
            for ln in unv_lines:
                cleaned = ln.lstrip("-* ").strip()
                if cleaned.lower() in ("none", "none."):
                    continue
                if len(cleaned.split()) < 4:
                    warnings.append(f"Unverified item is very short (<4 words): {ln!r}")
                if not LIMIT_WORD_RE.search(cleaned):
                    warnings.append(f"Unverified item has no negation/limit word: {ln!r}")

    return errors, warnings


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file", help="Report markdown file (or '-' for stdin)")
    args = ap.parse_args()
    if args.file == "-":
        text = sys.stdin.read()
    else:
        p = Path(args.file)
        if not p.is_file():
            print(f"not a file: {p}", file=sys.stderr)
            return 2
        text = p.read_text(encoding="utf-8")

    errors, warnings = check_report(text)
    for w in warnings:
        print(f"WARNING: {w}", file=sys.stderr)
    for e in errors:
        print(f"ERROR: {e}", file=sys.stderr)
    if errors:
        return 1
    print("check_report: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
