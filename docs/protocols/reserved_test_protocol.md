# Historical reserved test, authorized December 2, 2026

The user explicitly requested: "I mean do the test now". This separately named
evaluation opens and scores the original 415 reserved pooled-test examples.
It supersedes their unscored status for this evaluation only. Original run
records retain their historical status and are not rewritten.

Before opening test responses, fix the following settings:

- Use the original pooled run `20261024T163643_pooled_b62233b3`, its exact saved
  test membership and original adjusted-price snapshot. Include all 415 rows;
  do not filter by observed outcome, date or prediction error.
- Evaluate the website's already frozen Ridge model from bundle
  `20261112T033437_prospective_121fb52e`, SHA-256
  `b9fb8225931f0f0e0ce55a6862842baa011f6b0479b0250a54294331dd34a85c`.
  This model was fitted on the 1,932 training plus 414 validation examples.
  It is not the earlier model fitted on the training partition alone.
- Compare the 5-session and 20-session historical-volatility benchmarks using
  the identical rows. Preserve all three methods, regardless of their ranking.
- Report MAE and RMSE in daily-volatility percentage points, plus signed bias.
  The target is the sample standard deviation of the next five log returns.
  No fitting, tuning, model replacement, downloads or significance claims.
- Verify original hashes, exact row identities, exclusion from frozen training,
  and all predictor/target windows independently against the raw prices. Replay
  Ridge with scalar arithmetic and check metric arithmetic independently.
- Save the plan before reading test responses, then predictions, metrics,
  verification, input/source copies and a manifest in a new run directory.
- The website's **Historic set** chart will show frozen Ridge predictions and
  observed volatility on these test dates, with zoom controls and hover values.

This is a historical random-split test, not a new future-period evaluation.
The original metadata documents shared outcome returns and future-information
overlap with training, and earlier research exposure to some historical years.
After this run, the 415 examples are evaluated/exposed and must not be described
as an untouched test for subsequent model development. They remain excluded
from the current model's fitting. The frozen 2027 study remains separate.
