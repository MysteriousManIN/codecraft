#!/usr/bin/env python3
"""Unit and integration tests for scripts/verify_gate.py."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import verify_gate as vg  # noqa: E402


def _git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )


def _init_repo(tmp: Path) -> Path:
    _git(["init", "-b", "main"], tmp)
    _git(["config", "user.name", "Test User"], tmp)
    _git(["config", "user.email", "test@example.com"], tmp)
    app = tmp / "app.py"
    app.write_text("print('hello')\n", encoding="utf-8")
    _git(["add", "app.py"], tmp)
    _git(["commit", "-m", "initial"], tmp)
    return tmp


class ScanAddedLinesTests(unittest.TestCase):
    def test_detects_blocking_secrets(self) -> None:
        diff = "\n".join(
            [
                "+++ b/secrets.py",
                '+aws = "AKIA1234567890ABCDEF"',
                '+ant = "sk-ant-api03-abcdef1234567890abcdef"',
                '+gcp = "AIzaSyD-1234567890abcdef1234567890abcde"',
                '+slk = "xoxb-1234567890-1234567890-abcdef"',
                '+gh  = "ghp_1234567890abcdefghij1234567890"',
                "+-----BEGIN PRIVATE KEY-----",
                '+db  = "postgresql://admin:supersecret@db.internal:5432/app"',
                '+jwt_secret = "not-from-env-secret"',
            ]
        )
        secrets, debugs, warnings = vg.scan_added_lines(diff)
        self.assertEqual(len(secrets), 8, secrets)
        self.assertEqual(debugs, [])
        self.assertEqual(warnings, [])

    def test_detects_warnings_separately_and_allows_safe_yaml(self) -> None:
        fake_jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6y"
        diff = "\n".join(
            [
                "+++ b/app.py",
                "+console.log('debug')",
                "+pdb.set_trace()",
                f'+TOKEN = "{fake_jwt}"',
                "+requests.get('https://example.com', verify=False)",
                "+pickle.loads(raw)",
                "+yaml.load(raw)",
                "+yaml.load(raw, Loader=yaml.SafeLoader)",
                "+subprocess.run(['echo', 'hi'], shell=True)",
                "+alg = 'none'",
            ]
        )
        secrets, debugs, warnings = vg.scan_added_lines(diff)
        self.assertEqual(secrets, [])
        self.assertEqual(len(debugs), 2, debugs)
        self.assertEqual(len(warnings), 6, warnings)

    def test_ignores_removed_and_context_lines(self) -> None:
        diff = "\n".join(
            [
                "+++ b/app.py",
                '-api_key = "old-hardcoded-secret"',
                ' secret = "context-line-unchanged"',
                "+x = 1",
            ]
        )
        secrets, debugs, warnings = vg.scan_added_lines(diff)
        self.assertEqual((secrets, debugs, warnings), ([], [], []))


class FreshnessAndRenameTests(unittest.TestCase):
    def test_content_hash_freshness_ignores_touch_and_catches_edits(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            app = repo / "app.py"

            ok, msgs = vg.check_freshness(repo)
            self.assertFalse(ok)
            self.assertIn("No verification snapshot", msgs[0])

            app.write_text("print('v2')\n", encoding="utf-8")
            vg.mark_verified(repo)

            ok, msgs = vg.check_freshness(repo)
            self.assertTrue(ok, msgs)

            # Touching mtime without changing bytes must NOT cause false stale.
            stat = app.stat()
            os.utime(app, (stat.st_atime + 60, stat.st_mtime + 60))
            ok, msgs = vg.check_freshness(repo)
            self.assertTrue(ok, msgs)

            # Changing content MUST trigger stale.
            app.write_text("print('v3')\n", encoding="utf-8")
            ok, msgs = vg.check_freshness(repo)
            self.assertFalse(ok)
            self.assertTrue(any("app.py" in m for m in msgs), msgs)

    def test_handles_git_rename_and_untracked_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            _git(["mv", "app.py", "main app.py"], repo)
            vg.mark_verified(repo)

            ok, msgs = vg.check_freshness(repo)
            self.assertTrue(ok, msgs)

            # New untracked file after mark_verified must trigger stale.
            (repo / "extra.py").write_text("x = 1\n", encoding="utf-8")
            ok, msgs = vg.check_freshness(repo)
            self.assertFalse(ok)
            self.assertTrue(any("extra.py" in m for m in msgs), msgs)


class CliSeverityTests(unittest.TestCase):
    def test_strict_allows_warnings_but_blocks_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "app.py").write_text("console.log('hi')\n", encoding="utf-8")
            _git(["add", "app.py"], repo)

            strict_res = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "verify_gate.py"), "--path", str(repo), "--strict"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(strict_res.returncode, 0, strict_res.stdout + strict_res.stderr)

            warn_strict_res = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "verify_gate.py"), "--path", str(repo), "--warn-strict"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(warn_strict_res.returncode, 1, warn_strict_res.stdout)

            (repo / "app.py").write_text('api_key = "sk-ant-api03-abcdef1234567890abcdef"\n', encoding="utf-8")
            _git(["add", "app.py"], repo)
            secret_res = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "verify_gate.py"), "--path", str(repo), "--strict"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(secret_res.returncode, 1, secret_res.stdout)


if __name__ == "__main__":
    unittest.main()
