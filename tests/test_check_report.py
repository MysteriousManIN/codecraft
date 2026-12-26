#!/usr/bin/env python3
"""Tests for scripts/check_report.py."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "skills" / "codecraft" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import check_report as crp  # noqa: E402

VALID_TERSE = """## What Changed
- pricing.py: fix discount rounding (half-up).

## Evidence
- Tests: `compact_run -- pytest -q` -> 47 passed, exit=0, 14:02 (after last edit).
- VERDICT: PASS

## Why
Root cause: rounding in apply_discount.

## Unverified
- Integration suite was not run because database credentials are unavailable.
"""

VALID_NONE = """## What Changed
- a.py: fix typo.

## Evidence
- Tests: `pytest -q` -> 10 passed, exit=0.
- VERDICT: PASS

## Why
Simple typo fix.

## Unverified
- none
"""


class CheckReportTests(unittest.TestCase):
    def test_valid_terse_and_none_reports_pass(self):
        for body in (VALID_TERSE, VALID_NONE):
            errs, warns = crp.check_report(body)
            self.assertEqual(errs, [], body)
            self.assertEqual(warns, [], body)

    def test_readonly_short_form_passes(self):
        errs, warns = crp.check_report("Reviewed `auth.py:12`; no files were changed.")
        self.assertEqual(errs, [])
        self.assertEqual(warns, [])

    def test_missing_parts_fail_with_specific_messages(self):
        no_why = VALID_TERSE.replace("## Why\nRoot cause: rounding in apply_discount.\n\n", "")
        errs, _ = crp.check_report(no_why)
        self.assertTrue(any("## Why" in e for e in errs))

        no_verdict = VALID_TERSE.replace("- VERDICT: PASS\n", "")
        errs, _ = crp.check_report(no_verdict)
        self.assertTrue(any("VERDICT" in e for e in errs))

        no_cmd = VALID_TERSE.replace("`compact_run -- pytest -q`", "pytest")
        errs, _ = crp.check_report(no_cmd)
        self.assertTrue(any("backticked command" in e for e in errs))

        empty_unv = VALID_TERSE.replace(
            "- Integration suite was not run because database credentials are unavailable.\n", ""
        )
        errs, _ = crp.check_report(empty_unv)
        self.assertTrue(any("Unverified" in e for e in errs))

    def test_unverified_short_or_missing_limit_word_warns_not_fails(self):
        short_unv = VALID_TERSE.replace(
            "Integration suite was not run because database credentials are unavailable.",
            "Integration suite.",
        )
        errs, warns = crp.check_report(short_unv)
        self.assertEqual(errs, [])
        self.assertEqual(len(warns), 2)

    def test_pass_contradicting_failing_evidence_fails_and_fail_verdict_passes(self):
        contradiction = VALID_TERSE.replace(
            "47 passed, exit=0, 14:02",
            "FAILED 2 tests, exit=1, 14:02",
        )
        errs, _ = crp.check_report(contradiction)
        self.assertTrue(any("Contradiction" in e for e in errs), errs)

        valid_fail = contradiction.replace("VERDICT: PASS", "VERDICT: FAIL -- 2 tests failed")
        errs_fail, _ = crp.check_report(valid_fail)
        self.assertEqual(errs_fail, [], errs_fail)

    def test_impact_report_non_interactive_fail_accepted_and_pass_rejected(self):
        impact_fail = (
            "## Impact Report\n"
            "**Changing:** `calculate_tax()` return type\n"
            "**Decision needed:** Approval needed.\n"
            "No files were changed.\n"
            "VERDICT: FAIL -- approval needed for dependent changes\n"
        )
        errs, warns = crp.check_report(impact_fail)
        self.assertEqual(errs, [], errs)
        self.assertEqual(warns, [], warns)

        impact_pass = impact_fail.replace(
            "VERDICT: FAIL -- approval needed for dependent changes",
            "VERDICT: PASS",
        )
        errs_pass, _ = crp.check_report(impact_pass)
        self.assertNotEqual(errs_pass, [])

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "report.md"
            p.write_text(VALID_TERSE, encoding="utf-8")
            ok = subprocess.run([sys.executable, "-I", str(SCRIPTS / "check_report.py"), str(p)], capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0)
            p.write_text("## What Changed\n- x\n", encoding="utf-8")
            bad = subprocess.run([sys.executable, "-I", str(SCRIPTS / "check_report.py"), str(p)], capture_output=True, text=True)
            self.assertEqual(bad.returncode, 1)


if __name__ == "__main__":
    unittest.main()
