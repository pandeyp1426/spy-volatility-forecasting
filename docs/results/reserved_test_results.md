# Historical reserved test results

Evaluated December 3, 2026 after the user's explicit request to run the test.
Run: `20261203T060352_reserved_test_52705046`.

The website's existing frozen Ridge model was scored on all **415 original
reserved test examples**, January 9, 2015 through December 16, 2025. It was
trained on 1,932 training plus 414 validation examples, with these 415 test
identities excluded. No model was fitted, tuned or replaced during evaluation.

| Model | N | MAE (pp) | RMSE (pp) | Signed bias (pp) |
| --- | ---: | ---: | ---: | ---: |
| 5-session | 415 | 0.402149 | 0.618781 | -0.029275 |
| 20-session | 415 | 0.375794 | 0.576093 | +0.027927 |
| Ridge | 415 | 0.332187 | 0.488006 | -0.031763 |

Errors are daily-volatility percentage points. Lower MAE and RMSE are better;
these are not percentage-accuracy scores. Ridge has the lowest errors on this
sample. All 415 test outcomes share underlying returns with training outcomes,
so this historical random split is **not an independent future-period test**.
Earlier research also inspected some historical years. No significance claim
or new model-selection decision is made from this result.

The 415 examples are now **evaluated/exposed**, not an untouched holdout for
future model development. They remain excluded from the current model's fitting.
Earlier experiment records retain their original unscored status as historical
records. The separate frozen 2027 study and daily operational feed are unchanged.

The [evaluation plan](../protocols/reserved_test_protocol.md) fixed methods,
membership and metrics before test responses were opened. Verification passed
for original hashes, exact membership, training exclusion, all six predictor and
target columns against raw prices, scalar Ridge replay and independent metric
arithmetic. Original source artifacts and model hashes are unchanged.

## Saved evidence and reproduction

Local evidence: `artifacts/runs/20261203T060352_reserved_test_52705046/` contains
the pre-evaluation plan, original input copies, source copies, `predictions.csv`,
`metrics.csv`, `calculation_verification.json`, public chart data and the hashed
run manifest. Private input archives are not included in a fresh source clone.

```powershell
$env:PYTHONPATH = 'src'
..\spy-volatility-forecasting\.venv\Scripts\python.exe -m spy_volatility.workflows.reserved_test --archive-root ..\spy-volatility-forecasting
```

Each invocation creates a separate run directory with the same fixed model and
test membership. It does not retrain, update the website or overwrite a prior
run. The published `dashboard/src/research/historicSet.ts` is the verified public
projection from the named run; it contains dates, Ridge predictions, observed
volatility and aggregate scores. The **Historic set** chart displays the same
five-session target for both lines at each prediction date.
