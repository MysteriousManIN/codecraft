#!/usr/bin/env python3
"""Deterministic size trimmer for instruction/memory files (CLAUDE.md, AGENTS.md, SKILL.md).

Lossless in meaning: only trailing whitespace, runs of blank lines and exact
consecutive duplicate lines are removed, and never inside fenced code blocks.
Dry run by default. --write keeps a .bak copy. No model is involved.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path


def trim(text: str) -> str:
    out: list[str] = []
    in_fence = False
    prev = None
    blank = 0
    for raw in text.splitlines():
        if raw.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
            out.append(raw.rstrip())
            prev, blank = None, 0
            continue
        if in_fence:
            out.append(raw)
            continue
        ln = raw.rstrip()
        if ln == "":
            blank += 1
            if blank > 1:
                continue
            out.append(ln)
            prev = None
            continue
        blank = 0
        if ln == prev and not ln.lstrip().startswith(("|", "-", "*", "#")):
            continue
        out.append(ln)
        prev = ln
    return "\n".join(out).strip("\n") + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file")
    ap.add_argument("--write", action="store_true", help="write result; keeps FILE.bak")
    ap.add_argument("--budget", type=int, default=None, help="fail (exit 1) if result exceeds N bytes")
    a = ap.parse_args()
    p = Path(a.file)
    if not p.is_file():
        print(f"not a file: {p}", file=sys.stderr)
        return 2
    before = p.read_text(encoding="utf-8")
    after = trim(before)
    b, c = len(before.encode()), len(after.encode())
    print(f"{p}: {b}B -> {c}B (-{b - c}B, est. tokens saved ~{(b - c) // 4}, bytes/4 estimate)")
    if a.write and after != before:
        shutil.copyfile(p, p.with_name(p.name + ".bak"))
        p.write_text(after, encoding="utf-8")
        print(f"written; backup at {p.name}.bak")
    if a.budget is not None and c > a.budget:
        print(f"OVER BUDGET: {c}B > {a.budget}B", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
