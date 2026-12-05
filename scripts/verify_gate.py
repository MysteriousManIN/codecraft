#!/usr/bin/env python3
"""Pre-completion verification gate for codecraft.

Checks git diff scope, scans added lines for debug leftovers or hardcoded
secrets, and optionally verifies that no modified file is newer than the last
recorded verification pass (stale-PASS detection).
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path

SECRET_PATTERNS = [
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("OpenAI/Stripe-style Key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("GitHub Token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("Private Key Header", re.compile(r"-----BEGIN (?:RSA|EC|OPENSSH|DSA|PRIVATE) KEY-----")),
    (
        "Database URI With Credentials",
        re.compile(r"(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis)://[^:\s/]+:[^@\s]+@"),
    ),
    (
        "Hardcoded Password/Secret",
        re.compile(
            r"""(?i)\b(?:password|secret|api_key|apikey|jwt_secret|client_secret|private_key)\s*[:=]\s*["'][^"']{6,}["']"""
        ),
    ),
]

DEBUG_PATTERNS = [
    ("console.log", re.compile(r"\bconsole\.log\s*\(")),
    ("debugger", re.compile(r"\bdebugger\s*;")),
    ("pdb.set_trace", re.compile(r"\bpdb\.set_trace\s*\(")),
    ("breakpoint()", re.compile(r"\bbreakpoint\s*\(")),
]

SECURITY_PATTERNS = [
    (
        "TLS verification disabled",
        re.compile(r"(?:\bverify\s*=\s*False\b|\brejectUnauthorized\s*:\s*false\b|NODE_TLS_REJECT_UNAUTHORIZED\s*=\s*[\"']?0)"),
    ),
    ("Unsafe pickle deserialization", re.compile(r"\bpickle\.loads?\s*\(")),
    ("Unsafe yaml.load (use safe_load)", re.compile(r"\byaml\.load\s*\((?!.*(?:SafeLoader|CSafeLoader))")),
    ("Subprocess with shell enabled", re.compile(r"\bshell\s*=\s*True\b")),
    ("JWT 'none' algorithm", re.compile(r"""(?i)\b(?:alg|algorithms)\s*[:=]\s*[\["']*none["'\]]*""")),
]


def run_git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )


def get_repo_root(cwd: Path) -> Path | None:
    res = run_git(["rev-parse", "--show-toplevel"], cwd)
    if res.returncode != 0:
        return None
    return Path(res.stdout.strip())


def scan_added_lines(diff_text: str) -> tuple[list[str], list[str], list[str]]:
    secrets_found: list[str] = []
    debug_found: list[str] = []
    security_warnings: list[str] = []
    current_file = "<unknown>"

    for raw_line in diff_text.splitlines():
        if raw_line.startswith("+++ b/"):
            current_file = raw_line[6:]
            continue
        if not raw_line.startswith("+") or raw_line.startswith("+++"):
            continue
        line = raw_line[1:]

        for label, pat in SECRET_PATTERNS:
            if pat.search(line):
                secrets_found.append(f"{current_file}: possible {label}")
        for label, pat in DEBUG_PATTERNS:
            if pat.search(line):
                debug_found.append(f"{current_file}: leftover {label}")
        for label, pat in SECURITY_PATTERNS:
            if pat.search(line):
                security_warnings.append(f"{current_file}: {label}")

    return secrets_found, debug_found, security_warnings


def marker_path(repo_root: Path) -> Path:
    git_dir = repo_root / ".git"
    if git_dir.is_dir():
        return git_dir / "codecraft-verified.ts"
    return repo_root / ".codecraft-verified.ts"


def check_freshness(repo_root: Path) -> tuple[bool, list[str]]:
    mfile = marker_path(repo_root)
    if not mfile.exists():
        return False, ["No verification timestamp recorded (run with --mark-verified after tests pass)."]

    verified_ts = float(mfile.read_text(encoding="utf-8").strip())
    status = run_git(["status", "--porcelain"], repo_root)
    stale_files: list[str] = []

    for line in status.stdout.splitlines():
        if not line.strip():
            continue
        rel = line[3:].split(" -> ")[-1].strip()
        fpath = repo_root / rel
        if fpath.is_file() and fpath.stat().st_mtime > verified_ts:
            stale_files.append(rel)

    if stale_files:
        return False, [f"Modified after last verification: {f}" for f in stale_files]
    return True, []


def main() -> int:
    parser = argparse.ArgumentParser(description="Codecraft pre-completion verification gate.")
    parser.add_argument("--path", default=".", help="Workspace or repo path (default: .)")
    parser.add_argument(
        "--mark-verified",
        action="store_true",
        help="Record current timestamp as the latest passing verification.",
    )
    parser.add_argument(
        "--check-fresh",
        action="store_true",
        help="Verify no modified files are newer than the --mark-verified timestamp.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if any secret, debug leftover, or stale file is found.",
    )
    parser.add_argument(
        "--security-strict",
        action="store_true",
        help="Also exit with code 1 on security review warnings.",
    )
    args = parser.parse_args()

    cwd = Path(args.path).resolve()
    repo_root = get_repo_root(cwd)
    if repo_root is None:
        print("codecraft gate: not a git repository; skipping git diff checks.")
        return 0

    if args.mark_verified:
        mfile = marker_path(repo_root)
        mfile.write_text(f"{time.time():.6f}\n", encoding="utf-8")
        print(f"codecraft gate: recorded verification timestamp at {mfile}")
        return 0

    status = run_git(["status", "--short"], repo_root)
    diff_stat = run_git(["diff", "--stat"], repo_root)
    diff_cached_stat = run_git(["diff", "--cached", "--stat"], repo_root)
    full_diff = (
        run_git(["diff", "--unified=0"], repo_root).stdout
        + "\n"
        + run_git(["diff", "--cached", "--unified=0"], repo_root).stdout
    )

    print("=== GIT STATUS ===")
    print(status.stdout.strip() or "(clean)")
    if diff_stat.stdout.strip():
        print("\n=== UNSTAGED DIFF STAT ===")
        print(diff_stat.stdout.strip())
    if diff_cached_stat.stdout.strip():
        print("\n=== STAGED DIFF STAT ===")
        print(diff_cached_stat.stdout.strip())

    secrets, debugs, security_warnings = scan_added_lines(full_diff)
    issues = secrets + debugs

    if args.check_fresh:
        fresh, stale_msgs = check_freshness(repo_root)
        if not fresh:
            issues.extend(stale_msgs)

    if security_warnings:
        print("\n=== SECURITY REVIEW WARNINGS ===")
        for item in security_warnings:
            print(f"- {item}")

    if issues:
        print("\n=== GATE FINDINGS ===")
        for item in issues:
            print(f"- {item}")
        return 1 if args.strict else 0

    if security_warnings and args.security_strict:
        return 1

    print("\ncodecraft gate: clean (no secret/debug findings).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
