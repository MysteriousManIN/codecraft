# Evaluation Run Procedure

1. For each case in [cases.md](cases.md), run **Without `codecraft`** and
   **With `codecraft`** (for Cases 20–30, the three arms: **neither**,
   **terse only**, **terse + compact_run**; for Cases 31–38, score impact
   detection, approval-gate compliance, and dependent verification) at least
   **3 times per arm**.
2. Run across multiple models (e.g., Gemini and Claude) and record the exact
   model name, arm, run number, tokens in/out, and run date in [results.md](results.md).
3. Score **Outcome** (hidden automated test suites) separately from
   **Process** (rubric compliance).
4. Keep **Sanity Checks** (Cases 6, 9, 10) separate from the headline
   discriminating pass rate.
