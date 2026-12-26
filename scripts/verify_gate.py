#!/usr/bin/env python3
"""Pre-completion verification gate for codecraft.

Checks git diff scope (--allowed-paths), scans tracked, staged, and untracked
added lines for blocking secrets vs. non-blocking warnings (debug leftovers,
raw JWTs, high-entropy strings, security hazards), and optionally verifies
content-hash freshness against the last recorded verification snapshot.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

MAX_BYTES = 1_000_000
MAX_LINE_LEN = 4_000
MAX_STATUS_LINES = 50
EMPTY_TREE_SHA = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"

# (kind, file, label, line_hash)
Finding = tuple[str, str, str, str]

DIFF_ARGS = [
    "-c", "diff.noprefix=false",
    "-c", "diff.mnemonicPrefix=false",
    "-c", "core.quotepath=false",
    "diff", "--no-color", "--no-ext-diff", "--unified=0",
]

SECRET_PATTERNS = [
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("API Key (sk-*)", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("Stripe Live Key", re.compile(r"\b[sr]k_live_[0-9A-Za-z]{20,}\b")),
    ("Google API Key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("Slack Token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
    ("GitHub Token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("npm Token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
    ("PyPI Token", re.compile(r"\bpypi-[A-Za-z0-9_-]{32,}\b")),
    ("SendGrid Key", re.compile(r"\bSG\.[\w-]{16,}\.[\w-]{16,}\b")),
    ("Twilio Key", re.compile(r"\bSK[0-9a-f]{32}\b")),
    ("GCP Service Account JSON", re.compile(r'"type"\s*:\s*"service_account"')),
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

BLOCKING_FILENAMES = [
    re.compile(r"(?:^|/)\.env(?:\..+)?$"),
    re.compile(r"(?:^|/)id_rsa(?:\.pub)?$"),
]
WARN_FILENAMES = [
    re.compile(r"\.(?:pem|p12|pfx|key)$", re.IGNORECASE),
]
SAFE_ENV_FILENAMES = {".env.example", ".env.sample", ".env.template"}

DEBUG_PATTERNS: list[tuple[str, re.Pattern[str], set[str] | None]] = [
    ("console.log", re.compile(r"\bconsole\.log\s*\("), None),
    ("debugger", re.compile(r"\bdebugger\s*;"), None),
    ("pdb.set_trace", re.compile(r"\bpdb\.set_trace\s*\("), None),
    ("breakpoint()", re.compile(r"\bbreakpoint\s*\("), None),
    ("fmt.Println", re.compile(r"\bfmt\.Println\s*\("), {".go"}),
    ("printStackTrace", re.compile(r"\.printStackTrace\s*\("), {".java"}),
    ("dbg!", re.compile(r"\bdbg!\s*\("), {".rs"}),
    ("Console.WriteLine", re.compile(r"\bConsole\.WriteLine\s*\("), {".cs"}),
    ("Swift print()", re.compile(r"\bprint\s*\("), {".swift"}),
    ("Kotlin println()", re.compile(r"\bprintln\s*\("), {".kt", ".kts"}),
]

_SQL_STMT = r"(?:SELECT\s[^\"']*?\sFROM|INSERT\s+INTO|UPDATE\s+\S+\s+SET|DELETE\s+FROM)"

SECURITY_PATTERNS: list[tuple[str, re.Pattern[str], set[str] | None]] = [
    (
        "Raw JWT token",
        re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
        None,
    ),
    (
        "TLS verification disabled",
        re.compile(
            r"(?:\bverify\s*=\s*False\b|\brejectUnauthorized\s*:\s*false\b"
            r"|NODE_TLS_REJECT_UNAUTHORIZED\s*=\s*[\"']?0|InsecureSkipVerify\s*:\s*true)"
        ),
        None,
    ),
    ("Unsafe pickle deserialization", re.compile(r"\bpickle\.loads?\s*\("), None),
    ("Unsafe yaml.load (use safe_load)", re.compile(r"\byaml\.load\s*\((?!.*(?:SafeLoader|CSafeLoader))"), None),
    ("Subprocess with shell enabled", re.compile(r"\bshell\s*=\s*True\b"), None),
    ("JWT 'none' algorithm", re.compile(r"""(?i)\b(?:alg|algorithms)\s*[:=]\s*[\["']*none["'\]]*"""), None),
    ("Java ObjectInputStream", re.compile(r"\bnew\s+ObjectInputStream\s*\("), {".java"}),
    ("Rust unwrap() in non-test code", re.compile(r"\.unwrap\s*\(\s*\)"), {".rs"}),
    ("DOM innerHTML assignment", re.compile(r"\.innerHTML\s*="), {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}),
    ("Dynamic eval/exec", re.compile(r"(?<![\w.])(?:eval|exec)\s*\("), {".py", ".js", ".jsx", ".ts", ".tsx"}),
    (
        "Possible SQL string interpolation",
        re.compile(rf"""(?i)(?:\bf["'][^"']*\b{_SQL_STMT}[^"']*\{{|["'][^"']*\b{_SQL_STMT}[^"']*["']\s*\+\s*\w)"""),
        None,
    ),
    ("PHP unserialize()", re.compile(r"\bunserialize\s*\("), {".php"}),
    ("Ruby Marshal.load", re.compile(r"\bMarshal\.load\s*\("), {".rb"}),
    ("Ruby YAML.load", re.compile(r"\bYAML\.load\s*\("), {".rb"}),
    ("C# BinaryFormatter", re.compile(r"\bBinaryFormatter\b"), {".cs"}),
    ("Unsafe C gets()", re.compile(r"\bgets\s*\("), {".c", ".h", ".cpp", ".cc", ".cxx", ".hpp"}),
    ("Unsafe C strcpy()", re.compile(r"\bstrcpy\s*\("), {".c", ".h", ".cpp", ".cc", ".cxx", ".hpp"}),
    ("Piped curl-to-shell", re.compile(r"\bcurl\b[^|\n]*\|\s*(?:ba)?sh\b"), {".sh", ".bash", ".zsh", ".yml", ".yaml"}),
    ("World-writable chmod 777", re.compile(r"\bchmod\s+(?:-R\s+)?777\b"), {".sh", ".bash", ".zsh", ".dockerfile", ".yml", ".yaml"}),
    ("Terraform open CIDR 0.0.0.0/0", re.compile(r"0\.0\.0\.0/0"), {".tf", ".tfvars"}),
    ("Terraform public-read ACL", re.compile(r"public-read"), {".tf", ".tfvars"}),
    ("Dockerfile USER root", re.compile(r"^\s*USER\s+root\b", re.IGNORECASE), {".dockerfile"}),
    ("Dockerfile :latest tag", re.compile(r"^\s*FROM\s+\S+:latest\b", re.IGNORECASE), {".dockerfile"}),
]

QUOTED_LONG_RE = re.compile(r"""["']([A-Za-z0-9+/=_-]{32,})["']""")
CLI_DEBUG_ALLOWED_DIRS = ("tests/", "scripts/", "cli/", "bin/")
DEFAULT_IGNORE_GLOBS = ("*.lock", "package-lock.json", "pnpm-lock.yaml", "yarn.lock")


class GateError(RuntimeError):
    """Raised when the verification gate cannot run (git missing, timeout, etc.)."""


def run_git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=30,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        raise GateError(f"git unavailable: {exc}") from exc


def get_repo_root(cwd: Path) -> Path | None:
    res = run_git(["rev-parse", "--show-toplevel"], cwd)
    if res.returncode != 0:
        return None
    return Path(res.stdout.strip())


def _shannon_entropy(s: str) -> float:
    if not s:
        return 0.0
    counts: dict[str, int] = {}
    for ch in s:
        counts[ch] = counts.get(ch, 0) + 1
    length = len(s)
    return -sum((c / length) * math.log2(c / length) for c in counts.values())


def _is_ignored_path(rel_path: str, ignore_globs: list[str]) -> bool:
    norm = rel_path.replace("\\", "/")
    for pat in [*DEFAULT_IGNORE_GLOBS, *ignore_globs]:
        if fnmatch.fnmatch(norm, pat) or fnmatch.fnmatch(Path(norm).name, pat):
            return True
    return False


def _is_cli_or_test_path(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/").removeprefix("./")
    return any(norm.startswith(d) or f"/{d}" in norm for d in CLI_DEBUG_ALLOWED_DIRS)


def _is_sensitive_filename(rel_path: str) -> str | None:
    norm = rel_path.replace("\\", "/")
    if Path(norm).name in SAFE_ENV_FILENAMES:
        return None
    if any(pat.search(norm) for pat in BLOCKING_FILENAMES):
        return "block"
    if any(pat.search(norm) for pat in WARN_FILENAMES):
        return "warn"
    return None


def load_ignore_globs(repo_root: Path) -> list[str]:
    ignore_file = repo_root / ".codecraft-ignore"
    if not ignore_file.is_file():
        return []
    globs: list[str] = []
    for line in ignore_file.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            globs.append(stripped)
    return globs


def load_baseline(repo_root: Path) -> set[tuple[str, str, str]]:
    baseline_file = repo_root / ".codecraft-baseline.json"
    if not baseline_file.is_file():
        return set()
    try:
        data = json.loads(baseline_file.read_text(encoding="utf-8"))
        entries = data if isinstance(data, list) else data.get("findings", [])
        return {
            (str(e["file"]), str(e["label"]), str(e["line_hash"]))
            for e in entries
            if isinstance(e, dict) and {"file", "label", "line_hash"} <= e.keys()
        }
    except (ValueError, OSError):
        return set()


def _line_hash(line: str) -> str:
    return hashlib.sha256(line.strip().encode("utf-8")).hexdigest()[:16]


def scan_added_lines_structured(
    diff_text: str,
    ignore_globs: list[str] | None = None,
    baseline: set[tuple[str, str, str]] | None = None,
    only_files: set[str] | None = None,
) -> list[Finding]:
    findings: list[Finding] = []
    current_file = "<unknown>"
    globs = ignore_globs or []
    base = baseline or set()
    seen_files: set[str] = set()

    for raw_line in diff_text.splitlines():
        m = re.match(r'^\+\+\+ "?(?:b/)?(.*?)"?$', raw_line)
        if m:
            candidate = m.group(1)
            if candidate != "/dev/null":
                current_file = candidate
                if current_file not in seen_files:
                    seen_files.add(current_file)
                    if (only_files is None or current_file in only_files) and not _is_ignored_path(current_file, globs):
                        sev = _is_sensitive_filename(current_file)
                        if sev == "block" and (current_file, "sensitive file added", "file") not in base:
                            findings.append(("secret", current_file, "sensitive file added", "file"))
                        elif sev == "warn" and (current_file, "possible key/cert file", "file") not in base:
                            findings.append(("security", current_file, "possible key/cert file", "file"))
            continue

        if not raw_line.startswith("+") or raw_line.startswith("+++"):
            continue
        if only_files is not None and current_file not in only_files:
            continue
        if _is_ignored_path(current_file, globs):
            continue

        line = raw_line[1:]
        if len(line) > MAX_LINE_LEN or "codecraft:ignore" in line:
            continue

        name_lower = Path(current_file).name.lower()
        ext = ".dockerfile" if (name_lower == "dockerfile" or name_lower.startswith("dockerfile.")) else Path(current_file).suffix.lower()
        lhash: str | None = None

        def lh() -> str:
            nonlocal lhash
            if lhash is None:
                lhash = _line_hash(line)
            return lhash

        matched_secret = False
        for label, pat in SECRET_PATTERNS:
            if pat.search(line):
                matched_secret = True
                h = lh()
                if (current_file, label, h) not in base:
                    findings.append(("secret", current_file, label, h))
                break

        for label, pat, exts in DEBUG_PATTERNS:
            if exts is not None and ext not in exts:
                continue
            if label in {"console.log", "fmt.Println", "Console.WriteLine", "Swift print()", "Kotlin println()"} and _is_cli_or_test_path(current_file):
                continue
            if pat.search(line):
                h = lh()
                if (current_file, label, h) not in base:
                    findings.append(("debug", current_file, label, h))

        for label, pat, exts in SECURITY_PATTERNS:
            if exts is not None and ext not in exts:
                continue
            if label == "Rust unwrap() in non-test code" and _is_cli_or_test_path(current_file):
                continue
            if pat.search(line):
                h = lh()
                if (current_file, label, h) not in base:
                    findings.append(("security", current_file, label, h))

        if not matched_secret:
            for qm in QUOTED_LONG_RE.finditer(line):
                token = qm.group(1)
                if _shannon_entropy(token) >= 4.5:
                    h = lh()
                    if (current_file, "High-entropy string", h) not in base:
                        findings.append(("security", current_file, "High-entropy string", h))
                    break

    return findings


def _format_findings(findings: list[Finding]) -> tuple[list[str], list[str], list[str]]:
    secrets: list[str] = []
    debugs: list[str] = []
    security: list[str] = []
    for kind, fpath, label, _ in findings:
        if kind == "secret":
            prefix = f"{fpath}: {label}" if label == "sensitive file added" else f"{fpath}: possible {label}"
            secrets.append(prefix)
        elif kind == "debug":
            debugs.append(f"{fpath}: leftover {label}")
        else:
            security.append(f"{fpath}: {label}")
    return secrets, debugs, security


def scan_added_lines(
    diff_text: str,
    ignore_globs: list[str] | None = None,
    baseline: set[tuple[str, str, str]] | None = None,
) -> tuple[list[str], list[str], list[str]]:
    return _format_findings(scan_added_lines_structured(diff_text, ignore_globs=ignore_globs, baseline=baseline))


def untracked_as_diff(repo_root: Path, only_files: set[str] | None = None) -> str:
    res = run_git(["ls-files", "-o", "--exclude-standard", "-z"], repo_root)
    out: list[str] = []
    for rel in filter(None, res.stdout.split("\0")):
        if rel == ".codecraft-verified.json":
            continue
        if only_files is not None and rel not in only_files:
            continue
        p = repo_root / rel
        try:
            if not p.is_file() or p.stat().st_size > MAX_BYTES:
                continue
            data = p.read_bytes()
        except OSError:
            continue
        if b"\0" in data[:8192]:
            continue
        out.append(f"+++ b/{rel}")
        out.extend("+" + ln for ln in data.decode("utf-8", "replace").splitlines())
    return "\n".join(out)


def marker_path(repo_root: Path) -> Path:
    res = run_git(["rev-parse", "--absolute-git-dir"], repo_root)
    if res.returncode == 0 and res.stdout.strip():
        return Path(res.stdout.strip()) / "codecraft-verified.json"
    git_dir = repo_root / ".git"
    if git_dir.is_dir():
        return git_dir / "codecraft-verified.json"
    return repo_root / ".codecraft-verified.json"


def start_path(repo_root: Path) -> Path:
    return marker_path(repo_root).with_name("codecraft-start.json")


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
            if i < len(tokens):
                old_rel = tokens[i]
                i += 1
                if "R" in status_xy and old_rel != ".codecraft-verified.json":
                    hashes[old_rel] = "<deleted>"
        if rel == ".codecraft-verified.json":
            continue
        digest = _sha256_file(repo_root / rel)
        hashes[rel] = digest if digest is not None else "<deleted>"
    return hashes


def _get_head_sha(repo_root: Path) -> str:
    res = run_git(["rev-parse", "HEAD"], repo_root)
    return res.stdout.strip() if res.returncode == 0 else "<unborn>"


def _committed_files_since(repo_root: Path, base_head: str) -> list[str]:
    cur_head = _get_head_sha(repo_root)
    if cur_head == "<unborn>" or base_head == cur_head:
        return []
    diff_base = EMPTY_TREE_SHA if base_head == "<unborn>" else base_head
    res = run_git(["diff", "--name-only", "--no-renames", "-z", f"{diff_base}..HEAD"], repo_root)
    if res.returncode != 0:
        return []
    return sorted(filter(None, res.stdout.split("\0")))


def _has_commits_since_snapshot(repo_root: Path) -> bool:
    mfile = marker_path(repo_root)
    if mfile.exists():
        try:
            snap = json.loads(mfile.read_text(encoding="utf-8"))
            if isinstance(snap, dict) and isinstance(snap.get("head"), str):
                return bool(_committed_files_since(repo_root, snap["head"]))
        except (ValueError, OSError):
            return True
        return False
    start_snap = _read_start_snapshot(repo_root)
    if start_snap is not None and start_snap[0] is not None:
        return bool(_committed_files_since(repo_root, start_snap[0]))
    return False


def _read_start_snapshot(repo_root: Path) -> tuple[str | None, dict[str, str]] | None:
    spath = start_path(repo_root)
    if not spath.is_file():
        return None
    try:
        data = json.loads(spath.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None
    except (OSError, ValueError):
        return None
    if isinstance(data.get("files"), dict) and isinstance(data.get("head"), str):
        return data["head"], data["files"]
    return None, data


def mark_start(repo_root: Path, dirty_hashes: dict[str, str] | None = None) -> Path:
    hashes = dirty_hashes if dirty_hashes is not None else _dirty_file_hashes(repo_root)
    snapshot = {"head": _get_head_sha(repo_root), "files": hashes}
    spath = start_path(repo_root)
    spath.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return spath


def changed_since_start(repo_root: Path, dirty_hashes: dict[str, str]) -> set[str] | None:
    parsed = _read_start_snapshot(repo_root)
    if parsed is None:
        return None
    s_head, base = parsed
    changed = {r for r, h in dirty_hashes.items() if base.get(r) != h}
    changed |= {r for r in base if r not in dirty_hashes}
    if s_head is not None:
        changed.update(_committed_files_since(repo_root, s_head))
    return changed


def mark_verified(repo_root: Path, dirty_hashes: dict[str, str] | None = None) -> Path:
    snapshot = {
        "head": _get_head_sha(repo_root),
        "files": dirty_hashes if dirty_hashes is not None else _dirty_file_hashes(repo_root),
    }
    mfile = marker_path(repo_root)
    mfile.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return mfile


def check_freshness(
    repo_root: Path,
    dirty_hashes: dict[str, str] | None = None,
    since_start: set[str] | None = None,
) -> tuple[bool, list[str]]:
    if since_start is not None and not since_start:
        return True, []

    mfile = marker_path(repo_root)
    if not mfile.exists():
        return False, ["No verification snapshot recorded (run with --mark-verified after tests pass)."]

    try:
        snapshot = json.loads(mfile.read_text(encoding="utf-8"))
        if not isinstance(snapshot, dict) or not isinstance(snapshot.get("files", {}), dict):
            raise ValueError("invalid snapshot schema")
    except (ValueError, OSError):
        return False, ["Corrupt verification snapshot (re-run with --mark-verified after tests pass)."]

    recorded_files: dict[str, str] = snapshot.get("files", {})
    current_files = dirty_hashes if dirty_hashes is not None else _dirty_file_hashes(repo_root)

    stale_msgs: list[str] = []
    for rel, rec_hash in sorted(recorded_files.items()):
        if since_start is not None and rel not in since_start:
            continue
        cur_hash = _sha256_file(repo_root / rel) or "<deleted>"
        if cur_hash != rec_hash:
            stale_msgs.append(f"Modified after last verification: {rel}")

    new_candidates = set(current_files) - set(recorded_files)
    rec_head = snapshot.get("head")
    if isinstance(rec_head, str):
        new_candidates |= set(_committed_files_since(repo_root, rec_head)) - set(recorded_files)
    if since_start is not None:
        new_candidates &= since_start
    for rel in sorted(new_candidates):
        stale_msgs.append(f"New change after last verification: {rel}")

    if stale_msgs:
        return False, stale_msgs
    return True, []


def changed_files_vs_base(repo_root: Path, base: str) -> list[str]:
    res = run_git(["diff", "--name-only", "--no-renames", "-z", f"{base}...HEAD"], repo_root)
    return sorted(filter(None, res.stdout.split("\0")))


def check_scope(
    repo_root: Path,
    allowed_patterns: list[str],
    files: list[str] | None = None,
    dirty_hashes: dict[str, str] | None = None,
    since_start: set[str] | None = None,
) -> list[str]:
    if files is not None:
        changed = files
    elif since_start is not None:
        changed = sorted(since_start)
    else:
        hashes = dirty_hashes if dirty_hashes is not None else _dirty_file_hashes(repo_root)
        changed = sorted(hashes.keys())

    violations: list[str] = []
    for rel in changed:
        norm = rel.replace("\\", "/")
        if not any(norm == pat or fnmatch.fnmatch(norm, pat) for pat in allowed_patterns):
            violations.append(f"Out-of-scope file modified: {rel}")
    return violations


def run_gitleaks(repo_root: Path, base: str | None = None) -> tuple[list[str], list[str]]:
    exe = shutil.which("gitleaks")
    if not exe:
        return [], []
    cmd = [exe, "git", "--log-opts", f"{base}..HEAD"] if base else [exe, "dir", "."]
    cmd += ["--no-banner", "--report-format", "json", "--report-path", "-"]
    try:
        res = subprocess.run(
            cmd,
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [], [f"gitleaks failed to run ({exc}); regex scan only"]

    if res.returncode == 0:
        return [], []
    if res.returncode == 1:
        try:
            items = json.loads(res.stdout or "[]")
        except ValueError:
            return [], ["gitleaks output unreadable; regex scan only"]
        return [f"{it.get('File', '<unknown>')}: gitleaks {it.get('RuleID', 'secret')}" for it in items], []
    return [], [f"gitleaks exited {res.returncode}; regex scan only"]


def _read_hook_stdin() -> dict:
    if sys.stdin.isatty():
        return {}
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except (ValueError, OSError):
        return {}


def main() -> int:
    parser = argparse.ArgumentParser(description="Codecraft pre-completion verification gate.")
    parser.add_argument("--path", default=".", help="Workspace or repo path (default: .)")
    parser.add_argument("--base", help="Diff HEAD against this ref (for CI), e.g. origin/main")
    parser.add_argument(
        "--allowed-paths",
        nargs="+",
        help="Glob patterns for files allowed to be modified (enforces scope).",
    )
    parser.add_argument(
        "--mark-start",
        action="store_true",
        help="Record pre-existing dirty-file hashes at task start so they are ignored later.",
    )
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
        "--write-baseline",
        action="store_true",
        help="Write current findings to .codecraft-baseline.json and exit 0.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Deprecated no-op (strict blocking is now the default; use --report-only to disable).",
    )
    parser.add_argument(
        "--report-only",
        action="store_true",
        help="Print findings without failing (always exits 0).",
    )
    parser.add_argument(
        "--security-strict",
        action="store_true",
        help="Also fail on security review warnings.",
    )
    parser.add_argument(
        "--warn-strict",
        action="store_true",
        help="Also fail on all non-blocking warnings (debug leftovers and security warnings).",
    )
    parser.add_argument(
        "--hook-mode",
        action="store_true",
        help="Claude Code Stop hook mode: checks stop_hook_active, writes blocks to stderr, exits 2 on block.",
    )
    parser.add_argument(
        "--format",
        choices=("full", "compact", "json"),
        default="full",
        help="Output format (default: full).",
    )
    args = parser.parse_args()

    if args.hook_mode:
        hook_data = _read_hook_stdin()
        if hook_data.get("stop_hook_active"):
            return 0

    out_stream = sys.stderr if args.hook_mode else sys.stdout

    try:
        cwd = Path(args.path).resolve()
        repo_root = get_repo_root(cwd)
        if repo_root is None:
            print("codecraft gate: not a git repository; cannot verify.", file=sys.stderr)
            return 0 if args.report_only else 2

        dirty_hashes = _dirty_file_hashes(repo_root)

        if args.mark_start:
            spath = mark_start(repo_root, dirty_hashes)
            print(f"codecraft gate: recorded task-start snapshot at {spath}", file=out_stream)
            return 0

        if args.mark_verified:
            mfile = mark_verified(repo_root, dirty_hashes)
            print(f"codecraft gate: recorded verification snapshot at {mfile}", file=out_stream)
            return 0

        since_start = None if args.base else changed_since_start(repo_root, dirty_hashes)

        if args.format == "full":
            print("=== GIT STATUS ===", file=out_stream)
            if dirty_hashes:
                dirty_list = sorted(dirty_hashes.keys())
                shown = dirty_list[:MAX_STATUS_LINES]
                print("\n".join(shown), file=out_stream)
                if len(dirty_list) > MAX_STATUS_LINES:
                    print(f"... {len(dirty_list) - MAX_STATUS_LINES} more", file=out_stream)
            else:
                print("(clean)", file=out_stream)

        if args.base:
            diff_res = run_git([*DIFF_ARGS, f"{args.base}...HEAD"], repo_root)
            if diff_res.returncode != 0:
                print(f"codecraft gate: failed to diff against {args.base}: {diff_res.stderr.strip()}", file=sys.stderr)
                return 0 if args.report_only else 2
            full_diff = diff_res.stdout
        else:
            head_sha = _get_head_sha(repo_root)
            unstaged = run_git(DIFF_ARGS, repo_root).stdout
            if head_sha == "<unborn>":
                staged = run_git([*DIFF_ARGS, "--cached", EMPTY_TREE_SHA], repo_root).stdout
            else:
                staged = run_git([*DIFF_ARGS, "--cached"], repo_root).stdout
            untracked = untracked_as_diff(repo_root, only_files=since_start)
            committed_diff = ""
            start_snap = _read_start_snapshot(repo_root)
            if start_snap is not None and start_snap[0] is not None and head_sha != "<unborn>" and start_snap[0] != head_sha:
                diff_base = EMPTY_TREE_SHA if start_snap[0] == "<unborn>" else start_snap[0]
                committed_diff = run_git([*DIFF_ARGS, f"{diff_base}..HEAD"], repo_root).stdout
            full_diff = "\n".join(part for part in (unstaged, staged, untracked, committed_diff) if part)

        ignore_globs = load_ignore_globs(repo_root)
        baseline = set() if args.write_baseline else load_baseline(repo_root)
        raw_findings = scan_added_lines_structured(
            full_diff,
            ignore_globs=ignore_globs,
            baseline=baseline,
            only_files=since_start,
        )

        if args.write_baseline:
            entries = [{"file": f, "label": l, "line_hash": h} for _, f, l, h in raw_findings]
            bfile = repo_root / ".codecraft-baseline.json"
            bfile.write_text(json.dumps({"findings": entries}, indent=2) + "\n", encoding="utf-8")
            print(f"codecraft gate: wrote {len(entries)} finding(s) to {bfile}", file=out_stream)
            return 0

        secrets, debugs, security_warnings = _format_findings(raw_findings)
        gl_secrets, gl_warnings = run_gitleaks(repo_root, base=args.base)
        secrets.extend(gl_secrets)
        security_warnings.extend(gl_warnings)

        blocking = list(secrets)
        if args.allowed_paths:
            base_files = changed_files_vs_base(repo_root, args.base) if args.base else None
            blocking.extend(
                check_scope(
                    repo_root,
                    args.allowed_paths,
                    files=base_files,
                    dirty_hashes=dirty_hashes,
                    since_start=since_start,
                )
            )

        if args.check_fresh:
            if args.hook_mode and not dirty_hashes and not _has_commits_since_snapshot(repo_root):
                pass
            else:
                fresh, stale_msgs = check_freshness(
                    repo_root,
                    dirty_hashes=dirty_hashes,
                    since_start=since_start,
                )
                if not fresh:
                    blocking.extend(stale_msgs)

        has_strict_warn = (args.warn_strict and (debugs or security_warnings)) or (
            args.security_strict and security_warnings
        )
        failed = bool(blocking or has_strict_warn)
        exit_code = 0 if (not failed or args.report_only) else (2 if args.hook_mode else 1)

        if args.format == "json":
            payload = {
                "blocking": blocking,
                "warnings": security_warnings,
                "debug": debugs,
                "exit": exit_code,
            }
            print(json.dumps(payload), file=out_stream)
            return exit_code

        if args.format == "compact":
            if not blocking and not security_warnings and not debugs:
                print("codecraft gate: clean (no blocking findings).", file=out_stream)
                return exit_code
            print(
                f"codecraft gate: blocking={len(blocking)} security={len(security_warnings)} debug={len(debugs)}",
                file=out_stream,
            )
            if security_warnings:
                print("=== SECURITY REVIEW WARNINGS ===", file=out_stream)
                for item in security_warnings[:10]:
                    print(f"- {item}", file=out_stream)
                if len(security_warnings) > 10:
                    print(f"... {len(security_warnings) - 10} more (use --format full)", file=out_stream)
            if debugs:
                print("=== DEBUG WARNINGS (non-blocking) ===", file=out_stream)
                for item in debugs[:10]:
                    print(f"- {item}", file=out_stream)
                if len(debugs) > 10:
                    print(f"... {len(debugs) - 10} more (use --format full)", file=out_stream)
            if blocking:
                print("=== BLOCKING GATE FINDINGS ===", file=out_stream)
                for item in blocking:
                    print(f"- {item}", file=out_stream)
            return exit_code

        if security_warnings:
            print("\n=== SECURITY REVIEW WARNINGS ===", file=out_stream)
            for item in security_warnings:
                print(f"- {item}", file=out_stream)

        if debugs:
            print("\n=== DEBUG WARNINGS (non-blocking) ===", file=out_stream)
            for item in debugs:
                print(f"- {item}", file=out_stream)

        if failed:
            if blocking:
                print("\n=== BLOCKING GATE FINDINGS ===", file=out_stream)
                for item in blocking:
                    print(f"- {item}", file=out_stream)
            return exit_code

        print("\ncodecraft gate: clean (no blocking findings).", file=out_stream)
        return exit_code

    except GateError as exc:
        print(f"codecraft gate: {exc}", file=sys.stderr)
        return 0 if args.report_only else 2


if __name__ == "__main__":
    sys.exit(main())
