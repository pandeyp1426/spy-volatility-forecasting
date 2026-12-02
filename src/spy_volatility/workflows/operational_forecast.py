"""Continuous website predictions and outcomes; no research journal writes.

Reuse the frozen-model acquisition and independent replay pipeline. Each origin
keeps its first successful forecast and actual issue time, even after a delayed
cloud invocation. The five future exchange sessions may cross a calendar year.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import tomllib

import pandas as pd

from spy_volatility.workflows import operational_outcomes, pilot

ARCHIVE = Path("artifacts/operational_forecasts")
METHODS = {"ridge": "ridge", "hv5": "baseline_5", "hv20": "baseline"}


def service_status(rows, *, now=None):
    schedule = pilot.pilot_schedule(now or datetime.now(timezone.utc))
    expected = schedule.index[20].date().isoformat()
    latest = max((row["origin"] for row in rows), default=None)
    return {"status": "current" if latest == expected else "waiting_for_prices",
            "expected_origin": expected, "latest_origin": latest,
            "next_update_after_utc": (schedule.market_close.iloc[21] + pd.Timedelta(minutes=5)).isoformat()}


def _waiting_for_prices(record, origin):
    error = record.get("error", {})
    if error.get("type") == "DownloadError":
        return True
    audit_path = Path(record["output_dir"]) / "data_audit.json"
    if error.get("type") != "DataAuditError" or not audit_path.is_file():
        return False
    audit = json.loads(audit_path.read_bytes())
    delayed = set(audit.get("missing_price_dates", []) + audit.get("missing_sessions", []))
    allowed = {"Missing adjusted prices are present.", "Nonfinite adjusted prices are present.",
               "Expected exchange trading sessions are missing."}
    # Only the not-yet-available final session is a routine provider delay.
    # Historical gaps, infinity, nonpositive prices and other audit defects fail.
    return (bool(delayed) and all(day[:10] == origin for day in delayed)
            and set(audit["errors"]).issubset(allowed)
            and set(audit.get("nonfinite_price_dates", [])).issubset(delayed))


def _index(root):
    path = root / ARCHIVE / "index.json"
    if not path.exists():
        return {"schema_version": 1, "forecasts": {}, "outcomes": {}}
    result = json.loads(path.read_bytes())
    if result.get("schema_version") != 1 or not isinstance(result.get("forecasts"), dict):
        raise ValueError("Invalid operational forecast index")
    result.setdefault("outcomes", {})
    if not isinstance(result["outcomes"], dict) or not result["outcomes"].keys() <= result["forecasts"].keys():
        raise ValueError("Operational outcomes must link to indexed forecasts")
    return result


def _row(root, origin, entry, config):
    archive = (root / ARCHIVE).resolve()
    directory = (archive / entry["path"]).resolve()
    if not directory.is_relative_to(archive / "runs"):
        raise ValueError("Operational evidence must belong to its separate archive")
    digest = entry["sha256"]
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Invalid operational record digest")
    pilot.verify_files(directory, {"pilot_record.json": digest})
    record = json.loads((directory / "pilot_record.json").read_bytes())
    if (record["config"]["prepared"] != config["prepared"]
            or record["config"]["paths"] != config["paths"]
            or record.get("is_2027_evaluation") is not False
            or record.get("prospective_on_time_claim") is not False
            or record["data"].get("synthetic")):
        raise ValueError("Operational feed requires its designated live, non-study evidence")
    replay = pilot.replay(directory, bundle=root / config["prepared"]["bundle"], tolerate_ridge_roundoff=True)
    forecast = replay["forecast"]
    if forecast["forecast_session"] != origin:
        raise ValueError("Operational origin differs from replayed evidence")
    schedule = pilot.pilot_schedule(datetime.fromisoformat(record["selection_time_utc"]))
    return {"id": digest, "origin": origin, "target_sessions": forecast["target_sessions"],
            "issued_at_utc": record["created_at_utc"],
            "acquired_at_utc": record["data"]["retrieved_at_utc"],
            "scheduled_close_utc": forecast["scheduled_close_utc"],
            "next_update_after_utc": (schedule.market_close.iloc[21] + pd.Timedelta(minutes=5)).isoformat(),
            "study": "operational", "timing": "operational", "validation": "verified",
            "source": "Yahoo Finance via yfinance", "model_id": record["prepared"]["bundle_id"],
            "predictions_pct": {name: 100 * forecast["predictions"][key] for name, key in METHODS.items()},
            "predictors": forecast["features"], "outcome_status": "pending"}


def read_rows(root: Path) -> list[dict]:
    root = Path(root).resolve()
    index = _index(root)
    entries = index["forecasts"]
    if not entries:
        return []
    config = tomllib.loads((root / "configs/operational.toml").read_text(encoding="utf-8"))
    rows = [_row(root, origin, entry, config) for origin, entry in sorted(entries.items(), reverse=True)]
    for row in rows:
        if row["origin"] in index["outcomes"]:
            row["outcome"] = operational_outcomes.read(root / ARCHIVE, index["outcomes"][row["origin"]], row)
            row["outcome_status"] = "observed"
    return rows


def _save_index(archive, index):
    staged = archive / "index.tmp"
    pilot.write_json(staged, index)
    staged.replace(archive / "index.json")


def read_vintages(root: Path):
    """Expose replayed input prices for already-approved retrospective windows."""
    root = Path(root).resolve()
    entries = _index(root)["forecasts"]
    if not entries:
        return
    config = tomllib.loads((root / "configs/operational.toml").read_text(encoding="utf-8"))
    for origin, entry in entries.items():
        _row(root, origin, entry, config)
        directory = root / ARCHIVE / entry["path"]
        record = json.loads((directory / "pilot_record.json").read_bytes())
        prices, metadata, _ = pilot.get_snapshot(record["data_config"], directory / "snapshot", offline=True)
        yield prices, metadata["retrieved_at_utc"]


def _collect_forecast(root, archive, config_path, config, index, origin):
    if origin in index["forecasts"]:
        row = _row(root, origin, index["forecasts"][origin], config)
        return {"status": "already_recorded", "origin": origin, "issued_at_utc": row["issued_at_utc"]}
    record = pilot.run_pilot(config_path)
    if record["status"] != "success":
        state = "waiting_for_prices" if _waiting_for_prices(record, origin) else "failed"
        return {"status": state, "origin": origin, "error": record.get("error")}
    # Selection may cross a close. Keep the actual origin and first issue time.
    origin = record["forecast"]["forecast_session"]
    directory = Path(record["output_dir"])
    entry = {"path": directory.relative_to(archive).as_posix(),
             "sha256": pilot.sha(directory / "pilot_record.json")}
    row = _row(root, origin, entry, config)
    if origin not in index["forecasts"]:
        index["forecasts"][origin] = entry
        _save_index(archive, index)
    return {"status": "forecast_created", "origin": origin,
            "issued_at_utc": row["issued_at_utc"], "target_sessions": row["target_sessions"]}


def collect(root: Path, *, now=None) -> dict:
    # Imported here to avoid a cycle through hosted_pilot/public_forecasts.
    from spy_volatility.workflows.pilot_service import exclusive

    root = Path(root).resolve()
    archive = root / ARCHIVE
    archive.mkdir(parents=True, exist_ok=True)
    config_path = root / "configs/operational.toml"
    config = tomllib.loads(config_path.read_text(encoding="utf-8"))
    if config["paths"]["output_dir"] != (ARCHIVE / "runs").as_posix():
        raise ValueError("Operational forecasts require their separate output directory")
    with exclusive(archive / "worker.lock"):
        selected = now or datetime.now(timezone.utc)
        schedule = pilot.pilot_schedule(selected)
        origin = schedule.index[20].date().isoformat()
        index = _index(root)
        result = _collect_forecast(root, archive, config_path, config, index, origin)
        result.update(new_forecasts=int(result["status"] == "forecast_created"), new_outcomes=0, outcome_attempts=[])
        # Outcomes must keep progressing even on a duplicate-origin or delayed-price tick.
        for row in read_rows(root):
            if row["outcome_status"] == "observed":
                continue
            close = operational_outcomes.schedule_for(row).market_close.iloc[-1]
            if pd.Timestamp(selected) <= close:
                continue
            record = operational_outcomes.acquire(archive, row)
            if record["status"] != "success":
                state = "waiting_for_prices" if _waiting_for_prices(record, row["target_sessions"][-1]) else "failed"
                result["outcome_attempts"].append({"origin": row["origin"], "status": state, "error": record["error"]})
                if state == "failed":
                    result["status"] = "failed"
                continue
            directory = Path(record["output_dir"])
            entry = {"path": directory.relative_to(archive).as_posix(),
                     "sha256": pilot.sha(directory / "outcome_record.json")}
            operational_outcomes.read(archive, entry, row)
            index["outcomes"][row["origin"]] = entry
            _save_index(archive, index)
            result["new_outcomes"] += 1
        return result
