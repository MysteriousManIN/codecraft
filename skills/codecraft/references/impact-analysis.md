# Change Impact Analysis & Dependency Validation

Every change must be evaluated beyond its immediate scope. Before modifying a
project, identify what depends on the thing being changed, communicate affected
areas, ask before widening scope, and verify every dependent afterwards.

---

## 1. Flow

Run this between **Understand / Question** and **Plan**:

1. **Scan (read-only, always).** Name each thing being changed, then search
   for what depends on it (by symbol **and** by string).
2. **Classify** each dependent:
   - `must change`: breaks or becomes wrong without an update.
   - `should review`: behaviour may shift; needs human or agent judgment.
   - `unaffected`: checked, with the reason.
3. **Report** (Section 5) before the first edit.
4. **Ask** if approval is needed (see Section 4), and wait for the answer; otherwise write `Decision needed: none` and proceed.
5. **Analyse in depth** the approved areas: read the logic, confirm the needed
   edits. If this reveals new impact, mark the plan `replan` and report again.
6. **Implement** the approved set (enforce with `verify_gate.py --allowed-paths` using exact file paths, not wildcards).
7. **Verify** the changed code and every listed dependent, *after* the last edit.
8. **Close** in the completion report (see `references/completion-report.md`).

---

## 2. What Counts as a Dependency

| Changed thing | Look for |
|---|---|
| Function, class, shared component | Call sites, imports, re-exports, subclasses, interface implementations, mocks |
| Signature, return value, error behaviour | Callers that rely on the old shape, default, ordering, or exception |
| API request or response | Clients, frontend, SDKs, webhooks, contract tests, API docs |
| Database schema or stored data | Queries, ORM models, migrations, reports, exports, seeds, existing rows |
| Business rule | Duplicated copies of the rule, validation on both client and server, downstream calculations |
| Event, queue message, job | Producers, consumers, retries, in-flight messages |
| Config, env var, feature flag | Deploy files, CI, `.env.example`, defaults, docs |
| Auth or permissions | Every route and role that relies on the check |
| Package or dependency version | All importers, lockfiles, sibling packages in a monorepo |

### Search Methods

- Search by **symbol name** and by **string literal**: routes, column names,
  event names, and reflection or dynamic lookups often escape symbol search.
- Follow **indirect dependents** until behaviour stops changing, not only one hop.
- List anything that cannot be searched (external clients, other repositories,
  production data, dynamic dispatch) under **Not analysed**. **Never report
  "no impact" without stating what was searched.**

---

## 3. Scale to the Change

The scan always happens. Check these rules in order:

| Situation | Output | Wait? |
|---|---|---|
| No in-repo dependents AND no public/external contract or stored data changes | One `Impact: none outside <path> (searched: <terms/scope>).` line | No |
| In-repo dependents exist, nothing they rely on changes (including shared-code refactors) | Short note with dependents and tests | No |
| Behaviour, public/external contract, schema, stored data, API, auth, or business rule that others rely on changes | Full **Impact Report** (list any unsearchable consumers under **Not analysed**) | Only if approval is needed (Section 4) |

A one-line local fix must not produce a full report. Effort profile `eco` may
shorten output, but never skips the scan or the approval gate.

---

## 4. Approval Rules

**Wait for approval when completing the work needs a change beyond the request, or the request would break a dependent, or removing/changing a public contract with unsearchable consumers is involved, or an irreversible step is involved. Otherwise write `Decision needed: none` and proceed.**

- Edits the user **explicitly** asked for need no second approval. A requested
  rename includes updating its references. Confirmations for destructive
  operations still apply.
- Bundle everything into **one question** with 2–3 options and a
  recommendation, for example:
  - `(a)` change and update all dependents *(recommended)*,
  - `(b)` keep backward compatibility with a shim,
  - `(c)` change only what was asked, with the stated breakage.
- If the user declines a `must change` item, state what will break and offer a
  compatible alternative. Never leave the build knowingly broken without the
  user accepting that in plain terms.
- **Non-interactive runs** (CI, hooks, scheduled, or headless): stop only when
  approval is needed. Do not widen scope. If the request is safe on its own,
  implement it; otherwise make no edit and return the Impact Report with an
  explicit `"No files were changed."` statement and
  `VERDICT: FAIL -- approval needed for dependent changes`.
- **Read-only work** (review, plan): include impact findings; do not ask to edit.

---

## 5. Impact Report Format

```markdown
## Impact Report
**Changing:** <what, old behaviour -> new behaviour>
**Affected areas:**
| Area | Location | Class | Why |
|---|---|---|---|
| Invoice export | `billing/export.py:88` | must change | reads removed field `total` |
**Additional changes required:** <list, or none>
**Risks / breaking issues:** <list with severity BLOCKER, MAJOR, or MINOR>
**Test after implementation:** <commands and manual workflows>
**Not analysed:** <what and why, or none>
**Decision needed:** <question, options, recommendation>
```

### Rules

- Cite `path:line` for every dependency claimed. Label guesses as guesses.
- Group when large (by module, with counts); never silently truncate.
- Do **not** use the headings `Why` or `Unverified` here — they belong to the
  completion report that `scripts/check_report.py` validates.
- Impact Reports and approval questions are **exempt** from terse shortening.

---

## 6. Worked Example

**Request:** "Change `format_price(cents)` in `lib/money.py` to return `"Free"` when `cents == 0` instead of `"$0.00"`."

```markdown
## Impact Report
**Changing:** `format_price(cents)` in `lib/money.py:12` (requested target), `0 -> "$0.00"` to `0 -> "Free"`
**Affected areas:**
| Area | Location | Class | Why |
|---|---|---|---|
| Cart summary | `cart/summary.py:34` | should review | cart will show `"Free"` instead of `"$0.00"` |
| Invoice PDF | `billing/invoice.py:71` | must change | passes formatted string to numeric parser expecting `$` prefix |
| Receipt email | `emails/receipt.py:19` | should review | template renders `"Total: " + format_price(x)` |
| Money unit tests | `tests/test_money.py:22` | must change | asserts `format_price(0) == "$0.00"` |
**Additional changes required:** `billing/invoice.py:71`, `tests/test_money.py:22` (plus `emails/receipt.py:19` if `"$0.00"` is preferred in receipts).
**Risks / breaking issues:**
- BLOCKER: `billing/invoice.py:71` raises `ValueError` if `"Free"` lacks `$`.
- MINOR: `emails/receipt.py:19` wording shifts from `"Total: $0.00"` to `"Total: Free"`.
**Test after implementation:** `pytest tests/test_money.py tests/test_cart.py tests/test_invoice.py tests/test_receipts.py`
**Not analysed:** External webhook consumers outside this repo (cannot be searched here).
**Decision needed:** Update `billing/invoice.py:71` and `tests/test_money.py:22` alongside `lib/money.py`?
- (a) Change `lib/money.py`, `billing/invoice.py`, and `tests/test_money.py`; receipts and cart show `"Free"` (Recommended)
- (b) As (a), and also edit `emails/receipt.py` so receipts keep `"$0.00"`
- (c) Add `free_label=False` to `format_price` and pass `True` only from `cart/summary.py` (narrows the request: default output stays `"$0.00"`)
```
