# Bugfix Requirements Document

## Introduction

The browser test in `dashboard/browser/pages.spec.ts` hardcodes the count of `pending` rows
expected in the forecast history data table. The `check` CI job runs against the freshly
published artifact produced by the `collect` job, so the pending count in the live
`forecasts.json` can differ from the count in the committed baseline file. On 2026-12-01 the
origin-2026-11-23 forecast had its outcome recorded as `"observed"`, leaving 4 pending rows
where the test expected 5. The same brittle assumption affects the CSV row-count assertion,
which is derived from the total number of forecasts rather than a stable structural property
of the file. The fix replaces every hardcoded count that tracks the current distribution of
`outcome_status` values with values derived dynamically from the same `forecasts.json` the
test already reads at the top of the file.

## Bug Analysis

### Current Behavior (Defect)

1.1 WHEN the pending outcome count in the published `forecasts.json` differs from the count
    in the committed baseline file THEN the test assertion
    `toHaveCount(5)` at line 28 fails with a count mismatch.

1.2 WHEN a new forecast record is added to `forecasts.json` during the same `collect` run
    THEN the test assertion `toHaveLength(13)` on the CSV lines at line 36 fails because the
    CSV now contains more rows than the hardcoded value anticipates. The first test's
    `12 saved windows` label and the publication test's `12`/`13` window and selector
    counts also become stale.

1.3 WHEN the pending rows in the live data no longer include a forecast whose
    `target_sessions` ends on `2026-12-04` THEN the assertion
    `toBeVisible()` for the cell `"2026-12-04"` at line 29 may fail even though the
    pending-filter behaviour of the component is correct.

### Expected Behavior (Correct)

2.1 WHEN the pending outcome count in the published `forecasts.json` differs from the count
    in the committed baseline file THEN the test SHALL derive the expected count with
    `approved.filter(r => r.outcome_status === "pending").length` and pass the assertion
    correctly against the actual table contents.

2.2 WHEN new forecast records are added to `forecasts.json` during a `collect` run THEN the
    test SHALL derive the expected CSV line count as
    `approved.length + 1` (one header line) and pass the assertion correctly regardless of
    how many total rows are present. Saved-window labels and selector counts SHALL also
    use `approved.length`, adding one after the publication test inserts its new record.

2.3 WHEN the test verifies a specific window-end date after applying the pending filter THEN
    the test SHALL derive that date dynamically from the first pending record in `approved`
    rather than asserting a hardcoded calendar value.

### Unchanged Behavior (Regression Prevention)

3.1 WHEN the data table shows `pending` rows after the outcome filter is applied THEN the
    test SHALL CONTINUE TO assert that only pending cells are rendered (the
    `getByRole("cell", {name: "pending", exact: true})` locator is preserved; only the
    expected count argument changes).

3.2 WHEN a CSV export is triggered THEN the test SHALL CONTINUE TO assert that the file
    contains the correct header string, the most-recent origin date, and a representative
    pending row in the expected CSV format. The origin assertion SHALL match the first
    column of a data row, so a matching date in another column cannot satisfy it.

3.3 WHEN the test asserts the count of rendered Recharts line curves after window-button
    and filter interactions THEN the test SHALL CONTINUE TO use the same fixed counts
    (those values do not depend on the outcome-status distribution).

3.4 WHEN other tests in the same spec file interact with `approved` records to verify
    observed-outcome display, selector options, or scroll behaviour THEN those tests SHALL
    CONTINUE TO exercise the same behaviour. Only the publication test's snapshot-dependent
    window and selector counts need updating; all other test blocks remain unchanged.
