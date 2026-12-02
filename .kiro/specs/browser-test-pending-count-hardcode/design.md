# Browser Test Pending Count Hardcode Bugfix Design

## Implementation review

Inspection and browser runs identified five additional snapshot-dependent assertions:
the initial saved-window label in the first test, and four window/selector counts in
the publication test. These must also derive from `approved.length` (plus one after
inserting a record), otherwise the proposed extra-record scenario still fails.

The CSV origin check must match `\r\n"${latest.origin}",`, including the row boundary
and first-column delimiter. Changing only the latest origin did not make the old
assertion fail: `2026-11-27` remained a window-end date in another CSV column. The
old assertion therefore did not actually verify the latest origin.

The suite contains nine tests and defines no named `chromium` project. Run
`npm.cmd run test:browser` on Windows (or `npm run test:browser` on Linux) after
building. The current configuration uses installed Edge on Windows.

Validation uses deterministic mutations while preserving the existing scenario's
mixed observed/pending data. It does not claim coverage of arbitrary subsets,
zero pending records, or pending tables larger than the component's 12-row page.

## Overview

The browser test `dashboard/browser/pages.spec.ts` (first test, "saved volatility chart…")
encodes three values that track the current distribution of `outcome_status` in
`forecasts.json`:

- The count of `pending` cells in the data table (line 28)
- The number of rows in the CSV export (line 36)
- Two specific window-end / origin dates checked via `toBeVisible()` / `toContain()` (lines 29 and 35)

Because the CI `check` job runs against the freshly published artifact from the `collect`
job, those values can diverge from the committed baseline at any release. The fix replaces
all four literals with expressions derived from the `approved` array the test already reads
at the top of the file. The semantic assertions (pending rows are visible, the CSV has one
header plus one row per forecast, the specific window-end of the latest pending record is
visible) are preserved; only the encoding changes from literal to data-driven.

## Glossary

- **Bug_Condition (C)**: Any assertion whose expected value is a literal that encodes the
  current snapshot count of `pending` or total rows in `forecasts.json`.
- **Property (P)**: The assertion passes for every future snapshot of `forecasts.json` as
  long as the semantic behavior of the component is correct.
- **Preservation**: All test assertions that do not depend on `outcome_status` distribution
  (Recharts curve counts, observed-outcome display, scroll behavior, header strings) must
  remain exactly as written.
- **`approved`**: The `Forecast[]` array read from `public/data/forecasts.json` at the top
  of the spec file; already in scope at lines 28, 29, 35, and 36.
- **`pendingRows`**: `approved.filter(r => r.outcome_status === "pending")` — the subset of
  records whose status will drive the two count-sensitive assertions.
- **`latestPending`**: `pendingRows[0]` — the first element, which (rows are newest-first)
  carries the latest window-end date.

## Bug Details

### Bug Condition

The bug manifests when the pending-to-observed transition recorded between the committed
`forecasts.json` and the live artifact causes one or more of the following literal
assertions to diverge from actual runtime values:

```
FUNCTION isBugCondition(assertion)
  INPUT: assertion of type PlaywrightAssertion
  OUTPUT: boolean

  RETURN assertion.expectedValue IS_LITERAL
         AND assertion.expectedValue DEPENDS_ON outcome_status_distribution(approved)
         AND currentSnapshot(approved) != committedBaseline(approved)
END FUNCTION
```

The four affected sites in `pages.spec.ts`:

| Line | Assertion | Literal | Depends on |
|------|-----------|---------|------------|
| 28 | `toHaveCount(5)` | `5` | count of pending rows |
| 29 | `toBeVisible()` on cell `"2026-12-04"` | `"2026-12-04"` | last `target_session` of first pending row |
| 35 | `toContain('"2026-11-27"')` | `"2026-11-27"` | `origin` of first pending row (latest record) |
| 36 | `toHaveLength(13)` | `13` | total row count + 1 header |

### Examples

- **Line 28 failure**: On 2026-12-01 the origin-2026-11-23 forecast transitions from
  `pending` to `observed`, leaving 4 pending rows. The assertion `toHaveCount(5)` fails
  with "expected 4 to equal 5".

- **Line 36 failure**: A new forecast is published during `collect`, raising total rows to
  13. The assertion `toHaveLength(13)` fails with "expected 14 to equal 13".

- **Line 29 failure** (future): When the origin-2026-11-27 forecast is resolved, the
  latest pending window-end shifts from `2026-12-04` to `2026-12-03`. The cell
  `"2026-12-04"` is no longer visible after the pending filter is applied.

