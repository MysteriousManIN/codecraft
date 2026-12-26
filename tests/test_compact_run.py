#!/usr/bin/env python3
"""Tests for scripts/compact_run.py and scripts/compress_memory.py."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "skills" / "codecraft" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import compact_run as cr  # noqa: E402
import compress_memory as cm  # noqa: E402

PYTEST_PASS = "\n".join(["============ test session starts ============", *[f"tests/test_x.py::t{i} PASSED" for i in range(80)],
                         "============ 80 passed in 1.23s ============"])
PYTEST_FAIL = """============ test session starts ============
collected 3 items
tests/test_a.py ..F
============ FAILURES ============
___________ test_total ___________
    def test_total():
>       assert total([1,2]) == 4
E       assert 3 == 4
tests/test_a.py:9: AssertionError
============ short test summary info ============
FAILED tests/test_a.py::test_total - assert 3 == 4
============ 1 failed, 2 passed in 0.10s ============"""


def run(args, env=None, cwd=None):
    e = {**os.environ, **(env or {})}
    return subprocess.run([sys.executable, "-I", str(SCRIPTS / "compact_run.py"), *args],
                          capture_output=True, text=True, env=e, cwd=cwd)


class FilterTests(unittest.TestCase):
    def test_pytest_pass_keeps_count(self):
        out, name = cr.compact(["pytest", "-q"], PYTEST_PASS, 0)
        self.assertEqual(name, "pytest")
        self.assertIn("80 passed", out)
        self.assertLess(len(out), 80)

    def test_pytest_exit0_without_count_is_warning_not_pass(self):
        out, _ = cr.compact(["pytest"], "collected 0 items\n===== no tests ran in 0.01s =====", 0)
        self.assertTrue(out.startswith("WARNING"), out)
        self.assertIn("UNVERIFIED", out)

    def test_pytest_failure_keeps_assertion_and_summary(self):
        out, _ = cr.compact(["python3", "-m", "pytest"], PYTEST_FAIL, 1)
        self.assertIn("assert 3 == 4", out)
        self.assertIn("FAILED tests/test_a.py::test_total", out)

    def test_go_zero_packages_warns(self):
        out, _ = cr.compact(["go", "test", "./..."], "?   \texample/x\t[no test files]", 0)
        self.assertTrue(out.startswith("WARNING"), out)

    def test_go_pass_and_fail(self):
        ok, _ = cr.compact(["go", "test", "./..."], "ok  \ta\t0.1s\nok  \tb\t0.2s", 0)
        self.assertIn("2 packages ok", ok)
        bad, _ = cr.compact(["go", "test", "./..."], "--- FAIL: TestX (0.00s)\n    x_test.go:12: want 1 got 2\nFAIL\nFAIL\ta\t0.1s", 1)
        self.assertIn("x_test.go:12", bad)

    def test_cargo_counts(self):
        txt = "test result: ok. 12 passed; 0 failed; 1 ignored; 0 measured\ntest result: ok. 3 passed; 0 failed; 0 ignored; 0 measured"
        out, _ = cr.compact(["cargo", "test"], txt, 0)
        self.assertIn("15 passed", out)

    def test_jest_pass_needs_count(self):
        out, _ = cr.compact(["npm", "test"], "Tests:       3 passed, 3 total\nTest Suites: 1 passed, 1 total", 0)
        self.assertIn("3 passed", out)
        mocha_ok, _ = cr.compact(["npm", "test"], "  12 passing (230ms)\n", 0)
        self.assertIn("12 passing", mocha_ok)
        pw_ok, _ = cr.compact(["npm", "test"], "  5 passed (3.2s)\n", 0)
        self.assertIn("5 passed", pw_ok)
        warn, _ = cr.compact(["npm", "test"], "no tests found", 0)
        self.assertTrue(warn.startswith("WARNING"))

    def test_count_runners_pass_and_zero_test_warning(self):
        passing_cases = [
            (["dotnet", "test"], "Passed!  - Failed:     0, Passed:     8, Skipped:     0, Total:     8", "dotnet-test"),
            (["mvn", "test"], "[INFO] Tests run: 14, Failures: 0, Errors: 0, Skipped: 0\n[INFO] BUILD SUCCESS", "maven"),
            (["rspec"], "9 examples, 0 failures", "rspec"),
            (["phpunit"], "OK (11 tests, 24 assertions)", "phpunit"),
            (["mix", "test"], "6 tests, 0 failures", "mix-test"),
            (["ctest"], "100% tests passed, 0 tests failed out of 4", "ctest"),
            (["npx", "playwright", "test"], "  7 passed (1.5s)", "playwright"),
            (["npx", "mocha"], "  5 passing (40ms)", "mocha"),
        ]
        for argv, text, expected_name in passing_cases:
            out, name = cr.compact(argv, text, 0)
            self.assertEqual(name, expected_name, argv)
            self.assertFalse(out.startswith("WARNING"), (argv, out))

        zero_cases = [
            (["dotnet", "test"], "Passed!  - Failed:     0, Passed:     0, Skipped:     0, Total:     0"),
            (["mvn", "test"], "[INFO] Tests run: 0, Failures: 0, Errors: 0, Skipped: 0\n[INFO] BUILD SUCCESS"),
            (["rspec"], "0 examples, 0 failures"),
            (["phpunit"], "No tests executed!"),
            (["mix", "test"], "0 tests, 0 failures"),
        ]
        for argv, text in zero_cases:
            out, _ = cr.compact(argv, text, 0)
            self.assertTrue(out.startswith("WARNING"), (argv, out))
            self.assertIn("UNVERIFIED", out)

        fail_out, _ = cr.compact(["dotnet", "test"], "Failed!  - Failed:     1, Passed:     2\nERROR: boom", 1)
        self.assertIn("ERROR: boom", fail_out)

    def test_diagnostics_group_by_file(self):
        txt = "\n".join(f"src/a.ts({i},1): error TS2322: bad {i}" for i in range(1, 9)) + "\nsrc/b.ts(1,1): error TS1005: oops\nFound 9 errors."
        res = cr.f_diag(cr.squeeze(txt.splitlines()), 2)
        out = "\n".join(res[0])
        self.assertIn("9 diagnostics in 2 files", out)
        self.assertIn("+5 more", out)
        self.assertIn("Found 9 errors", out)

    def test_git_status_counts(self):
        lines = ["## main...origin/main", " M a.py", " M b.py", "?? c.py"]
        out, _ = cr.f_gitstatus(lines, 0)
        self.assertTrue(any("M=2" in x for x in out))
        self.assertIn("?? c.py", out)

    def test_grep_groups(self):
        lines = [f"src/f{i % 3}.py:{i}:hit {i}" for i in range(30)]
        out, _ = cr.f_grep(lines, 0)
        self.assertEqual(out[0], "30 matches in 3 files")

    def test_generic_dedupes_and_caps_but_keeps_failures(self):
        lines = ["line"] * 500 + ["ERROR: database refused connection"] + ["tail"] * 3
        out, _ = cr.compact(["unknown-tool"], "\n".join(lines), 1)
        self.assertIn("ERROR: database refused connection", out)
        self.assertLess(len(out), 400)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.env = {"CODECRAFT_HOME": self.home.name}

    def tearDown(self):
        self.home.cleanup()

    def test_exit_code_passthrough_and_footer(self):
        r = run(["--", sys.executable, "-c", "import sys; print('boom ERROR'); sys.exit(3)"], self.env)
        self.assertEqual(r.returncode, 3)
        self.assertIn("exit=3", r.stdout)

    def test_raw_log_saved_private_and_complete(self):
        r = run(["--", sys.executable, "-c", "print('x'*10); print('\\n'.join(['l']*500))"], self.env)
        logs = list((Path(self.home.name) / "raw").glob("*.log"))
        self.assertEqual(len(logs), 1)
        if os.name != "nt":
            self.assertEqual(oct(logs[0].stat().st_mode & 0o777), "0o600")
        self.assertGreater(len(logs[0].read_text()), 500)
        self.assertIn("raw_log=", r.stdout)

    def test_never_prints_more_than_raw(self):
        r = run(["--", sys.executable, "-c", "print('hi')"], self.env)
        self.assertIn("filter=raw(no-gain)", r.stdout)
        self.assertTrue(r.stdout.startswith("hi"))

    def test_raw_flag_prints_everything(self):
        r = run(["--raw", "--", sys.executable, "-c", "print('\\n'.join(str(i) for i in range(300)))"], self.env)
        self.assertIn("299", r.stdout)

    def test_command_not_found_is_127(self):
        self.assertEqual(run(["--", "no-such-cmd-xyz"], self.env).returncode, 127)

    def test_max_bytes_caps_output_and_log_has_pid(self):
        r = run(["--max-bytes", "100", "--raw", "--", sys.executable, "-c", "print('A' * 500)"], self.env)
        self.assertIn("truncated at --max-bytes=100", r.stdout)
        logs = list((Path(self.home.name) / "raw").glob("*.log"))
        self.assertEqual(len(logs), 1)
        self.assertEqual(len(logs[0].stem.split("-")), 4)

    def test_redacts_secrets_in_stdout_and_raw_log_across_paths(self):
        aws = "AKI" + "A1234567890ABCDEF"
        ant = "sk-" + "ant-api03-abcdef1234567890abcdef"
        gh = "ghp_" + "1234567890abcdefghij1234567890"
        jwt = "eyJ" + "hbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6y"
        db = "postgresql://" + "admin:hunter2secret@db.internal:5432/app"
        pem_hdr = "-----BEGIN " + "PRIVATE KEY-----"
        pem_end = "-----END " + "PRIVATE KEY-----"
        script = (
            "import sys; "
            f"print('DB_PASSWORD=hunter2secret'); "
            f"print('AWS={aws}'); "
            f"print('ANT={ant}'); "
            f"print('GH={gh}'); "
            f"print('JWT={jwt}'); "
            f"print('URL={db}'); "
            f"print('{pem_hdr}\\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcw\\n{pem_end}'); "
            "print('============ 2 passed in 0.05s ============'); "
            "sys.exit(1)"
        )
        r = run(["--", sys.executable, "-c", script], self.env)
        self.assertEqual(r.returncode, 1)
        logs = list((Path(self.home.name) / "raw").glob("*.log"))
        self.assertEqual(len(logs), 1)
        raw_txt = logs[0].read_text(encoding="utf-8")
        for secret in ("hunter2secret", aws, ant, gh, jwt, "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcw"):
            self.assertNotIn(secret, r.stdout)
            self.assertNotIn(secret, raw_txt)
        self.assertIn("[REDACTED]", r.stdout)
        self.assertIn("[REDACTED]", raw_txt)
        self.assertIn("2 passed", raw_txt)

        # Timeout path also redacts
        r_to = run(
            ["--timeout", "0.4", "--", sys.executable, "-c", "import time; print('TOKEN=supersecret99', flush=True); time.sleep(5)"],
            self.env,
        )
        self.assertEqual(r_to.returncode, 124)
        self.assertNotIn("supersecret99", r_to.stdout)
        self.assertIn("[REDACTED]", r_to.stdout)

    def test_redact_secrets_defect1_leaks_and_defect2_false_positives(self):
        pem_begin = "-----BEGIN " + "PRIVATE KEY-----"
        pw_eq = "pass" + 'word="correct horse battery"'
        # Defect 1: secrets must be redacted
        defect1_cases = [
            ('{"password": "hunter2secret"}', "hunter2secret"),
            ("{'api_key': 'abc123secretvalue'}", "abc123secretvalue"),
            ("Authorization: Bearer abc123opaquetoken999", "abc123opaquetoken999"),
            ("authorization: Basic dXNlcjpwYXNzd29yZA==", "dXNlcjpwYXNzd29yZA=="),
            (pw_eq, "correct horse battery"),
            ("--password hunter2secret", "hunter2secret"),
            ("--token=tok123secret", "tok123secret"),
            (f"{pem_begin}\nMIIEvQIBADANBgkqhkiG9w0BAQEF", "MIIEvQIBADANBgkqhkiG9w0BAQEF"),
            ("Cookie: session=abc123secretsession", "abc123secretsession"),
        ]
        for raw_in, secret in defect1_cases:
            out = cr.redact_secrets(raw_in)
            self.assertNotIn(secret, out, raw_in)
            self.assertIn("[REDACTED]", out, raw_in)

        # Defect 2: ordinary output must be byte-identical
        defect2_cases = [
            "test_auth: FAILED",
            "tests/x.py::test_token: PASSED",
            "KeyError: 'user_id'",
            "AuthError: expected 401 got 200",
            "author: jane",
            "primary_key = id",
            "const key = item.id;",
            "max_tokens=4096",
            "sort_keys=True",
            "password = None",
            "token: true",
            "api_key=false",
            "secret=null",
        ]
        for raw_in in defect2_cases:
            self.assertEqual(cr.redact_secrets(raw_in), raw_in, raw_in)

    def test_e2e_failing_pytest_keeps_test_name_counts_exit_and_redacts_secret(self):
        script = (
            "import sys; "
            "print('============ test session starts ============'); "
            "print('============ FAILURES ============'); "
            "print('___________ test_token ___________'); "
            "print('Authorization: Bearer secret999tok'); "
            "print('E   assert 401 == 200'); "
            "print('============ short test summary info ============'); "
            "print('FAILED tests/test_auth.py::test_token - assert 401 == 200'); "
            "print('============ 1 failed, 2 passed in 0.05s ============'); "
            "sys.exit(1)"
        )
        r = run(["--", sys.executable, "-c", script], self.env)
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("secret999tok", r.stdout)
        self.assertIn("tests/test_auth.py::test_token", r.stdout)
        self.assertIn("1 failed, 2 passed", r.stdout)
        logs = list((Path(self.home.name) / "raw").glob("*.log"))
        self.assertEqual(len(logs), 1)
        raw_txt = logs[0].read_text(encoding="utf-8")
        self.assertNotIn("secret999tok", raw_txt)
        self.assertIn("tests/test_auth.py::test_token", raw_txt)

    def test_v035_additional_secrets_and_code_syntax_exemptions(self):
        redact_cases = [
            ("SECRET_KEY=mysecret123", "mysecret123"),
            ('{"accessToken": "tok123camel"}', "tok123camel"),
            ("x-api-key: key123hyphen", "key123hyphen"),
            ("DB_PASS=hunter2pass", "hunter2pass"),
            ('{"Authorization": "Bearer hdrtok999"}', "hdrtok999"),
            ("{'authorization': 'Basic dXNlcjpwYXNz'}", "dXNlcjpwYXNz"),
        ]
        for raw_in, secret in redact_cases:
            out = cr.redact_secrets(raw_in)
            self.assertNotIn(secret, out, raw_in)
            self.assertIn("[REDACTED]", out, raw_in)

        keep_cases = [
            "password: str = Field(...)",
            "token = get_token()",
            "secret: Optional[str]",
            "const token = req.headers.token;",
        ]
        for raw_in in keep_cases:
            self.assertEqual(cr.redact_secrets(raw_in), raw_in, raw_in)

    def test_timeout_is_124(self):
        r = run(["--timeout", "0.5", "--", sys.executable, "-c", "import time; time.sleep(5)"], self.env)
        self.assertEqual(r.returncode, 124)

    def test_gain_reports_after_runs(self):
        run(["--", sys.executable, "-c", "print('\\n'.join(['same']*400))"], self.env)
        g = run(["--gain"], self.env)
        self.assertIn("runs=1", g.stdout)
        self.assertIn("estimate", g.stdout)

    def test_warning_text_is_produced_for_zero_packages(self):
        out, _ = cr.compact(["go", "test"], "?   \texample/x\t[no test files]", 0)
        self.assertTrue(out.startswith("WARNING"))

    def test_cli_shows_warning_not_raw_only(self):
        with tempfile.TemporaryDirectory() as d:
            if os.name == "nt":
                script = Path(d) / "go.cmd"
                script.write_text("@echo off\r\necho ?   \texample/x\t[no test files]\r\n", encoding="utf-8")
            else:
                script = Path(d) / "go"
                script.write_text("#!/bin/sh\necho '?   \texample/x\t[no test files]'\n", encoding="utf-8")
                script.chmod(0o755)
            r = run(["--", "go", "test", "./..."], {**self.env, "PATH": d + os.pathsep + os.environ["PATH"]})
            self.assertIn("WARNING", r.stdout)
            self.assertIn("UNVERIFIED", r.stdout)

    def test_filter_crash_falls_back_to_raw(self):
        orig = cr.pick
        cr.pick = lambda argv: (lambda lines, code: 1 / 0)
        try:
            out, _ = cr.compact(["pytest"], "a\nb", 0)
        finally:
            cr.pick = orig
        self.assertIn("a", out)


class MemoryTrimTests(unittest.TestCase):
    def test_trim_is_conservative(self):
        src = "# T  \n\n\n\ntext  \ntext  \n```\ncode  \n\n\n\ncode  \n```\n- item\n- item\n"
        out = cm.trim(src)
        self.assertIn("code  \n\n\n\ncode  ", out)       # fenced block untouched
        self.assertEqual(out.count("text"), 1)           # dup prose line removed
        self.assertEqual(out.count("- item"), 2)         # list items kept
        self.assertNotIn("\n\n\n", out.split("```")[0])

    def test_write_makes_backup_and_budget_fails(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "CLAUDE.md"
            p.write_text("a  \n\n\n\nb\n")
            r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "compress_memory.py"), str(p), "--write", "--budget", "1"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertTrue((Path(td) / "CLAUDE.md.bak").is_file())
            self.assertEqual(p.read_text(), "a\n\nb\n")


if __name__ == "__main__":
    unittest.main()
