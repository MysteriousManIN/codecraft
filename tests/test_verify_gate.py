#!/usr/bin/env python3
"""Unit and integration tests for scripts/verify_gate.py."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import verify_gate as vg  # noqa: E402


def _git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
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


def _run_gate(
    args: list[str], stdin_data: str | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "verify_gate.py"), *args],
        input=stdin_data,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


class ScanAddedLinesTests(unittest.TestCase):
    def test_detects_blocking_secrets(self) -> None:
        diff = "\n".join(
            [
                "+++ b/secrets.py",
                '+aws = "AKIA1234567890ABCDEF"',
                '+ant = "sk-ant-api03-abcdef1234567890abcdef"',
                '+strp = "' + "sk_live_" + '1234567890abcdefghij1234"',
                '+gcp = "AIzaSyD-1234567890abcdef1234567890abcde"',
                '+slk = "xoxb-1234567890-1234567890-abcdef"',
                '+gh  = "ghp_1234567890abcdefghij1234567890"',
                '+npm = "' + "npm_" + '1234567890abcdefghij1234567890abcdef"',
                '+sg  = "' + "SG." + 'abcdefghijklmnop.1234567890abcdef"',
                "+-----BEGIN PRIVATE KEY-----",
                '+db  = "postgresql://admin:supersecret@db.internal:5432/app"',
                '+jwt_secret = "not-from-env-secret"',
            ]
        )
        secrets, debugs, warnings = vg.scan_added_lines(diff)
        self.assertEqual(len(secrets), 11, secrets)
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

    def test_per_language_and_path_aware_rules(self) -> None:
        diff = "\n".join(
            [
                "+++ b/main.go",
                '+fmt.Println("hi")',
                "+InsecureSkipVerify: true",
                "+++ b/lib.rs",
                "+dbg!(x);",
                "+val.unwrap();",
                "+++ b/scripts/cli.js",
                "+console.log('ok in scripts');",
                "+++ b/.env.production",
                "+FOO=bar",
                "+++ b/.env.example",
                "+FOO=changeme",
            ]
        )
        secrets, debugs, warnings = vg.scan_added_lines(diff)
        self.assertEqual(len(secrets), 1, secrets)
        self.assertIn(".env.production", secrets[0])
        self.assertEqual(len(debugs), 2, debugs)  # fmt.Println + dbg!, NOT scripts/cli.js console.log
        self.assertEqual(len(warnings), 2, warnings)  # InsecureSkipVerify + unwrap()

    def test_inline_ignore_and_ignore_globs_and_baseline(self) -> None:
        line = '+api_key = "sk-ant-api03-abcdef1234567890abcdef"'
        diff = "\n".join(
            [
                "+++ b/src/app.py",
                '+aws = "AKIA1234567890ABCDEF"  # codecraft:ignore',
                line,
                "+++ b/tests/fixtures/sample.py",
                '+aws2 = "AKIA1234567890ABCDEF"',
            ]
        )
        baseline = {("src/app.py", "API Key (sk-*)", vg._line_hash(line[1:]))}
        secrets, debugs, warnings = vg.scan_added_lines(
            diff, ignore_globs=["tests/fixtures/**"], baseline=baseline
        )
        self.assertEqual((secrets, debugs, warnings), ([], [], []))


class FreshnessAndWorktreeTests(unittest.TestCase):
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

            stat = app.stat()
            os.utime(app, (stat.st_atime + 60, stat.st_mtime + 60))
            ok, msgs = vg.check_freshness(repo)
            self.assertTrue(ok, msgs)

            app.write_text("print('v3')\n", encoding="utf-8")
            ok, msgs = vg.check_freshness(repo)
            self.assertFalse(ok)
            self.assertTrue(any("app.py" in m for m in msgs), msgs)

    def test_fresh_after_commit_with_unchanged_content(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            app = repo / "app.py"
            app.write_text("print('v2')\n", encoding="utf-8")
            vg.mark_verified(repo)

            _git(["add", "app.py"], repo)
            _git(["commit", "-m", "v2"], repo)

            ok, msgs = vg.check_freshness(repo)
            self.assertTrue(ok, msgs)

    def test_handles_git_rename_and_untracked_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            _git(["mv", "app.py", "main app.py"], repo)
            vg.mark_verified(repo)

            ok, msgs = vg.check_freshness(repo)
            self.assertTrue(ok, msgs)

            (repo / "extra.py").write_text("x = 1\n", encoding="utf-8")
            ok, msgs = vg.check_freshness(repo)
            self.assertFalse(ok)
            self.assertTrue(any("extra.py" in m for m in msgs), msgs)

    def test_worktree_marker_not_self_flagged(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            main_dir = base / "main-repo"
            main_dir.mkdir()
            repo = _init_repo(main_dir)
            wt = base / "wt-feature"
            _git(["worktree", "add", "-b", "feature", str(wt)], repo)

            mfile = vg.mark_verified(wt)
            self.assertFalse(mfile.parent == wt)
            res = _run_gate(["--path", str(wt), "--check-fresh"])
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_corrupt_marker_does_not_crash(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            mfile = vg.marker_path(repo)
            mfile.write_text("{corrupt json", encoding="utf-8")

            ok, msgs = vg.check_freshness(repo)
            self.assertFalse(ok)
            self.assertTrue(any("Corrupt" in m for m in msgs), msgs)


class CliGateTests(unittest.TestCase):
    def test_default_strict_blocks_secrets_and_report_only_passes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "app.py").write_text("console.log('hi')\n", encoding="utf-8")
            _git(["add", "app.py"], repo)

            default_res = _run_gate(["--path", str(repo)])
            self.assertEqual(default_res.returncode, 0, default_res.stdout + default_res.stderr)

            warn_strict_res = _run_gate(["--path", str(repo), "--warn-strict"])
            self.assertEqual(warn_strict_res.returncode, 1, warn_strict_res.stdout)

            (repo / "app.py").write_text('api_key = "sk-ant-api03-abcdef1234567890abcdef"\n', encoding="utf-8")
            _git(["add", "app.py"], repo)
            secret_res = _run_gate(["--path", str(repo)])
            self.assertEqual(secret_res.returncode, 1, secret_res.stdout)

            report_res = _run_gate(["--path", str(repo), "--report-only"])
            self.assertEqual(report_res.returncode, 0, report_res.stdout)

    def test_untracked_file_secret_is_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "new_secret.py").write_text('KEY = "AKIA1234567890ABCDEF"\n', encoding="utf-8")

            res = _run_gate(["--path", str(repo)])
            self.assertEqual(res.returncode, 1, res.stdout)
            self.assertIn("new_secret.py", res.stdout)

    def test_base_ref_catches_committed_secret_on_clean_tree(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            _git(["checkout", "-b", "feat"], repo)
            (repo / "app.py").write_text('KEY = "AKIA1234567890ABCDEF"\n', encoding="utf-8")
            _git(["add", "app.py"], repo)
            _git(["commit", "-m", "commit secret"], repo)

            res = _run_gate(["--path", str(repo), "--base", "main"])
            self.assertEqual(res.returncode, 1, res.stdout)
            self.assertIn("AWS Access Key", res.stdout)

    def test_noprefix_and_space_filename_parsed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            _git(["config", "diff.noprefix", "true"], repo)
            (repo / "my file.py").write_text('KEY = "AKIA1234567890ABCDEF"\n', encoding="utf-8")
            _git(["add", "my file.py"], repo)

            res = _run_gate(["--path", str(repo)])
            self.assertEqual(res.returncode, 1, res.stdout)
            self.assertIn("my file.py", res.stdout)
            self.assertNotIn("<unknown>", res.stdout)

    def test_non_git_dir_returns_2_unless_report_only(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            res = _run_gate(["--path", td])
            self.assertEqual(res.returncode, 2, res.stderr)

            rep = _run_gate(["--path", td, "--report-only"])
            self.assertEqual(rep.returncode, 0, rep.stderr)

    def test_allowed_paths_enforces_scope(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "app.py").write_text("print('edited')\n", encoding="utf-8")

            bad = _run_gate(["--path", str(repo), "--allowed-paths", "src/**"])
            self.assertEqual(bad.returncode, 1, bad.stdout)
            self.assertIn("Out-of-scope", bad.stdout)

            good = _run_gate(["--path", str(repo), "--allowed-paths", "app.py"])
            self.assertEqual(good.returncode, 0, good.stdout)

    def test_hook_mode_exits_2_on_block_and_0_on_stop_hook_active(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "leak.py").write_text('KEY = "AKIA1234567890ABCDEF"\n', encoding="utf-8")

            blocked = _run_gate(
                ["--path", str(repo), "--hook-mode"],
                stdin_data=json.dumps({"stop_hook_active": False}),
            )
            self.assertEqual(blocked.returncode, 2, blocked.stderr)
            self.assertIn("BLOCKING GATE FINDINGS", blocked.stderr)

            loop_guard = _run_gate(
                ["--path", str(repo), "--hook-mode"],
                stdin_data=json.dumps({"stop_hook_active": True}),
            )
            self.assertEqual(loop_guard.returncode, 0, loop_guard.stderr)

    def test_hook_mode_check_fresh_allows_clean_tree_and_handles_invalid_stdin(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            for payload in ("{}", "", "{bad json"):
                r = _run_gate(["--path", str(repo), "--hook-mode", "--check-fresh"], stdin_data=payload)
                self.assertEqual(r.returncode, 0, r.stderr)

    def test_mark_start_ignores_preexisting_dirty_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "user_wip.py").write_text('KEY = "AKIA1234567890ABCDEF"\n', encoding="utf-8")
            self.assertEqual(_run_gate(["--path", str(repo), "--mark-start"]).returncode, 0)

            (repo / "src").mkdir()
            (repo / "src" / "ok.py").write_text("x = 1\n", encoding="utf-8")
            res = _run_gate(["--path", str(repo), "--allowed-paths", "src/**"])
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            (repo / "outside.py").write_text("y = 2\n", encoding="utf-8")
            bad = _run_gate(["--path", str(repo), "--allowed-paths", "src/**"])
            self.assertEqual(bad.returncode, 1, bad.stdout)

    def test_readme_secret_blocks_without_ignore_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "README.md").write_text('AKIA1234567890ABCDEF\n', encoding="utf-8")
            res = _run_gate(["--path", str(repo)])
            self.assertEqual(res.returncode, 1, res.stdout)
            self.assertIn("README.md", res.stdout)

    def test_base_mode_enforces_allowed_paths(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            _git(["checkout", "-b", "feat"], repo)
            (repo / "outside.py").write_text("x = 1\n", encoding="utf-8")
            _git(["add", "outside.py"], repo)
            _git(["commit", "-m", "outside"], repo)

            res = _run_gate(["--path", str(repo), "--base", "main", "--allowed-paths", "src/**"])
            self.assertEqual(res.returncode, 1, res.stdout)
            self.assertIn("Out-of-scope", res.stdout)

    def test_write_baseline_suppresses_existing_but_blocks_new(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "app.py").write_text('KEY = "AKIA1234567890ABCDEF"\n', encoding="utf-8")
            self.assertEqual(_run_gate(["--path", str(repo), "--write-baseline"]).returncode, 0)
            self.assertEqual(_run_gate(["--path", str(repo)]).returncode, 0)

            (repo / "new.py").write_text('KEY2 = "AKIA1234567890ABCDEF"\n', encoding="utf-8")
            self.assertEqual(_run_gate(["--path", str(repo)]).returncode, 1)

    def test_false_positive_guards_and_entropy_and_filenames(self) -> None:
        diff = "\n".join(
            [
                "+++ b/app.py",
                '+msg1 = f"Failed to update {name}"',
                '+msg2 = f"Please select {n} items"',
                "+m = regex.exec(t)",
                "+r = self.exec(q)",
                '+low = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"',
                '+high = "aB3dE5fG7hJ9kL1mN3pQ5rS7tU9vW1xY3zA5"',
                "+++ b/ca.pem",
                "+cert",
                "+++ b/.env",
                "+X=1",
                "+++ b/.env.example",
                "+X=example",
            ]
        )
        secrets, debugs, warnings = vg.scan_added_lines(diff)
        self.assertEqual(len(secrets), 1, secrets)
        self.assertIn(".env", secrets[0])
        self.assertEqual(debugs, [])
        self.assertEqual(len(warnings), 2, warnings)  # high-entropy + ca.pem

        bad_diff = "\n".join(
            [
                "+++ b/bad.py",
                '+q1 = f"SELECT * FROM users WHERE id={uid}"',
                '+q2 = "DELETE FROM t WHERE id=" + x',
                "+eval(x)",
            ]
        )
        _, _, bad_warns = vg.scan_added_lines(bad_diff)
        self.assertEqual(len(bad_warns), 3, bad_warns)

    def test_unborn_head_invalid_base_and_binary_oversized_untracked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _git(["init", "-b", "main"], repo)
            _git(["config", "user.name", "Test User"], repo)
            _git(["config", "user.email", "test@example.com"], repo)
            (repo / "staged.py").write_text('KEY = "AKIA1234567890ABCDEF"\n', encoding="utf-8")
            _git(["add", "staged.py"], repo)
            self.assertEqual(_run_gate(["--path", str(repo)]).returncode, 1)

            _git(["commit", "-m", "init"], repo)
            self.assertEqual(_run_gate(["--path", str(repo), "--base", "no-such-ref"]).returncode, 2)

            (repo / "bin.dat").write_bytes(b"\x00\x01AKIA1234567890ABCDEF")
            (repo / "huge.txt").write_text("AKIA1234567890ABCDEF\n" * 60000, encoding="utf-8")
            # Clear staged secret by testing clean repo with only binary + oversized untracked
        with tempfile.TemporaryDirectory() as td2:
            repo2 = _init_repo(Path(td2))
            (repo2 / "bin.dat").write_bytes(b"\x00\x01AKIA1234567890ABCDEF")
            (repo2 / "huge.txt").write_text("AKIA1234567890ABCDEF\n" * 60000, encoding="utf-8")
            self.assertEqual(_run_gate(["--path", str(repo2)]).returncode, 0)

    def test_gitleaks_absent_finding_and_failure(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            with mock.patch("shutil.which", return_value=None):
                self.assertEqual(vg.run_gitleaks(repo), ([], []))

            fake_hit = mock.Mock(returncode=1, stdout=json.dumps([{"File": "a.py", "RuleID": "aws-key"}]))
            with mock.patch("shutil.which", return_value="gitleaks"), mock.patch("subprocess.run", return_value=fake_hit):
                sec, warn = vg.run_gitleaks(repo)
                self.assertEqual(sec, ["a.py: gitleaks aws-key"])
                self.assertEqual(warn, [])

            fake_err = mock.Mock(returncode=3, stdout="")
            with mock.patch("shutil.which", return_value="gitleaks"), mock.patch("subprocess.run", return_value=fake_err):
                sec, warn = vg.run_gitleaks(repo)
                self.assertEqual(sec, [])
                self.assertEqual(len(warn), 1)


if __name__ == "__main__":
    unittest.main()