- **Line 35 non-failure today, future failure**: `'"2026-11-27"'` is the origin of the
  latest record in today's snapshot. When a new record is published with a later origin,
  the CSV will contain the new origin date and the assertion passes; however when that date
  eventually leaves the pending set the assertion may become stale. Deriving it from
  `approved[0].origin` makes this self-correcting.

## Expected Behavior

### Preservation Requirements

**Unchanged Behaviors:**

- The `pending` outcome filter must still be applied before the count assertion; the
  `getByRole("cell", {name: "pending", exact: true})` locator is not modified.
- The CSV header assertion `toContain('"Calculated at (UTC)"')` is not modified.
- The CSV format assertion `toContain('"pending","",""')` is not modified.
- All Recharts line-curve count assertions (`toHaveCount(4)`, `toHaveCount(3)`,
  `toHaveCount(2)`) are not modified; they test UI interaction logic, not data shape.
- The publication test's window and selector counts also become data-driven. Every
  other test block is left untouched.

**Scope:**

All assertions that do not encode `outcome_status` distribution counts are entirely
unaffected by this fix. The change surface is nine argument expressions across two
test blocks and two local bindings for the pending records.

## Hypothesized Root Cause

There is no logic defect in the application code. The bug is in the test itself:

1. **Literal snapshot encoding**: When the test was written, the author copied the current
   counts from `forecasts.json` directly into the assertion arguments rather than deriving
   them from the already-available `approved` array.

2. **Assumption of static data**: The test assumes that `forecasts.json` in the workspace
   is the same file the CI job serves. CI's `check` job runs against the published artifact
   produced moments before by `collect`, so the file contents can change between commits.

3. **Missing derivation pattern**: Lines 14–16 of the spec already demonstrate the correct
   pattern — using `approved.at(-1)!.id`, `approved.find(...)`, and `latest.id` to avoid
   hardcoding identifiers. The count assertions were not written to follow the same pattern.

## Correctness Properties

Property 1: Bug Condition - Data-Driven Count and Date Assertions

_For any_ snapshot of `forecasts.json` where the pending count, total row count, latest
pending window-end date, or latest record origin differs from the committed baseline, the
fixed test SHALL derive those values from `approved` at runtime and pass without editing
the test source.

**Validates: Requirements 2.1, 2.2, 2.3**

Property 2: Preservation - Unchanged Assertions

_For any_ execution of the test suite, the fixed test SHALL produce exactly the same
pass/fail result as the original test for all assertions that do not encode
`outcome_status`-distribution counts (Recharts curve counts, header strings, CSV format
row, observed-outcome display).

**Validates: Requirements 3.1, 3.2, 3.3, 3.4**

## Fix Implementation

### Changes Required

**File**: `dashboard/browser/pages.spec.ts`

**Test**: `"saved volatility chart selects windows, filters outcomes and exports the archive"`

**Specific Changes**:

1. **Local variable for pending rows** — After the `await history.getByLabel("History
   outcome filter").selectOption("pending")` call (line 25) add a computed value that will
   be reused by both the count and the date assertion:

   ```typescript
   const pendingRows = approved.filter(r => r.outcome_status === "pending");
   const latestPending = pendingRows[0];
   ```

   These can be placed at the top of the test body alongside `latest` or inline just
   before their first use. Because `approved` is module-level, there is no async concern.

2. **Line 28 — pending cell count**:
   ```typescript
   // Before
   await expect(history.getByRole("cell", {name: "pending", exact: true})).toHaveCount(5);
   // After
   await expect(history.getByRole("cell", {name: "pending", exact: true}))
     .toHaveCount(pendingRows.length);
   ```

3. **Line 29 — latest pending window-end date**:
   ```typescript
   // Before
   await expect(history.getByRole("cell", {name: "2026-12-04", exact: true})).toBeVisible();
   // After
   await expect(history.getByRole("cell",
     {name: latestPending.target_sessions.at(-1)!, exact: true})).toBeVisible();
   ```

4. **Line 35 — latest record origin in CSV**:
   ```typescript
   // Before
   expect(csv).toContain('"2026-11-27"');
   // After
   expect(csv).toContain(`\r\n"${latest.origin}",`);
   ```

5. **Line 36 — CSV row count**:
   ```typescript
   // Before
   expect(csv.split("\r\n")).toHaveLength(13);
   // After
   expect(csv.split("\r\n")).toHaveLength(approved.length + 1);
   ```

6. **Saved-window labels and selector totals**: Use an anchored expression
   ``new RegExp(`^${approved.length} saved windows`)`` for the initial label
   in both tests. In the publication test, use `approved.length + 1` for the
   post-update labels and selector option count.

No application or configuration changes are needed.

## Testing Strategy

### Validation Approach

