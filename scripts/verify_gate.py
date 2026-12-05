#!/usr/bin/env python3
"""Pre-completion verification gate for codecraft.

Checks git diff scope, scans added lines for blocking secrets vs. non-blocking
warnings (debug leftovers, raw JWTs, security hazards), and optionally verifies
content-hash freshness against the last recorded verification snapshot.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

SECRET_PATTERNS = [
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("API Key (sk-*)", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("Google API Key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("Slack Token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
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
        "Raw JWT token",
        re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    ),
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
        return git_dir / "codecraft-verified.json"
    return repo_root / ".codecraft-verified.json"


def _sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _dirty_file_hashes(repo_root: Path) -> dict[str, str]:
    """Return {relative_path: sha256_or_deleted} for all dirty/untracked files."""
    res = run_git(["status", "--porcelain", "-z", "-uall"], repo_root)
    tokens = res.stdout.split("\0")
    hashes: dict[str, str] = {}
    i = 0
    while i < len(tokens):
        entry = tokens[i]
        i += 1
        if len(entry) < 4:
            continue
        status_xy = entry[:2]
        rel = entry[3:]
        if "R" in status_xy or "C" in status_xy:
            # Rename/copy entries carry an extra NUL-separated source path.
            if i < len(tokens):
                i += 1
        digest = _sha256_file(repo_root / rel)
        hashes[rel] = digest if digest is not None else "<deleted>"
    return hashes


def _get_head_sha(repo_root: Path) -> str:
    res = run_git(["rev-parse", "HEAD"], repo_root)
    return res.stdout.strip() if res.returncode == 0 else "<unborn>"


def mark_verified(repo_root: Path) -> Path:
    snapshot = {
        "head": _get_head_sha(repo_root),
        "files": _dirty_file_hashes(repo_root),
    }
    mfile = marker_path(repo_root)
    mfile.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return mfile


def check_freshness(repo_root: Path) -> tuple[bool, list[str]]:
    mfile = marker_path(repo_root)
    if not mfile.exists():
        return False, ["No verification snapshot recorded (run with --mark-verified after tests pass)."]

    snapshot = json.loads(mfile.read_text(encoding="utf-8"))
    recorded_head = snapshot.get("head", "<unborn>")
    current_head = _get_head_sha(repo_root)
    if current_head != recorded_head:
        return False, [f"HEAD changed since last verification ({recorded_head[:7]} -> {current_head[:7]})."]

    recorded_files: dict[str, str] = snapshot.get("files", {})
    current_files = _dirty_file_hashes(repo_root)

    stale_msgs: list[str] = []
    for rel in sorted(set(recorded_files) | set(current_files)):
        if current_files.get(rel) != recorded_files.get(rel):
            stale_msgs.append(f"Modified after last verification: {rel}")

    if stale_msgs:
        return False, stale_msgs
    return True, []


def main() -> int:
    parser = argparse.ArgumentParser(description="Codecraft pre-completion verification gate.")
    parser.add_argument("--path", default=".", help="Workspace or repo path (default: .)")
    parser.add_argument(
        "--mark-verified",
        action="store_true",
        help="Record content-hash snapshot of the latest passing verification.",
    )
    parser.add_argument(
        "--check-fresh",
        action="store_true",
        help="Verify no tracked/untracked changes occurred since --mark-verified.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 on blocking findings (secrets, private keys, stale files).",
    )
    parser.add_argument(
        "--security-strict",
        action="store_true",
        help="Also exit with code 1 on security review warnings.",
    )
    parser.add_argument(
        "--warn-strict",
        action="store_true",
        help="Also exit with code 1 on all non-blocking warnings (debug leftovers and security warnings).",
    )
    args = parser.parse_args()

    cwd = Path(args.path).resolve()
    repo_root = get_repo_root(cwd)
    if repo_root is None:
        print("codecraft gate: not a git repository; skipping git diff checks.")
        return 0

    if args.mark_verified:
        mfile = mark_verified(repo_root)
        print(f"codecraft gate: recorded verification snapshot at {mfile}")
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
    blocking = list(secrets)

    if args.check_fresh:
        fresh, stale_msgs = check_freshness(repo_root)
        if not fresh:
            blocking.extend(stale_msgs)

    if security_warnings:
        print("\n=== SECURITY REVIEW WARNINGS ===")
        for item in security_warnings:
            print(f"- {item}")

    if debugs:
        print("\n=== DEBUG WARNINGS (non-blocking) ===")
        for item in debugs:
            print(f"- {item}")

    if blocking:
        print("\n=== BLOCKING GATE FINDINGS ===")
        for item in blocking:
            print(f"- {item}")
        return 1 if args.strict else 0

    if args.warn_strict and (debugs or security_warnings):
        return 1
    if args.security_strict and security_warnings:
        return 1

    print("\ncodecraft gate: clean (no blocking findings).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
