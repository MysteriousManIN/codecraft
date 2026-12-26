#!/usr/bin/env python3
"""Detect project toolchain markers and print suggested build/test/lint/type checks."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SKIP_DIRS = {"node_modules", ".git", "vendor", "dist", "build", ".venv", "target", "__pycache__"}
WRAP_KINDS = {"build", "test", "lint", "types"}
_COMPACT_PATH = Path(__file__).resolve().parent / "compact_run.py"
_QUOTED_COMPACT = f'"{_COMPACT_PATH}"' if " " in str(_COMPACT_PATH) else str(_COMPACT_PATH)
WRAP_PREFIX = f"python {_QUOTED_COMPACT} -- "
SHELL_OP_RE = re.compile(r"(?:&&|\|\||[;|><`]|\$\()")


def _make_targets(makefile: Path) -> set[str]:
    try:
        text = makefile.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return set()
    return set(re.findall(r"^([A-Za-z0-9_.-]+)\s*:(?!=)", text, re.M))


def _workflow_runs(root: Path) -> list[str]:
    wf_dir = root / ".github" / "workflows"
    if not wf_dir.is_dir():
        return []
    runs: list[str] = []
    for wf in sorted(wf_dir.glob("*.y*ml")):
        try:
            text = wf.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for match in re.finditer(r"^\s*(?:-\s*)?run:\s*(.+)$", text, re.M):
            cmd = match.group(1).strip().strip("'\"")
            if cmd and not cmd.startswith("|") and not cmd.startswith(">"):
                runs.append(cmd)
    return runs


def detect(root: Path, depth: int = 3) -> list[dict[str, object]]:
    out: list[dict[str, object]] = []

    def walk(directory: Path, level: int) -> None:
        try:
            entries = list(directory.iterdir())
        except OSError:
            return
        names = {c.name for c in entries if c.is_file()}
        cmds: dict[str, str] = {}

        if "package.json" in names:
            pm = "pnpm" if "pnpm-lock.yaml" in names else "yarn" if "yarn.lock" in names else "npm"
            try:
                scripts = json.loads((directory / "package.json").read_text(encoding="utf-8")).get("scripts", {})
                if not isinstance(scripts, dict):
                    scripts = {}
            except (OSError, ValueError):
                scripts = {}
            for kind, opts in (
                ("build", ("build",)),
                ("test", ("test",)),
                ("lint", ("lint",)),
                ("types", ("typecheck", "type-check", "tsc")),
            ):
                for name in opts:
                    if name in scripts:
                        cmds[kind] = f"{pm} test" if name == "test" else f"{pm} run {name}"
                        break

        if "go.mod" in names:
            cmds.update(build="go build ./...", test="go test ./...", lint="go vet ./...")
        if "Cargo.toml" in names:
            cmds.update(build="cargo build", test="cargo test", lint="cargo clippy")
        if "pom.xml" in names:
            cmds.update(build="mvn -q package", test="mvn test", lint="mvn checkstyle:check")
        if "build.gradle" in names or "build.gradle.kts" in names:
            cmds.update(build="./gradlew build", test="./gradlew test", lint="./gradlew check")
        if any(n.endswith((".csproj", ".sln")) for n in names):
            cmds.update(build="dotnet build", test="dotnet test")
        if "Gemfile" in names:
            cmds.setdefault("test", "bundle exec rspec")
        if "composer.json" in names:
            try:
                comp_scripts = json.loads((directory / "composer.json").read_text(encoding="utf-8")).get("scripts", {})
            except (OSError, ValueError):
                comp_scripts = {}
            cmds["test"] = "composer test" if isinstance(comp_scripts, dict) and "test" in comp_scripts else "vendor/bin/phpunit"
        if "mix.exs" in names:
            cmds.update(build="mix compile", test="mix test")
        if "Package.swift" in names:
            cmds.update(build="swift build", test="swift test")
        if "CMakeLists.txt" in names:
            cmds.update(build="cmake --build build", test="ctest --test-dir build")
        if "pubspec.yaml" in names:
            try:
                pub_text = (directory / "pubspec.yaml").read_text(encoding="utf-8", errors="replace")
            except OSError:
                pub_text = ""
            cmds["test"] = "flutter test" if "flutter:" in pub_text else "dart test"
        if "deno.json" in names or "deno.jsonc" in names:
            cmds.update(test="deno test", lint="deno lint", types="deno check .")
        if "build.sbt" in names:
            cmds.update(build="sbt compile", test="sbt test")

        if "pyproject.toml" in names:
            try:
                py_text = (directory / "pyproject.toml").read_text(encoding="utf-8", errors="replace")
            except OSError:
                py_text = ""
            cmds.setdefault("test", "pytest")
            if "[tool.ruff" in py_text:
                cmds["lint"] = "ruff check ."
            if "[tool.mypy" in py_text:
                cmds["types"] = "mypy ."

        if "Makefile" in names:
            mt = _make_targets(directory / "Makefile")
            for kind in ("build", "test", "lint"):
                if kind in mt:
                    cmds[kind] = f"make {kind}"

        if cmds:
            rel = str(directory.relative_to(root)).replace("\\", "/")
            out.append({"dir": "." if rel == "." else rel, "cmds": cmds})

        if level < depth:
            for sub in sorted(entries, key=lambda p: p.name):
                if sub.is_dir() and sub.name not in SKIP_DIRS and not sub.name.startswith("."):
                    walk(sub, level + 1)

    walk(root, 0)
    ci_runs = _workflow_runs(root)
    if ci_runs:
        out.append(
            {
                "dir": ".github/workflows",
                "trust": "untrusted, review before running",
                "cmds": {"ci": f"[untrusted, review before running] {' ; '.join(ci_runs[:5])}"},
            }
        )
    return out


def wrap_commands(results: list[dict[str, object]]) -> list[dict[str, object]]:
    """Prefix eligible build/test/lint/types commands with compact_run.py."""
    wrapped: list[dict[str, object]] = []
    for item in results:
        cmds = item["cmds"]
        assert isinstance(cmds, dict)
        is_untrusted = "trust" in item
        new_cmds: dict[str, str] = {}
        for kind, cmd in cmds.items():
            if not is_untrusted and kind in WRAP_KINDS and not SHELL_OP_RE.search(cmd) and not cmd.startswith(WRAP_PREFIX):
                new_cmds[kind] = f"{WRAP_PREFIX}{cmd}"
            else:
                new_cmds[kind] = cmd
        entry: dict[str, object] = {"dir": item["dir"], "cmds": new_cmds}
        if "trust" in item:
            entry["trust"] = item["trust"]
        wrapped.append(entry)
    return wrapped


def main() -> int:
    parser = argparse.ArgumentParser(description="Detect build/test/lint/type commands for a repo.")
    parser.add_argument("--path", default=".", help="Repository path (default: .)")
    parser.add_argument("--depth", type=int, default=3, help="Max directory depth to walk (default: 3)")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    parser.add_argument("--wrap", action="store_true", help="Wrap build/test/lint/types commands with compact_run.py")
    args = parser.parse_args()

    repo = Path(args.path).resolve()
    results = detect(repo, depth=args.depth)
    if args.wrap:
        results = wrap_commands(results)
    if args.json:
        print(json.dumps(results, indent=2))
        return 0

    if not results:
        print("No standard toolchain markers found; inspect README, Makefile, or CI workflows.")
        return 0

    for item in results:
        print(f"[{item['dir']}]")
        cmds = item["cmds"]
        assert isinstance(cmds, dict)
        for k, v in cmds.items():
            print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