The testing strategy follows a two-phase approach: first confirm the bug is reproducible by
running the original test against a mutated snapshot, then verify the fixed assertions are
green against the same mutation.

### Exploratory Bug Condition Checking

**Goal**: Surface counterexamples that demonstrate the brittleness BEFORE applying the fix.
Confirm the root cause: each failing assertion encodes a literal that tracks the current
distribution of `outcome_status`.

**Test Plan**: Temporarily mutate `dashboard/public/data/forecasts.json` (or use Playwright
route interception in a targeted micro-test) to convert one `pending` row to `observed` and
one `observed` row to a new `pending` record. Run the original spec and observe the failures.

**Test Cases**:

1. **Pending count shift**: Change one `pending` row to `observed` → `toHaveCount(5)` will
   fail with actual count 4 (will fail on unfixed code).
2. **New row added**: Add a second new record to `data.rows` → `toHaveLength(13)` will fail
   with actual length 14 (will fail on unfixed code).
3. **Latest window-end shift**: Change the first pending row's last `target_session` from
   `"2026-12-04"` to `"2026-12-07"` → `toBeVisible()` for cell `"2026-12-04"` will fail
   (will fail on unfixed code).
4. **Origin shift**: Change `approved[0].origin` to `"2026-11-28"`. The old
   `toContain('"2026-11-27"')` still passes because that date appears in a window-end
   column. The fixed assertion must verify the new origin at the start of a CSV row.

**Expected Counterexamples**:

- The pending-count, CSV-length and window-end assertions fail when their values change.
- Adding a record also invalidates the saved-window label.
- The origin mutation exposes a weak assertion that can pass for the wrong column.

### Fix Checking

**Goal**: Verify that for all snapshots where the bug condition holds, the fixed assertions
derive correct expected values and pass.

**Pseudocode:**

```
FOR ALL snapshot WHERE isBugCondition(snapshot) DO
  derived_pending_count := snapshot.filter(r => r.outcome_status === "pending").length
  derived_csv_length    := snapshot.length + 1
  derived_window_end    := snapshot.filter(r => r.outcome_status === "pending")[0]
                             .target_sessions.at(-1)
  derived_origin        := snapshot[0].origin

  result := runTest_fixed(snapshot)

  ASSERT result.pendingCellCount  === derived_pending_count
  ASSERT result.csvLineCount      === derived_csv_length
  ASSERT result.windowEndVisible  === derived_window_end
  ASSERT result.csvContainsOrigin === derived_origin
END FOR
```

### Preservation Checking

**Goal**: Verify that for all assertions that do not encode outcome-status counts, the fixed
test produces the same result as the original.

**Pseudocode:**

```
FOR ALL assertion WHERE NOT isBugCondition(assertion) DO
  ASSERT originalTest(assertion) === fixedTest(assertion)
END FOR
```

**Testing Approach**: The preservation assertions are structurally identical between the
original and fixed code. A single run of the fixed test against the committed baseline
`forecasts.json` is sufficient; if those unmodified assertions pass, preservation holds.

**Test Cases**:

1. **Recharts curve counts**: Verify `toHaveCount(4)`, `toHaveCount(3)`, `toHaveCount(2)`
   are unchanged — these assert UI interaction logic.
2. **CSV header**: Verify `toContain('"Calculated at (UTC)"')` is unchanged.
3. **CSV pending format**: Verify `toContain('"pending","",""')` is unchanged.
4. **Observed-outcome display**: Verify outcome label and ridge value assertions are
   unchanged across the test.

### Unit Tests

- Run `npx playwright test browser/pages.spec.ts` against the committed
  baseline to confirm all nine tests pass with the data-driven fix in place.
- Run with a mutated `forecasts.json` (extra row, one fewer pending) to confirm the
  four previously brittle assertions adapt correctly.
- Run the remaining tests in the file to confirm no regressions.

### Property-Based Tests

- Generate random subsets of the existing 12 rows, randomly reassigning `outcome_status`
  values, and verify that `pendingRows.length` and `approved.length + 1` always match what
  the component renders.
- Generate random dates for `target_sessions` on the first pending row and verify the
  derived window-end locator always resolves to the correct cell.
- Verify that for any `approved[0].origin` value the CSV `toContain` assertion selects the
  correct date string.

### Integration Tests

- Run the full Playwright suite (`npx playwright test`) against a locally built dashboard
  served with the current `forecasts.json` to confirm end-to-end behavior.
- Verify the `check` CI workflow can be simulated end-to-end by running the spec against a
  snapshot with one more pending row and one more total row than the committed baseline.
- Verify viewport and screenshot assertions at the end of the first test are unaffected by
  the fix.
