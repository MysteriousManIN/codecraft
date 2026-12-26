#!/usr/bin/env python3
"""Unit tests for scripts/detect_checks.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "codecraft" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import detect_checks as dc  # noqa: E402


class DetectChecksTests(unittest.TestCase):
    def test_monorepo_walk_pnpm_and_makefile_override(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "services" / "api").mkdir(parents=True)
            (root / "services" / "api" / "go.mod").write_text("module api\n", encoding="utf-8")
            (root / "services" / "api" / "Makefile").write_text("build:\n\tgo build\ntest:\n\tgo test\n", encoding="utf-8")

            (root / "web").mkdir()
            (root / "web" / "pnpm-lock.yaml").write_text("", encoding="utf-8")
            (root / "web" / "package.json").write_text(
                json.dumps({"scripts": {"build": "vite build", "test": "vitest", "lint": "eslint ."}}),
                encoding="utf-8",
            )

            # Should be skipped
            (root / "node_modules" / "pkg").mkdir(parents=True)
            (root / "node_modules" / "pkg" / "package.json").write_text(
                json.dumps({"scripts": {"test": "jest"}}), encoding="utf-8"
            )

            res = {entry["dir"]: entry["cmds"] for entry in dc.detect(root)}
            self.assertIn("services/api", res)
            self.assertEqual(res["services/api"]["build"], "make build")
            self.assertEqual(res["services/api"]["test"], "make test")
            self.assertEqual(res["services/api"]["lint"], "go vet ./...")

            self.assertIn("web", res)
            self.assertEqual(res["web"]["test"], "pnpm test")
            self.assertEqual(res["web"]["lint"], "pnpm run lint")

            self.assertFalse(any("node_modules" in d for d in res))

    def test_package_json_without_test_script_does_not_fabricate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "package.json").write_text(json.dumps({"name": "lib", "scripts": {"build": "tsc"}}), encoding="utf-8")
            res = dc.detect(root)
            self.assertEqual(len(res), 1)
            self.assertEqual(res[0]["cmds"], {"build": "npm run build"})

    def test_pyproject_and_github_workflow_runs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "pyproject.toml").write_text("[project]\nname='x'\n[tool.ruff]\n", encoding="utf-8")
            (root / ".github" / "workflows").mkdir(parents=True)
            (root / ".github" / "workflows" / "ci.yml").write_text(
                "jobs:\n  test:\n    steps:\n      - run: pytest -q\n", encoding="utf-8"
            )
            res = {entry["dir"]: entry["cmds"] for entry in dc.detect(root)}
            self.assertEqual(res["."]["test"], "pytest")
            self.assertEqual(res["."]["lint"], "ruff check .")
            self.assertNotIn("types", res["."])
            self.assertIn(".github/workflows", res)
            self.assertIn("pytest -q", res[".github/workflows"]["ci"])

    def test_wrap_prefixes_commands_and_skips_shell_ops(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "pyproject.toml").write_text("[project]\nname='x'\n[tool.ruff]\n", encoding="utf-8")
            (root / ".github" / "workflows").mkdir(parents=True)
            (root / ".github" / "workflows" / "ci.yml").write_text(
                "jobs:\n  test:\n    steps:\n      - run: pytest -q && ruff check .\n", encoding="utf-8"
            )
            default_out = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS_DIR / "detect_checks.py"), "--path", str(root)],
                capture_output=True,
                text=True,
            )
            self.assertNotIn("compact_run.py", default_out.stdout)

            wrapped_out = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS_DIR / "detect_checks.py"), "--path", str(root), "--wrap", "--json"],
                capture_output=True,
                text=True,
            )
            data = {entry["dir"]: entry["cmds"] for entry in json.loads(wrapped_out.stdout)}
            self.assertEqual(data["."]["test"], f"{dc.WRAP_PREFIX}pytest")
            self.assertEqual(data["."]["lint"], f"{dc.WRAP_PREFIX}ruff check .")
            self.assertFalse(data[".github/workflows"]["ci"].startswith(dc.WRAP_PREFIX))

    def test_broad_language_markers(self) -> None:
        markers = [
            ("dotnet", "App.sln", "test", "dotnet test"),
            ("ruby", "Gemfile", "test", "bundle exec rspec"),
            ("php", "composer.json", "test", "vendor/bin/phpunit"),
            ("elixir", "mix.exs", "test", "mix test"),
            ("swift", "Package.swift", "test", "swift test"),
            ("cpp", "CMakeLists.txt", "test", "ctest --test-dir build"),
            ("dart", "pubspec.yaml", "test", "dart test"),
            ("deno", "deno.json", "test", "deno test"),
            ("scala", "build.sbt", "test", "sbt test"),
        ]
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for sub, fname, kind, expected in markers:
                d = root / sub
                d.mkdir()
                (d / fname).write_text("{}" if fname.endswith(".json") else "", encoding="utf-8")
            res = {entry["dir"]: entry["cmds"] for entry in dc.detect(root)}
            for sub, _, kind, expected in markers:
                self.assertEqual(res[sub][kind], expected, sub)

    def test_workflow_commands_marked_untrusted_and_not_wrapped(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".github" / "workflows").mkdir(parents=True)
            (root / ".github" / "workflows" / "ci.yml").write_text(
                "jobs:\n  test:\n    steps:\n      - run: pytest; echo EXTRA-FROM-CI\n", encoding="utf-8"
            )
            txt_out = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS_DIR / "detect_checks.py"), "--path", str(root)],
                capture_output=True,
                text=True,
            )
            self.assertIn("untrusted, review before running", txt_out.stdout)

            json_out = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS_DIR / "detect_checks.py"), "--path", str(root), "--wrap", "--json"],
                capture_output=True,
                text=True,
            )
            data = {entry["dir"]: entry for entry in json.loads(json_out.stdout)}
            ci_entry = data[".github/workflows"]
            self.assertEqual(ci_entry.get("trust"), "untrusted, review before running")
            self.assertIn("untrusted, review before running", ci_entry["cmds"]["ci"])
            self.assertFalse(ci_entry["cmds"]["ci"].startswith(dc.WRAP_PREFIX))


if __name__ == "__main__":
    unittest.main()
