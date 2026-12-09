#!/usr/bin/env python3
"""Detect project toolchain markers and print suggested build/test/lint/type checks."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SKIP_DIRS = {"node_modules", ".git", "vendor", "dist", "build", ".venv", "target", "__pycache__"}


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
        if any(n.endswith(".csproj") for n in names):
            cmds.update(build="dotnet build", test="dotnet test")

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
        out.append({"dir": ".github/workflows", "cmds": {"ci": " ; ".join(ci_runs[:5])}})
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Detect build/test/lint/type commands for a repo.")
    parser.add_argument("--path", default=".", help="Repository path (default: .)")
    parser.add_argument("--depth", type=int, default=3, help="Max directory depth to walk (default: 3)")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    args = parser.parse_args()

    repo = Path(args.path).resolve()
    results = detect(repo, depth=args.depth)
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
