"""Explicitly authorized historical test of the already frozen website model.

Offline, no fitting, no changes to original experiments or the deployed model.
Routine collection and research commands never invoke this module.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import shutil
import statistics
import tomllib
from uuid import uuid4

import numpy as np
import pandas as pd

from spy_volatility.core.models import FEATURE_COLUMNS, TARGET_COLUMN, model_frame
from spy_volatility.workflows.prospective import predict_frozen


POOLED = "20261024T163643_pooled_b62233b3"
METHODS = {"5": "baseline_5", "20": "baseline", "Ridge": "ridge"}
IDENTITIES = ["forecast_date", "row_id", "session_number", "target_start", "target_end"]
LIMITATION = "Historical random split with overlapping training/test return windows; not an independent future-period test."


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def metrics(predicted, observed) -> dict:
    prediction, target = np.asarray(predicted, float), np.asarray(observed, float)
    require(prediction.ndim == target.ndim == 1 and prediction.shape == target.shape
            and len(target) > 0, "Metrics require nonempty matching vectors")
    require(np.isfinite(prediction).all() and np.isfinite(target).all(), "Nonfinite test value")
    errors = 100.0 * (prediction - target)
    result = {"n": len(target), "mae_pp": float(np.abs(errors).mean()),
              "rmse_pp": float(np.sqrt(np.mean(errors ** 2))), "bias_pp": float(errors.mean())}
    scalar = [100.0 * (float(p) - float(y)) for p, y in zip(prediction, target, strict=True)]
    expected = [statistics.mean(map(abs, scalar)),
                math.sqrt(statistics.mean(e * e for e in scalar)), statistics.mean(scalar)]
    np.testing.assert_allclose([result[k] for k in ("mae_pp", "rmse_pp", "bias_pp")],
                               expected, rtol=1e-12, atol=1e-14)
    return result


def window_values(prices: list[float], origin: int) -> list[float]:
    require(20 <= origin and origin + 5 < len(prices), "Incomplete historical window")
    values = prices[origin - 20:origin + 6]
    require(all(math.isfinite(p) and p > 0 for p in values), "Invalid adjusted price")
    returns = [math.log(b / a) for a, b in zip(values[:-1], values[1:], strict=True)]
    history, future = returns[:20], returns[20:]
    return [history[-1], statistics.stdev(history[-5:]), statistics.stdev(history[-10:]),
            statistics.stdev(history), math.fsum(history[-5:]), statistics.stdev(future)]


def evaluate(archive_root: Path, output_root: Path) -> dict:
    repo = Path(__file__).resolve().parents[3]
    now = datetime.now(timezone.utc)
    run_id = now.strftime("%Y%m%dT%H%M%S") + "_reserved_test_" + uuid4().hex[:8]
    output = output_root.resolve() / run_id
    output.mkdir(parents=True, exist_ok=False)
    prepared = tomllib.loads((repo / "configs/operational.toml").read_text(encoding="utf-8"))["prepared"]
    plan = {"run_id": run_id, "started_at_utc": now.isoformat(), "status": "planned",
            "authorization": 'User: "I mean do the test now" (December 2, 2026, America/Chicago)',
            "experiment": "historical_reserved_test", "source_pooled_run": POOLED,
            "prepared": prepared, "expected_test_rows": 415, "expected_training_rows": 2346,
            "methods": list(METHODS), "metrics": ["mae_pp", "rmse_pp", "bias_pp"],
            "models_refitted": False, "limitation": LIMITATION,
            "protocol_sha256": sha(repo / "docs/protocols/reserved_test_protocol.md")}
    # Written before the first access to the reserved response matrix.
    write_json(output / "evaluation_plan.json", plan)
    record = {**plan, "status": "running", "reserved_responses_read": False,
              "test_evaluated": False, "future_period_evaluated": False}
    write_json(output / "run_record.json", record)
    watched: dict[Path, str] = {}

    def preserve(path: Path, name: str, expected: str | None = None) -> Path:
        digest = sha(path)
        require(expected is None or digest == expected, f"Hash mismatch: {name}")
        destination = output / "inputs" / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, destination)
        require(sha(destination) == digest, f"Copy mismatch: {name}")
        watched[path] = digest
        return destination

    try:
        pooled = archive_root / "artifacts/runs" / POOLED
        bundle = archive_root / prepared["bundle"]
        freeze = json.loads(preserve(bundle / "freeze_record.json", "freeze_record.json",
                                     prepared["freeze_record_sha256"]).read_text())
        parent = json.loads(preserve(pooled / "run_record.json", "pooled_record.json").read_text())
        require(parent["status"] == "success" and parent["run_id"] == POOLED, "Invalid pooled parent")
        model = json.loads(preserve(bundle / "model.json", "model.json", prepared["model_sha256"]).read_text())
        require(model["n_training_rows"] == 2346 and model["refit"] is False, "Unexpected frozen model")
        for name in ("training_identities.csv", "inputs/source_split_assignments.csv"):
            preserve(bundle / name, "bundle/" + name, freeze["artifact_sha256"][name])
        for name in ("split_assignments.csv", "reserved/test_metadata.csv"):
            preserve(pooled / name, "pooled/" + name, parent["artifact_sha256"][name])
        assignments = pd.read_csv(output / "inputs/pooled/split_assignments.csv")
        require(set(assignments.partition) == {"train", "validation", "test"}, "Unexpected split roles")
        require(assignments.row_id.is_unique and assignments.forecast_date.is_unique, "Duplicate split identity")
        pd.testing.assert_frame_equal(assignments, pd.read_csv(output / "inputs/bundle/inputs/source_split_assignments.csv"))
        test_ids = assignments.loc[assignments.partition.eq("test"), IDENTITIES].reset_index(drop=True)
        training = pd.read_csv(output / "inputs/bundle/training_identities.csv")[IDENTITIES]
        allowed = assignments.loc[~assignments.partition.eq("test"), IDENTITIES].reset_index(drop=True)
        pd.testing.assert_frame_equal(training, allowed)
        require(len(test_ids) == 415 and len(training) == 2346, "Unexpected sample counts")
        require(set(test_ids.row_id).isdisjoint(training.row_id), "Test rows entered frozen training")
        pd.testing.assert_frame_equal(test_ids, pd.read_csv(output / "inputs/pooled/reserved/test_metadata.csv")[IDENTITIES])
        raw_path = archive_root / parent["config"]["paths"]["snapshot_dir"] / "raw.csv"
        preserve(raw_path, "raw.csv", parent["snapshot_sha256"])
        record["reserved_responses_read"] = True
        write_json(output / "run_record.json", record)
        matrix_path = preserve(pooled / "reserved/test_matrix.csv", "test_matrix.csv",
                               parent["artifact_sha256"]["reserved/test_matrix.csv"])
        test = model_frame(pd.read_csv(matrix_path, index_col="forecast_date", parse_dates=["forecast_date"],
                                       float_precision="round_trip"))
        require(list(test.index.strftime("%Y-%m-%d")) == test_ids.forecast_date.tolist(), "Test dates differ")
        raw = pd.read_csv(output / "inputs/raw.csv", float_precision="round_trip")
        prices = raw["Adj Close"].tolist()
        reconstructed = []
        for row in test_ids.itertuples(index=False):
            origin = int(row.session_number)
            require(raw.Date.iloc[origin] == row.forecast_date
                    and raw.Date.iloc[origin + 1] == row.target_start
                    and raw.Date.iloc[origin + 5] == row.target_end, "Target session mismatch")
            reconstructed.append(window_values(prices, origin))
        np.testing.assert_allclose(test.to_numpy(), reconstructed, rtol=1e-10, atol=1e-13)
        predictions = predict_frozen(model, test.loc[:, list(FEATURE_COLUMNS)])
        scalar_ridge = [max(0.0, model["ridge_intercept"] + math.fsum(
            (float(x) - mean) / scale * weight for x, mean, scale, weight in zip(
                values[:5], model["scaler_mean"], model["scaler_scale"], model["ridge_coefficients"], strict=True)))
            for values in reconstructed]
        np.testing.assert_allclose(predictions.ridge, scalar_ridge, rtol=1e-10, atol=1e-13)
        scores = [{"model": label, **metrics(predictions[key], test[TARGET_COLUMN])}
                  for label, key in METHODS.items()]
        result_rows = test_ids.copy()
        result_rows["observed_pct"] = 100.0 * test[TARGET_COLUMN].to_numpy()
        for label, key in METHODS.items():
            column = {"5": "hv5", "20": "hv20", "Ridge": "ridge"}[label]
            result_rows[column + "_pct"] = 100.0 * predictions[key].to_numpy()
            result_rows[column + "_error_pp"] = result_rows[column + "_pct"] - result_rows.observed_pct
        result_rows.to_csv(output / "predictions.csv", index=False)
        pd.DataFrame(scores).to_csv(output / "metrics.csv", index=False)
        training_returns = {int(s) + k for s in training.session_number for k in range(1, 6)}
        overlap = sum(any(int(s) + k in training_returns for k in range(1, 6)) for s in test_ids.session_number)
        for path, digest in watched.items():
            require(sha(path) == digest, f"Source changed during evaluation: {path.name}")
        verification = {"passed": True, "rows_checked": len(test), "test_training_identities_disjoint": True,
                        "all_input_hashes_verified": True, "original_sources_unchanged": True,
                        "all_features_and_targets_verified_against_raw_prices": True,
                        "scalar_ridge_replay_passed": True, "independent_metrics_passed": True,
                        "test_rows_sharing_outcome_returns_with_training": overlap, "models_refitted": False}
        write_json(output / "calculation_verification.json", verification)
        public = {"run_id": run_id, "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
                  "n": len(test), "first_date": test_ids.forecast_date.iloc[0], "last_date": test_ids.forecast_date.iloc[-1],
                  "model_sha256": prepared["model_sha256"], "limitation": LIMITATION, "metrics": scores,
                  "rows": result_rows[["forecast_date", "target_start", "target_end", "ridge_pct", "observed_pct"]].to_dict("records")}
        write_json(output / "public_result.json", public)
        (output / "historicSet.ts").write_text(
            "// Generated by spy_volatility.workflows.reserved_test; see docs/results/reserved_test_results.md.\n"
            + "export const historicSet = " + json.dumps(public, indent=2, allow_nan=False) + ";\n", encoding="utf-8")
        lines = ["# Historical reserved test results", "", f"Run: `{run_id}`. All 415 original test examples; no refitting.", "",
                 "| Model | N | MAE (pp) | RMSE (pp) | Signed bias (pp) |", "| --- | ---: | ---: | ---: | ---: |"]
        lines += [f"| {s['model']} | {s['n']} | {s['mae_pp']:.6f} | {s['rmse_pp']:.6f} | {s['bias_pp']:+.6f} |" for s in scores]
        lines += ["", LIMITATION, "", f"{overlap}/415 test outcomes share returns with frozen training outcomes.", "",
                  "These test examples are now evaluated/exposed. They remain excluded from the frozen model's training.",
                  "The frozen 2027 study remains separate. Original run records are unchanged.", "",
                  "Verification passed: source hashes, exact membership, raw-price windows, scalar model replay and metrics."]
        (output / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        for path in (Path(__file__), repo / "src/spy_volatility/workflows/prospective.py",
                     repo / "src/spy_volatility/core/models.py", repo / "docs/protocols/reserved_test_protocol.md"):
            destination = output / "source" / path.name
            destination.parent.mkdir(exist_ok=True)
            shutil.copyfile(path, destination)
        record.update(status="success", test_evaluated=True, calculation_verification_passed=True,
                      finished_at_utc=public["evaluated_at_utc"], metrics=scores,
                      artifact_sha256={str(p.relative_to(output)).replace("\\", "/"): sha(p)
                                       for p in sorted(output.rglob("*")) if p.is_file() and p.name != "run_record.json"})
        write_json(output / "run_record.json", record)
        return {"run_id": run_id, "output_dir": str(output), "metrics": scores, "verification": verification}
    except Exception as exc:
        record.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        write_json(output / "run_record.json", record)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-root", type=Path, required=True, help="Checkout containing original private research artifacts")
    parser.add_argument("--output-root", type=Path, default=Path("artifacts/runs"))
    args = parser.parse_args()
    print(json.dumps(evaluate(args.archive_root.resolve(), args.output_root), indent=2))


if __name__ == "__main__":
    main()
