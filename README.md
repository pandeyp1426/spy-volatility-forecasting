# SPY Volatility Forecasting

Estimate the standard deviation of SPY daily returns over the **next five trading sessions**. The project compares historical-volatility benchmarks, Ridge, Random Forest and gradient boosting using reproducible historical experiments.

Ridge has lower aggregate temporal RMSE than both benchmarks, but dependence-aware uncertainty leaves its advantage over the five-session benchmark inconclusive. High-volatility underprediction remains unresolved. The 2027 model/protocol is prepared; prospective collection has not started. A [separate manual pilot](docs/pilot_forecast.md) generated and verified a forecast from the November 11, 2026 close. See [results](docs/results/uncertainty_results.md) and [the future evaluation protocol](docs/protocols/prospective_protocol.md).

The original 415 reserved historical test examples were evaluated at the user's
request on December 3, 2026 using the unchanged website model. Ridge had MAE
0.332187 pp and RMSE 0.488006 pp. The overlapping random split limits independent
forecasting claims. These examples are now evaluated/exposed and remain excluded
from fitting. See [reserved test results](docs/results/reserved_test_results.md).
The website's **Historic set** chart compares Ridge with observed volatility on
these dates, with zoom, year selection and hover values.

## Setup

**SPY Volatility Lab** shows the SPY price, the latest five-session Ridge forecast, and its two volatility benchmarks on one page. The local preview includes verified 2026 pilots. The static release shows approved records. [Dashboard setup, preview and publication](dashboard/README.md)

Run from the directory containing `pyproject.toml`. Use Python 3.12 for the pinned environment:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
```

An existing `.venv` can be used directly without activation. On the original development computer it depends on `.tools/python/`; retain that directory.

## Run

All workflows share one entry point:

```powershell
.\.venv\Scripts\python.exe -m spy_volatility --config configs/uncertainty.toml --offline
```

| Configuration | Workflow | Required local evidence |
| --- | --- | --- |
| `phase1.toml` | Chronological baseline | Cached prices; omit `--offline` for the initial download |
| `pooled.toml` | Pooled model comparison | Cached prices |
| `temporal.toml` | Annual evaluation, tuning and ablation | Named pooled run and cached prices |
| `sensitivity.toml` | Annual containment and nonoverlapping windows | Named temporal run |
| `uncertainty.toml` | Paired block-bootstrap intervals | Named temporal run |
| `prospective.toml` | Prepare frozen 2027 model/protocol | Named temporal development data |

Use `configs/<name>` in the command above. After installation, `spy-volatility` is an equivalent command; the older `spy-phase1` command remains supported. Downstream configurations reference local, ignored evidence and cannot reproduce results from a fresh clone alone. Source snapshots and parent run hashes are checked before use.

Experiments create new folders under `artifacts/runs/`; prospective preparation creates `artifacts/protocols/`. Read the printed report and status. Use successful experiment runs only; a prospective bundle must say `prepared_not_live`. Reserved test responses are not scored by routine commands. No daily scheduler or forecast logger is started.

For a single pilot using the designated frozen model and newly acquired completed-session prices:

```powershell
.\.venv\Scripts\python.exe -m spy_volatility.workflows.pilot --config configs/pilot.toml
```

This separate command creates `artifacts/pilots/`, retains unsuccessful attempts, and neither refits nor operates the 2027 evaluation. See [pilot results and offline replay](docs/pilot_forecast.md).

The [operational collector](docs/operations.md) extends the pilot with durable attempts, matured outcomes, guarded scoring and optional versioned S3 retention. For 2026 after-close forecasts, the research PC can hand collection and website publication to GitHub Actions. The formal 2027 study requires its separate retention setup.

The separate website feed runs in GitHub Actions throughout the year. Saved
forecasts move from Pending to Observed after their fifth target session closes
and the outcome passes verification. Original predictions and inputs remain
unchanged; the history CSV includes inputs, outcomes, errors and evidence IDs for
accuracy checks and future training experiments. The collector does not retrain
the model or alter the formal study.

```powershell
# Inspect readiness without issuing a forecast
.\.venv\Scripts\python.exe -m spy_volatility.workflows.operations check
# Safe offline demonstration with artificial prices and a separate journal
.\.venv\Scripts\python.exe -m spy_volatility.workflows.operations demo
# One manual collection tick; creates real evidence when data are due
.\.venv\Scripts\python.exe -m spy_volatility.workflows.operations cycle
```

Read [collection rules](docs/protocols/collection_protocol.md), [deployment and monitoring instructions](docs/operations.md), and the [technical progress summary](docs/results/automation_progress.md) before enabling anything. Formal 2027 issuance requires configured external retention; formal errors and summaries remain blocked until January 10, 2028.

## Project structure

```text
configs/                 Experiment settings
src/spy_volatility/
  application.py         Class-based workflow selection
  core/                  Data, features, targets and models
  analysis/              EDA, temporal fitting, diagnostics and Markdown results
  workflows/             Baseline, pooled, temporal and later-stage orchestration
  verification/          Independent calculation audits
  infrastructure/        Source provenance and experiment register
tests/                   Mirrors the package responsibilities
docs/
  protocols/             Research definitions and frozen rules
  results/               Findings and limitations
  archive/               Small historical evidence files used by the run register
  architecture.md        Code responsibilities and reproducibility contracts
  decision_log.md        Research decisions and completed milestones
notebooks/               Optional notebook entry points
```

`data/`, `artifacts/`, `output/`, environments and caches stay local and are ignored by Git. Keep the data and run evidence needed by later experiments. Results use Markdown, CSV/JSON and PNG plots; PDF/LaTeX generation is not part of the project.

## Verify and inspect results

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

If this Windows environment denies access to its default temporary directory, use a fresh local path with `--basetemp artifacts/test_tmp_local -p no:cacheprovider`.

Open each successful run's `results.md` where available, together with its CSV/JSON evidence and PNG plots. The [architecture guide](docs/architecture.md) explains the class-based application boundary, functional calculations, compatibility and file-retention choices. [Research decisions](docs/decision_log.md) preserve the full experimental history.
