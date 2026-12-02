# Implementation Plan

- [x] 1. Reproduce the snapshot-dependent assertions before fixing them.
  - Ran the original nine-test Playwright suite successfully against the baseline.
  - Used a temporary copy of the first test with soft assertions to expose all failures
    while still exercising the preservation checks.
  - One matured outcome: expected 5 pending cells, received 4.
  - One added forecast: the `12 saved windows` label failed, the pending count was 6,
    and the CSV contained 14 lines instead of 13.
  - Latest window end changed to `2026-12-07`: the `2026-12-04` cell was absent.
  - Latest origin changed to `2026-11-28`: the original check unexpectedly passed,
    because `2026-11-27` remained in another row's window-end column. This establishes
    a weak assertion, rather than the independent failure predicted by the original plan.
  - A combined snapshot with 13 rows and 4 pending outcomes reproduced both count defects.
  - _Requirements: 1.1, 1.2, 1.3_

- [x] 2. Verify the existing preservation assertions before applying the fix.
  - The original Recharts curve counts (4, 3, 2), observed outcome and Ridge displays,
    CSV header, pending CSV format, and responsive checks passed in the baseline
    and all five exploratory snapshots.
  - Reused the existing assertions; no duplicate or randomized property-test suite was added.
  - _Requirements: 3.1, 3.2, 3.3, 3.4_

- [x] 3. Fix `dashboard/browser/pages.spec.ts`.
  - [x] 3.1 Derive `pendingRows` and `latestPending` from `approved`.
  - [x] 3.2 Derive the pending-cell count from `pendingRows.length`.
  - [x] 3.3 Derive the window-end cell from `latestPending.target_sessions.at(-1)`.
  - [x] 3.4 Check `latest.origin` at the start of a CSV data row.
  - [x] 3.5 Derive CSV length from `approved.length + 1`.
  - [x] 3.6 Derive saved-window labels and publication-test selector totals from
    `approved.length`, adding one after the simulated publication.
  - [x] 3.7 Rerun the four individual mutations: all pass with the fixed test.
  - [x] 3.8 Run all nine browser tests with the combined 13-row, 4-pending snapshot: all pass.
  - _Requirements: 2.1, 2.2, 2.3, 3.1, 3.2, 3.3, 3.4_

- [x] 4. Complete verification and restore the original data.
  - `npm.cmd run build`: passed, including TypeScript and the release audit.
  - `npm.cmd run lint`: passed.
  - `npm.cmd test`: 8 unit tests passed.
  - `npm.cmd run test:browser`: 9 tests passed against the restored baseline after the fix.
  - Release audit after restoration: passed. Public JSON and built JSON were restored byte for byte.
  - `git diff --check`: passed.

The snapshot checks temporarily updated both the source and served forecast JSON and
their manifest SHA-256 hashes. A `finally` block restored the original bytes. This
kept browser data and the test's `approved` array consistent without weakening release
verification. Only the browser spec and these Markdown notes have lasting source changes.

The Playwright configuration has no named `chromium` project and contains nine tests,
so use `npm.cmd run test:browser` on Windows or `npm run test:browser` on Linux.
The tests retain their existing mixed observed/pending-data assumptions; these checks
do not establish behavior for arbitrary subsets or pending-table pagination.
