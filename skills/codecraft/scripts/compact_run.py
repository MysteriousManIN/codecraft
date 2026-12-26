#!/usr/bin/env python3
"""Run a command and print token-lean output without hiding failures.

Native replacement for output-filter proxies. Guarantees:
  * the child's exit code is passed through unchanged and always printed;
  * the full raw output is saved to a private log and its path is printed;
  * on any filter error, or if filtering would not shrink the output, raw
    output is printed;
  * test runs that show no passed-test count are flagged WARNING (never PASS).
Usage: compact_run.py [--raw] [--timeout S] [--cwd DIR] [--gain] -- CMD ARGS...
No shell is used. Pipelines: run them with the normal shell tool instead.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter, OrderedDict
from pathlib import Path

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
FAIL_HINT = re.compile(
    r"(?i)\b(error|errors|fail|failed|failure|failures|traceback|assert\w*|panic\w*|exception|fatal|denied|timeout)\b"
)
KEEP_FILES = 30
KEEP_SECONDS = 24 * 3600
DIAG_RE = re.compile(r"^(?P<f>[^\s:(][^:(]*?)(?:[:(])(?P<l>\d+)(?:[:,]\d+)?\)?\s*[:\-]?\s*(?P<m>.+)$")
GREP_RE = re.compile(r"^(?P<f>[^:\n]+?):(?:(?P<l>\d+):)?(?P<t>.*)$")
_PEM_RE = re.compile(
    r"(-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----)[\s\S]*?(-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)"
)
_URL_CRED_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://[^:\s/@]+:)([^@\s]+)(@)")
_PROVIDER_KEY_RE = re.compile(
    r"\b(?:(?:AKIA|ASIA)[0-9A-Z]{16}|sk-ant-[A-Za-z0-9_-]{10,}|sk_(?:live|test)_[A-Za-z0-9]{10,}"
    r"|sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
    r"|xox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{20,}|npm_[A-Za-z0-9]{20,}"
    r"|SG\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})\b"
)
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")
_AUTH_HEADER_RE = re.compile(
    r"(?im)^(\s*authorization\s*:\s*(?:(?:bearer|basic|token|digest)\s+)?)([^\r\n]+)"
)
_COOKIE_HEADER_RE = re.compile(r"(?im)^(\s*(?:set-)?cookie\s*:\s*)([^\r\n]+)")
_SECRET_NAMES = (
    r"password|passwd|pwd|pass|secret|secret[-_]?key|client[-_]?secret|api[-_]?key|access[-_]?key|private[-_]?key"
    r"|token|auth[-_]?token|access[-_]?token|refresh[-_]?token|authorization"
)
_ASSIGN_SECRET_RE = re.compile(
    rf"(?i)(?<![A-Za-z0-9_-])((?:--)?(?P<kq>[\"']?)(?:[A-Za-z0-9]+[-_])*(?:{_SECRET_NAMES})(?P=kq)\s*[:=]\s*)"
    rf"(?:(?P<vq>[\"'])(?P<qval>[^\r\n]*?)(?P=vq)|(?P<uval>[^\s,;}}\]\r\n]+))"
)
_CLI_FLAG_SECRET_RE = re.compile(
    rf"(?i)(?<![A-Za-z0-9_-])(--(?:[A-Za-z0-9]+[-_])*(?:{_SECRET_NAMES})\s+)"
    rf"(?:(?P<vq>[\"'])(?P<qval>[^\r\n]*?)(?P=vq)|(?P<uval>[^\s\r\n]+))"
)
_SAFE_VALUES = {"passed", "failed", "error", "skipped", "ok", "none", "null", "true", "false"}
_UNQUOTED_TYPE_RE = re.compile(
    r"^(?:str|int|float|bool|bytes|dict|list|set|tuple|object|Any"
    r"|(?:Optional|Union|List|Dict|Set|Tuple|Callable|Sequence|Mapping|Literal|Annotated|Type|Final)\[.*\]?)$"
)
_UNQUOTED_ATTR_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+$")


def _repl_pem(m: re.Match[str]) -> str:
    return f"{m.group(1)}\n[REDACTED]\n{m.group(2)}" if m.group(2) else f"{m.group(1)}\n[REDACTED]"


def _repl_secret_val(m: re.Match[str]) -> str:
    prefix = m.group(1)
    vq = m.group("vq")
    val = m.group("qval") if vq else m.group("uval")
    if not val or val == "[REDACTED]" or val.lower() in _SAFE_VALUES:
        return m.group(0)
    if not vq:
        if _UNQUOTED_TYPE_RE.match(val) or "(" in val or val.endswith(")") or _UNQUOTED_ATTR_RE.match(val):
            return m.group(0)
    return f"{prefix}{vq}[REDACTED]{vq}" if vq else f"{prefix}[REDACTED]"


def redact_secrets(text: str) -> str:
    """Best-effort secret redaction for command output before printing or logging."""
    text = _PEM_RE.sub(_repl_pem, text)
    text = _URL_CRED_RE.sub(r"\1[REDACTED]\3", text)
    text = _PROVIDER_KEY_RE.sub("[REDACTED]", text)
    text = _JWT_RE.sub("[REDACTED]", text)
    text = _AUTH_HEADER_RE.sub(r"\1[REDACTED]", text)
    text = _COOKIE_HEADER_RE.sub(r"\1[REDACTED]", text)
    text = _ASSIGN_SECRET_RE.sub(_repl_secret_val, text)
    text = _CLI_FLAG_SECRET_RE.sub(_repl_secret_val, text)
    return text


# ---------- helpers ----------
def work_dir() -> Path:
    base = os.environ.get("CODECRAFT_HOME") or str(Path(tempfile.gettempdir()) / "codecraft")
    p = Path(base)
    p.mkdir(parents=True, exist_ok=True)
    try:
        p.chmod(0o700)
    except OSError:
        pass
    (p / "raw").mkdir(exist_ok=True)
    return p


def prune(raw_dir: Path) -> None:
    files = sorted(raw_dir.glob("*.log"), key=lambda f: f.stat().st_mtime, reverse=True)
    now = time.time()
    for i, f in enumerate(files):
        try:
            if i >= KEEP_FILES or now - f.stat().st_mtime > KEEP_SECONDS:
                f.unlink()
        except OSError:
            pass


def squeeze(lines: list[str]) -> list[str]:
    out: list[str] = []
    for key, grp in itertools.groupby(ANSI.sub("", ln).rstrip() for ln in lines):
        n = len(list(grp))
        if key == "":
            out.append("")
        else:
            out.append(key + (f"  (x{n})" if n > 1 else ""))
    while out and out[0] == "":
        out.pop(0)
    while out and out[-1] == "":
        out.pop()
    return out


def cap(lines: list[str], head: int, tail: int) -> list[str]:
    if len(lines) <= head + tail:
        return lines
    return [*lines[:head], f"... {len(lines) - head - tail} lines omitted ...", *lines[-tail:]]


def fail_focus(lines: list[str], limit: int = 80, tail: int = 15) -> list[str]:
    keep: set[int] = set()
    for i, ln in enumerate(lines):
        if FAIL_HINT.search(ln):
            keep.update(j for j in (i - 1, i, i + 1) if 0 <= j < len(lines))
    keep.update(range(max(0, len(lines) - tail), len(lines)))
    idx = sorted(keep)
    if len(idx) > limit:
        idx = idx[: limit - tail] + idx[-tail:]
    out: list[str] = []
    prev = -1
    for i in idx:
        if prev != -1 and i != prev + 1:
            out.append("...")
        out.append(lines[i])
        prev = i
    return out


def generic(lines: list[str], code: int) -> tuple[list[str], str]:
    if len(lines) <= 60:
        return lines, "generic"
    if code == 0:
        return cap(lines, 20, 30), "generic"
    return fail_focus(lines), "generic"


# ---------- filters ----------
def f_pytest(lines: list[str], code: int):
    summ = None
    for ln in reversed(lines):
        if re.search(r"\b\d+ (passed|failed|error|errors|skipped)\b.*\bin [\d.]+s", ln) or "no tests ran" in ln:
            summ = ln.strip("= ").strip()
            break
    passed = int(m.group(1)) if summ and (m := re.search(r"(\d+) passed", summ)) else 0
    if code == 0:
        if summ and passed > 0:
            return [f"pytest: {summ}"], "pytest"
        return [f"WARNING: pytest exit 0 but no passed-test count ({summ or 'no summary'}). Treat as UNVERIFIED; read the raw log."], "pytest"
    out: list[str] = []
    try:
        start = next(i for i, ln in enumerate(lines) if re.match(r"^=+ FAILURES =+$", ln))
        end = next((i for i, ln in enumerate(lines) if i > start and re.match(r"^=+ (short test summary info|warnings summary|\d+ .*) =+$", ln)), len(lines))
        block: list[str] = []
        for ln in lines[start + 1:end] + ["___ END ___"]:
            if re.match(r"^_{3,} .+ _{3,}$", ln):
                out += cap(block, 25, 0) if len(block) > 25 else block
                block = [ln]
            else:
                block.append(ln)
    except StopIteration:
        pass
    try:
        s = next(i for i, ln in enumerate(lines) if "short test summary info" in ln)
        out += lines[s:]
    except StopIteration:
        pass
    return (out[:150] if out else fail_focus(lines)), "pytest"


def f_gotest(lines: list[str], code: int):
    ok = sum(1 for ln in lines if re.match(r"^ok\s", ln))
    nofiles = sum(1 for ln in lines if "[no test files]" in ln)
    if code == 0:
        if ok == 0:
            return [f"WARNING: go test exit 0 but 0 packages ran tests ({nofiles} without test files). Treat as UNVERIFIED."], "go-test"
        return [f"go test: {ok} packages ok, {nofiles} without test files"], "go-test"
    keep = [ln for ln in lines if re.match(r"^(--- FAIL|FAIL|panic:)", ln) or re.search(r"_test\.go:\d+", ln)]
    return [f"go test: {ok} packages ok", *keep[:100]], "go-test"


def f_cargo(lines: list[str], code: int):
    p = f = ig = 0
    for ln in lines:
        if m := re.search(r"test result: \w+\. (\d+) passed; (\d+) failed; (\d+) ignored", ln):
            p += int(m.group(1)); f += int(m.group(2)); ig += int(m.group(3))
    if code == 0:
        if p == 0:
            return ["WARNING: cargo test exit 0 but 0 tests passed. Treat as UNVERIFIED."], "cargo-test"
        return [f"cargo test: {p} passed, {f} failed, {ig} ignored"], "cargo-test"
    keep = [ln for ln in lines if re.search(r"FAILED|panicked|^failures:|^---- ", ln) or re.match(r"^\s+\S+::\S+", ln)]
    return [f"cargo test: {p} passed, {f} failed", *keep[:100]], "cargo-test"


def f_jstest(lines: list[str], code: int):
    summ = [
        ln.strip()
        for ln in lines
        if re.match(r"^\s*(Test Suites|Tests|Test Files):?\s", ln)
        or re.search(r"\b\d+\s+(?:passing|failing|pending)\b|\b\d+\s+passed\s*\(", ln)
    ]
    passed = max(
        (
            int(next(g for g in m.groups() if g is not None))
            for s in summ
            if (m := re.search(r"(\d+)\s+passed\b|(\d+)\s+passing\b", s))
        ),
        default=0,
    )
    if code == 0:
        if summ and passed > 0:
            return summ[-4:], "js-test"
        return ["WARNING: test command exit 0 but no passed-test count found. Treat as UNVERIFIED; read the raw log."], "js-test"
    out: list[str] = []
    block: list[str] = []
    n = 0
    for ln in lines:
        if ln.lstrip().startswith(("●", "FAIL", "✗", "×")) and "Console" not in ln:
            if block:
                out += block[:25]
            block, n = [ln], n + 1
        elif block and len(block) < 40:
            block.append(ln)
    out += block[:25]
    return [*(out[:120] or fail_focus(lines)), *summ], "js-test"


def f_diag(lines: list[str], code: int):
    by: "OrderedDict[str, list[str]]" = OrderedDict()
    rest: list[str] = []
    for ln in lines:
        m = DIAG_RE.match(ln)
        if m and re.search(r"(?i)error|warn|[A-Z]+\d{2,}|TS\d+", ln):
            by.setdefault(m.group("f"), []).append(ln[:200])
        elif re.search(r"(?i)\b(found \d+|problems?|\d+ errors?|success|clean)\b", ln):
            rest.append(ln)
    if not by:
        return None
    total = sum(len(v) for v in by.values())
    out = [f"{total} diagnostics in {len(by)} files"]
    for f, items in list(by.items())[:15]:
        out.append(f"{f}: {len(items)}")
        out += [f"  {x}" for x in items[:3]]
        if len(items) > 3:
            out.append(f"  ... +{len(items) - 3} more (see raw log)")
    if len(by) > 15:
        out.append(f"... +{len(by) - 15} more files")
    return out + rest[-3:], "diagnostics"


def f_gitstatus(lines: list[str], code: int):
    if not lines or not lines[0].startswith("##"):
        return None
    counts = Counter(ln[:2] for ln in lines[1:] if len(ln) > 3)
    out = [lines[0], "counts: " + (", ".join(f"{k.strip() or '-'}={v}" for k, v in sorted(counts.items())) or "clean")]
    out += lines[1:31]
    if len(lines) > 31:
        out.append(f"... +{len(lines) - 31} more paths")
    return out, "git-status"


def f_grep(lines: list[str], code: int):
    hits = [GREP_RE.match(ln) for ln in lines if ln.strip()]
    if len(hits) < 8 or sum(1 for h in hits if h) < 0.7 * len(hits):
        return None
    by: "OrderedDict[str, list[str]]" = OrderedDict()
    for h in hits:
        if h:
            by.setdefault(h.group("f"), []).append((f"L{h.group('l')}: " if h.group("l") else "") + h.group("t").strip()[:140])
    out = [f"{sum(len(v) for v in by.values())} matches in {len(by)} files"]
    for f, items in list(by.items())[:25]:
        out.append(f"{f} ({len(items)})")
        out += [f"  {x}" for x in items[:2]]
    if len(by) > 25:
        out.append(f"... +{len(by) - 25} more files (narrow the pattern)")
    return out, "grep"


COUNT_RUNNERS = [  # (name, argv matcher, count regex, summary-line regex)
    ("dotnet-test", lambda a: a[:2] == ["dotnet", "test"], r"Passed:\s*(\d+)", r"Passed!|Failed!|Total tests:"),
    ("maven", lambda a: a[0] in ("mvn", "./mvnw", "mvnw") and ("test" in a[1:] or "verify" in a[1:]), r"Tests run:\s*(\d+)", r"Tests run:|BUILD (SUCCESS|FAILURE)"),
    ("rspec", lambda a: "rspec" in a, r"(\d+) examples?,", r"\d+ examples?,"),
    ("phpunit", lambda a: "phpunit" in a[0] or "phpunit" in a, r"OK \((\d+) tests?|Tests:\s*(\d+)", r"^OK \(|^Tests:|FAILURES!"),
    ("mix-test", lambda a: a[:2] == ["mix", "test"], r"(\d+) tests?,", r"\d+ tests?,"),
    ("ctest", lambda a: a[0] == "ctest", r"tests passed, \d+ tests failed out of (\d+)", r"tests passed"),
    ("playwright", lambda a: "playwright" in a, r"(\d+) passed", r"\d+ (passed|failed|skipped)"),
    ("mocha", lambda a: "mocha" in a, r"(\d+) passing", r"\d+ (passing|failing|pending)"),
]


def _make_count_filter(name: str, count_pat: str, summary_pat: str):
    c_re = re.compile(count_pat)
    s_re = re.compile(summary_pat)

    def _fn(lines: list[str], code: int):
        if code != 0:
            return None
        counts: list[int] = []
        summ: list[str] = []
        for ln in lines:
            if s_re.search(ln):
                summ.append(ln.strip())
            for m in c_re.finditer(ln):
                for g in m.groups():
                    if g is not None:
                        counts.append(int(g))
        passed = max(counts, default=0)
        if passed > 0:
            return (summ[-4:] or [f"{name}: {passed} passed"]), name
        return [f"WARNING: {name} exit 0 but 0 tests passed. Treat as UNVERIFIED; read the raw log."], name

    return _fn


def pick(argv: list[str]):
    a = [Path(argv[0]).name, *argv[1:]]
    if a[0].startswith("python") and a[1:3] == ["-m", "pytest"]:
        a = ["pytest", *a[3:]]
    if a[0] in ("pytest", "py.test"):
        return f_pytest
    if a[:2] == ["go", "test"]:
        return f_gotest
    if a[:2] == ["cargo", "test"]:
        return f_cargo
    for rname, matcher, cpat, spat in COUNT_RUNNERS:
        if matcher(a):
            return _make_count_filter(rname, cpat, spat)
    if a[0] in ("jest", "vitest") or (a[0] in ("npx", "pnpm", "yarn", "npm") and any(x in a[1:4] for x in ("jest", "vitest", "test"))):
        return f_jstest
    if a[0] in ("tsc", "eslint", "ruff", "mypy", "flake8", "pylint"):
        return f_diag
    if a[:2] == ["git", "status"]:
        return f_gitstatus
    if a[0] in ("grep", "rg", "ag"):
        return f_grep
    return None


def compact(argv: list[str], text: str, code: int) -> tuple[str, str]:
    lines = squeeze(text.splitlines())
    fn = pick(argv)
    res = None
    if fn:
        try:
            res = fn(lines, code)
        except Exception:  # filter bugs must never hide output
            res = None
    if res is None:
        res = generic(lines, code)
    body, name = res
    return "\n".join(body) if body else "(no output)", name


# ---------- stats ----------
def gain(wd: Path) -> int:
    log = wd / "gain.jsonl"
    rows = []
    if log.is_file():
        for ln in log.read_text(errors="replace").splitlines():
            try:
                rows.append(json.loads(ln))
            except ValueError:
                pass
    if not rows:
        print("compact_run: no runs recorded yet.")
        return 0
    raw = sum(r["raw"] for r in rows); out = sum(r["out"] for r in rows)
    print(f"runs={len(rows)} raw={raw}B out={out}B saved={100 * (raw - out) / max(raw, 1):.0f}% (est. tokens saved ~{(raw - out) // 4}, bytes/4 estimate)")
    top = Counter()
    for r in rows:
        top[r["cmd"]] += r["raw"] - r["out"]
    for cmd, saved in top.most_common(5):
        print(f"  {cmd}: {saved}B saved")
    return 0


# ---------- main ----------
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", action="store_true", help="print raw output (still logged)")
    ap.add_argument("--timeout", type=float, default=None)
    ap.add_argument("--cwd", default=None)
    ap.add_argument("--max-bytes", type=int, default=5_000_000, help="cap captured output bytes in memory (0 = unlimited)")
    ap.add_argument("--gain", action="store_true", help="show recorded savings")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    args = ap.parse_args()
    wd = work_dir()
    if args.gain:
        return gain(wd)
    cmd = args.cmd[1:] if args.cmd[:1] == ["--"] else args.cmd
    if not cmd:
        ap.error("no command given (use: compact_run.py -- CMD ARGS)")
    run_cmd = ["git", "status", "-sb"] if cmd == ["git", "status"] else list(cmd)
    resolved = shutil.which(run_cmd[0])
    if resolved:
        run_cmd[0] = resolved
    t0 = time.time()
    try:
        if args.max_bytes and args.max_bytes > 0:
            proc = subprocess.Popen(
                run_cmd,
                cwd=args.cwd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            assert proc.stdout is not None
            chunks: list[bytes] = []
            truncated = False

            def _drain() -> None:
                nonlocal truncated
                total = 0
                assert proc.stdout is not None
                while True:
                    chunk = proc.stdout.read(65536)
                    if not chunk:
                        break
                    if total < args.max_bytes:
                        keep = chunk[: args.max_bytes - total]
                        chunks.append(keep)
                        total += len(keep)
                        if len(keep) < len(chunk):
                            truncated = True
                    else:
                        truncated = True

            reader = threading.Thread(target=_drain, daemon=True)
            reader.start()
            try:
                code = proc.wait(timeout=args.timeout)
            except subprocess.TimeoutExpired as exc:
                proc.kill()
                proc.wait()
                reader.join(timeout=0.5)
                raise subprocess.TimeoutExpired(run_cmd, args.timeout, output=b"".join(chunks)) from exc
            reader.join(timeout=1.0)
            raw = b"".join(chunks).decode("utf-8", "replace")
            if truncated:
                raw += f"\n[output truncated at --max-bytes={args.max_bytes}]"
        else:
            res = subprocess.run(run_cmd, cwd=args.cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, timeout=args.timeout)
            code, raw = res.returncode, res.stdout.decode("utf-8", "replace")
    except FileNotFoundError:
        print(f"compact_run: command not found: {cmd[0]}", file=sys.stderr)
        return 127
    except subprocess.TimeoutExpired as e:
        code, raw = 124, (e.stdout or b"").decode("utf-8", "replace") + f"\n[timed out after {args.timeout}s]"
    if code < 0:
        code = 128 - code
    raw = redact_secrets(raw)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    log = wd / "raw" / f"{stamp}-{os.getpid()}-{hashlib.sha1(' '.join(cmd).encode()).hexdigest()[:6]}.log"
    try:
        fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(raw)
        prune(wd / "raw")
    except OSError:
        log = None
    name = "raw"
    shown = raw
    if not args.raw:
        try:
            body, name = compact(cmd, raw, code)
            footer_len = 120
            if body.startswith("WARNING:"):
                # a warning is never dropped, even when it is longer than the raw output
                shown = body + ("\n" + raw.rstrip() if len(raw) <= 2000 else "")
            elif len(body) + footer_len < len(raw):
                shown = body
            else:
                name = "raw(no-gain)"
        except Exception:
            name = "raw(filter-error)"
    sys.stdout.write(shown if shown.endswith("\n") or not shown else shown + "\n")
    print(f"[compact exit={code} filter={name} bytes {len(raw)}->{len(shown)} at {time.strftime('%H:%M:%S')}"
          + (f" raw_log={log}" if log else "") + "]")
    try:
        with (wd / "gain.jsonl").open("a", encoding="utf-8") as g:
            g.write(json.dumps({"ts": int(t0), "cmd": " ".join(cmd[:2])[:60], "filter": name, "raw": len(raw), "out": len(shown), "exit": code}) + "\n")
    except OSError:
        pass
    return code


if __name__ == "__main__":
    sys.exit(main())
