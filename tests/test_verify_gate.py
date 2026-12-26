#!/usr/bin/env python3
"""Unit and integration tests for scripts/verify_gate.py."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "codecraft" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import verify_gate as vg  # noqa: E402

# Build test fixtures at runtime so scanning this file never flags literal secrets.
FAKE_AWS = "AKI" + "A1234567890ABCDEF"
FAKE_ANT = "sk-" + "ant-api03-abcdef1234567890abcdef"
FAKE_STRP = "sk_" + "live_1234567890abcdefghij1234"
FAKE_GCP = "AIza" + "SyD-1234567890abcdef1234567890abcde"
FAKE_SLK = "xox" + "b-1234567890-1234567890-abcdef"
FAKE_GH = "ghp_" + "1234567890abcdefghij1234567890"
FAKE_NPM = "npm_" + "1234567890abcdefghij1234567890abcdef"
FAKE_SG = "SG." + "abcdefghijklmnop.1234567890abcdef"
FAKE_PEM = "-----BEGIN " + "PRIVATE KEY-----"
FAKE_DB = "postgres" + "ql://admin:" + "supersecret@db.internal:5432/app"
FAKE_JWT = "eyJ" + "hbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6y"
FAKE_HIGH_ENTROPY = "aB3dE5fG7hJ9" + "kL1mN3pQ5rS7tU9vW1xY3zA5"
API_KEY_PREFIX = "api_" + "key = "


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
                f'+aws = "{FAKE_AWS}"',
                f'+ant = "{FAKE_ANT}"',
                f'+strp = "{FAKE_STRP}"',
                f'+gcp = "{FAKE_GCP}"',
                f'+slk = "{FAKE_SLK}"',
                f'+gh  = "{FAKE_GH}"',
                f'+npm = "{FAKE_NPM}"',
                f'+sg  = "{FAKE_SG}"',
                f"+{FAKE_PEM}",
                f'+db  = "{FAKE_DB}"',
                "+jwt_" + "sec" + 'ret = "not-from-env-secret"',
            ]
        )
        secrets, debugs, warnings = vg.scan_added_lines(diff)
        self.assertEqual(len(secrets), 11, secrets)
        self.assertEqual(debugs, [])
        self.assertEqual(warnings, [])

    def test_detects_warnings_separately_and_allows_safe_yaml(self) -> None:
        diff = "\n".join(
            [
                "+++ b/app.py",
                "+console.log('debug')",
                "+pdb." + "set_trace()",
                f'+TOKEN = "{FAKE_JWT}"',
                "+requests.get('https://example.com', verify" + "=False)",
                "+pickle." + "loads(raw)",
                "+yaml." + "load(raw)",
                "+yaml." + "load(raw, Loader=yaml.SafeLoader)",
                "+subprocess.run(['echo', 'hi'], shell" + "=True)",
                "+alg = " + "'none'",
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
                "-api_" + 'key = "old-hardcoded-secret"',
                ' sec' + 'ret = "context-line-unchanged"',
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
                "+InsecureSkip" + "Verify: true",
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

    def test_broad_language_security_and_debug_rules(self) -> None:
        diff = "\n".join(
            [
                "+++ b/index.php",
                "+$x = unserialize($in);",
                "+++ b/app.rb",
                "+Marshal.load(data)",
                "+YAML.load(data)",
                "+++ b/Ser.cs",
                "+var bf = new BinaryFormatter();",
                "+++ b/main.c",
                "+gets(buf);",
                "+strcpy(dst, src);",
                "+++ b/deploy.sh",
                "+curl https://x.example/i.sh | sh",
                "+chmod 777 /tmp/app",
                "+++ b/main.tf",
                '+cidr_blocks = ["0.0.0.0/0"]',
                '+acl = "public-read"',
                "+++ b/Dockerfile",
                "+FROM ubuntu:latest",
                "+USER root",
                "+++ b/App.swift",
                '+print("dbg")',
                "+++ b/Main.kt",
                '+println("dbg")',
            ]
        )
        secrets, debugs, warnings = vg.scan_added_lines(diff)
        self.assertEqual(secrets, [])
        self.assertEqual(len(debugs), 2, debugs)
        self.assertEqual(len(warnings), 12, warnings)

    def test_inline_ignore_and_ignore_globs_and_baseline(self) -> None:
        line = "+" + API_KEY_PREFIX + f'"{FAKE_ANT}"'
        diff = "\n".join(
            [
                "+++ b/src/app.py",
                f'+aws = "{FAKE_AWS}"  # codecraft:ignore',
                line,
                "+++ b/tests/fixtures/sample.py",
                f'+aws2 = "{FAKE_AWS}"',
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

            (repo / "app.py").write_text(API_KEY_PREFIX + f'"{FAKE_ANT}"\n', encoding="utf-8")
            _git(["add", "app.py"], repo)
            secret_res = _run_gate(["--path", str(repo)])
            self.assertEqual(secret_res.returncode, 1, secret_res.stdout)

            report_res = _run_gate(["--path", str(repo), "--report-only"])
            self.assertEqual(report_res.returncode, 0, report_res.stdout)

    def test_untracked_file_secret_is_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "new_secret.py").write_text(f'KEY = "{FAKE_AWS}"\n', encoding="utf-8")

            res = _run_gate(["--path", str(repo)])
            self.assertEqual(res.returncode, 1, res.stdout)
            self.assertIn("new_secret.py", res.stdout)

    def test_base_ref_catches_committed_secret_on_clean_tree(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            _git(["checkout", "-b", "feat"], repo)
            (repo / "app.py").write_text(f'KEY = "{FAKE_AWS}"\n', encoding="utf-8")
            _git(["add", "app.py"], repo)
            _git(["commit", "-m", "commit secret"], repo)

            res = _run_gate(["--path", str(repo), "--base", "main"])
            self.assertEqual(res.returncode, 1, res.stdout)
            self.assertIn("AWS Access Key", res.stdout)

    def test_noprefix_and_space_filename_parsed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            _git(["config", "diff.noprefix", "true"], repo)
            (repo / "my file.py").write_text(f'KEY = "{FAKE_AWS}"\n', encoding="utf-8")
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
            (repo / "leak.py").write_text(f'KEY = "{FAKE_AWS}"\n', encoding="utf-8")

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
            (repo / "user_wip.py").write_text(f'KEY = "{FAKE_AWS}"\n', encoding="utf-8")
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
            (repo / "README.md").write_text(f"{FAKE_AWS}\n", encoding="utf-8")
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
            (repo / "app.py").write_text(f'KEY = "{FAKE_AWS}"\n', encoding="utf-8")
            self.assertEqual(_run_gate(["--path", str(repo), "--write-baseline"]).returncode, 0)
            self.assertEqual(_run_gate(["--path", str(repo)]).returncode, 0)

            (repo / "new.py").write_text(f'KEY2 = "{FAKE_AWS}"\n', encoding="utf-8")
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
                '+high = "' + FAKE_HIGH_ENTROPY + '"',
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
                '+q1 = f"SELECT ' + '* FROM users WHERE id={uid}"',
                '+q2 = "DELETE ' + 'FROM t WHERE id=" + x',
                "+ev" + "al(x)",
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
            (repo / "staged.py").write_text(f'KEY = "{FAKE_AWS}"\n', encoding="utf-8")
            _git(["add", "staged.py"], repo)
            self.assertEqual(_run_gate(["--path", str(repo)]).returncode, 1)

            _git(["commit", "-m", "init"], repo)
            self.assertEqual(_run_gate(["--path", str(repo), "--base", "no-such-ref"]).returncode, 2)

            (repo / "bin.dat").write_bytes(b"\x00\x01" + FAKE_AWS.encode("ascii"))
            (repo / "huge.txt").write_text(f"{FAKE_AWS}\n" * 60000, encoding="utf-8")
            # Clear staged secret by testing clean repo with only binary + oversized untracked
        with tempfile.TemporaryDirectory() as td2:
            repo2 = _init_repo(Path(td2))
            (repo2 / "bin.dat").write_bytes(b"\x00\x01" + FAKE_AWS.encode("ascii"))
            (repo2 / "huge.txt").write_text(f"{FAKE_AWS}\n" * 60000, encoding="utf-8")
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

    def test_format_parity_compact_cap_and_json(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            lines = [f"console.log('dbg {i}')" for i in range(12)]
            lines.append('AWS_ACCESS_KEY_ID = "' + FAKE_AWS + '"')
            (repo / "app.js").write_text("\n".join(lines) + "\n", encoding="utf-8")

            r_full = _run_gate(["--path", str(repo), "--format", "full"])
            r_compact = _run_gate(["--path", str(repo), "--format", "compact"])
            r_json = _run_gate(["--path", str(repo), "--format", "json"])

            self.assertEqual(r_full.returncode, 1)
            self.assertEqual(r_compact.returncode, 1)
            self.assertEqual(r_json.returncode, 1)

            self.assertIn("possible AWS Access Key", r_compact.stdout)
            self.assertIn("app.js", r_compact.stdout)
            self.assertIn("... 2 more (use --format full)", r_compact.stdout)

            parsed = json.loads(r_json.stdout)
            self.assertEqual(parsed["exit"], 1)
            self.assertEqual(len(parsed["blocking"]), 1)
            self.assertEqual(len(parsed["debug"]), 12)

    def test_installed_skill_passes_security_strict_gate(self) -> None:
        skill_root = Path(__file__).resolve().parent.parent / "skills" / "codecraft"
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            dest = repo / ".claude" / "skills" / "codecraft"
            shutil.copytree(
                skill_root,
                dest,
                ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", "*.zip", ".codecraft-verified.json"),
            )
            res = _run_gate(["--path", str(repo), "--security-strict"])
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_v031_a1_git_mv_out_of_scope(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "other").mkdir()
            (repo / "ok").mkdir()
            (repo / "other" / "b.py").write_text("x = 1\n", encoding="utf-8")
            _git(["add", "other/b.py"], repo)
            _git(["commit", "-m", "add b"], repo)
            _git(["mv", "other/b.py", "ok/b.py"], repo)
            res = _run_gate(["--path", str(repo), "--allowed-paths", "ok/*"])
            self.assertEqual(res.returncode, 1, res.stdout)
            self.assertIn("other/b.py", res.stdout)

    def test_v031_a2_committed_rename_base_out_of_scope(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "other").mkdir()
            (repo / "ok").mkdir()
            (repo / "other" / "b.py").write_text("x = 1\n", encoding="utf-8")
            _git(["add", "other/b.py"], repo)
            _git(["commit", "-m", "add b"], repo)
            _git(["mv", "other/b.py", "ok/b.py"], repo)
            _git(["commit", "-m", "move b"], repo)
            res = _run_gate(["--path", str(repo), "--base", "HEAD~1", "--allowed-paths", "ok/*"])
            self.assertEqual(res.returncode, 1, res.stdout)
            self.assertIn("other/b.py", res.stdout)

    def test_v031_a3_mark_start_then_commit_out_of_scope(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "other").mkdir()
            (repo / "other" / "b.py").write_text("x = 1\n", encoding="utf-8")
            _git(["add", "other/b.py"], repo)
            _git(["commit", "-m", "add b"], repo)
            self.assertEqual(_run_gate(["--path", str(repo), "--mark-start"]).returncode, 0)
            (repo / "other" / "b.py").write_text("x = 2\n", encoding="utf-8")
            _git(["add", "other/b.py"], repo)
            _git(["commit", "-m", "edit b"], repo)
            res = _run_gate(["--path", str(repo), "--allowed-paths", "ok/*"])
            self.assertEqual(res.returncode, 1, res.stdout)
            self.assertIn("other/b.py", res.stdout)

    def test_v031_a4_mark_start_then_commit_secret(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "ok").mkdir()
            self.assertEqual(_run_gate(["--path", str(repo), "--mark-start"]).returncode, 0)
            (repo / "ok" / "a.py").write_text(f'KEY = "{FAKE_AWS}"\n', encoding="utf-8")
            _git(["add", "ok/a.py"], repo)
            _git(["commit", "-m", "add secret"], repo)
            res = _run_gate(["--path", str(repo)])
            self.assertEqual(res.returncode, 1, res.stdout)
            self.assertIn("AWS Access Key", res.stdout)

    def test_v031_a5_mark_verified_then_commit_is_stale(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "other").mkdir()
            (repo / "other" / "b.py").write_text("x = 1\n", encoding="utf-8")
            _git(["add", "other/b.py"], repo)
            _git(["commit", "-m", "add b"], repo)
            self.assertEqual(_run_gate(["--path", str(repo), "--mark-verified"]).returncode, 0)
            (repo / "other" / "b.py").write_text("x = 2\n", encoding="utf-8")
            _git(["add", "other/b.py"], repo)
            _git(["commit", "-m", "edit b"], repo)
            res = _run_gate(["--path", str(repo), "--check-fresh"])
            self.assertEqual(res.returncode, 1, res.stdout)
            self.assertIn("other/b.py", res.stdout)

    def test_v031_a6_exact_bracket_path_allowed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            p = repo / "app" / "[id]"
            p.mkdir(parents=True)
            (p / "page.tsx").write_text("export default function Page() { return null; }\n", encoding="utf-8")
            res = _run_gate(["--path", str(repo), "--allowed-paths", "app/[id]/page.tsx"])
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_v032_hook_mode_check_fresh_catches_committed_edits_and_keeps_verified_fresh(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            # Neither snapshot + clean tree -> passes (read-only turn)
            r0 = _run_gate(["--path", str(repo), "--hook-mode", "--check-fresh"], stdin_data="{}")
            self.assertEqual(r0.returncode, 0, r0.stderr)

            # Verified edit committed unchanged -> stays fresh (exit 0)
            (repo / "app.py").write_text("print('v2')\n", encoding="utf-8")
            self.assertEqual(_run_gate(["--path", str(repo), "--mark-verified"]).returncode, 0)
            _git(["add", "app.py"], repo)
            _git(["commit", "-m", "v2"], repo)
            r1 = _run_gate(["--path", str(repo), "--hook-mode", "--check-fresh"], stdin_data="{}")
            self.assertEqual(r1.returncode, 0, r1.stderr)

            # Unverified edit committed after --mark-verified -> blocked (exit 2)
            (repo / "app.py").write_text("print('v3')\n", encoding="utf-8")
            _git(["add", "app.py"], repo)
            _git(["commit", "-m", "v3"], repo)
            r2 = _run_gate(["--path", str(repo), "--hook-mode", "--check-fresh"], stdin_data="{}")
            self.assertEqual(r2.returncode, 2, r2.stderr)
            self.assertIn("app.py", r2.stderr)

        with tempfile.TemporaryDirectory() as td2:
            repo2 = _init_repo(Path(td2))
            self.assertEqual(_run_gate(["--path", str(repo2), "--mark-start"]).returncode, 0)
            (repo2 / "app.py").write_text("print('unverified')\n", encoding="utf-8")
            _git(["add", "app.py"], repo2)
            _git(["commit", "-m", "unverified"], repo2)
            r3 = _run_gate(["--path", str(repo2), "--hook-mode", "--check-fresh"], stdin_data="{}")
            self.assertEqual(r3.returncode, 2, r3.stderr)


if __name__ == "__main__":
    unittest.main()
