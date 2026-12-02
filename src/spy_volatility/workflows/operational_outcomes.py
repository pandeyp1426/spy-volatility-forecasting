"""Immutable, replayed website outcomes, separate from the formal study journal."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from uuid import uuid4

import numpy as np
import pandas as pd

from spy_volatility.core.data import get_snapshot
from spy_volatility.core.outcomes import realized_volatility
from spy_volatility.infrastructure.provenance import copy_source, source_hashes
from spy_volatility.verification.base import ATOL, RTOL
from spy_volatility.workflows import pilot


def schedule_for(row):
    if row["study"] != "operational" or row["timing"] != "operational":
        raise ValueError("Website outcomes require separate operational forecasts")
    schedule = pilot.pilot_schedule(pd.Timestamp(row["scheduled_close_utc"]) + pd.Timedelta(seconds=1)).iloc[20:]
    if schedule.index.strftime("%Y-%m-%d").tolist() != [row["origin"], *row["target_sessions"]]:
        raise ValueError("Outcome window differs from the forecast exchange calendar")
    return schedule


def _settings(schedule):
    return {"ticker": "SPY", "calendar": "NYSE", "start": schedule.index[0].date().isoformat(),
            "end": (schedule.index[-1] + pd.Timedelta(days=1)).date().isoformat()}


def _equal(saved, actual):
    """Check all replayed fields, allowing only the existing numerical tolerance."""
    if isinstance(actual, dict):
        if not isinstance(saved, dict) or saved.keys() != actual.keys():
            raise ValueError("Outcome replay fields differ")
        for key in actual:
            _equal(saved[key], actual[key])
    elif isinstance(actual, (float, list)):
        np.testing.assert_allclose(saved, actual, rtol=RTOL, atol=ATOL)
    elif saved != actual:
        raise ValueError("Outcome replay differs from preserved evidence")


def read(archive, entry, row):
    archive = Path(archive).resolve()
    directory = (archive / entry["path"]).resolve()
    if not directory.is_relative_to(archive / "outcomes"):
        raise ValueError("Outcome evidence must belong to its separate archive")
    if not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]):
        raise ValueError("Invalid outcome record digest")
    pilot.verify_files(directory, {"outcome_record.json": entry["sha256"]})
    record = json.loads((directory / "outcome_record.json").read_bytes())
    if (record.get("kind") != "operational_outcome" or record.get("status") != "success"
            or record.get("forecast_sha256") != row["id"] or record.get("origin") != row["origin"]
            or record.get("study") != "operational" or record.get("model_fitted") is not False):
        raise ValueError("Outcome must link to its original operational forecast")
    hashes = record["artifact_sha256"]
    required = {"snapshot/raw.csv", "snapshot/metadata.json", "data_audit.json", "calendar.csv"}
    if not required.issubset(hashes) or not record["source_sha256"]:
        raise ValueError("Incomplete outcome evidence manifest")
    pilot.verify_files(directory, hashes)
    pilot.verify_files(directory / "source", {
        Path(name).relative_to("spy_volatility").as_posix(): digest
        for name, digest in record["source_sha256"].items()})
    schedule = schedule_for(row)
    saved_calendar = pd.read_csv(directory / "calendar.csv", index_col=0, parse_dates=[0, 1, 2])
    pd.testing.assert_frame_equal(saved_calendar, schedule, check_freq=False)
    settings = _settings(schedule)
    if record["data_config"] != settings:
        raise ValueError("Outcome acquisition request differs from target window")
    prices, metadata, audit = get_snapshot(settings, directory / "snapshot", offline=True)
    if (metadata.get("synthetic") or metadata != record["data"]
            or audit != json.loads((directory / "data_audit.json").read_bytes())):
        raise ValueError("Outcome acquisition provenance differs")
    start, acquired, finished = (pd.Timestamp(value) for value in
        (record["started_at_utc"], metadata["retrieved_at_utc"], record["finished_at_utc"]))
    if any(value.tz is None for value in (start, acquired, finished)) or not (
            schedule.market_close.iloc[-1] < start <= acquired <= finished):
        raise ValueError("Outcome must be acquired after the complete target window")
    calculated = realized_volatility(prices, schedule.index, schedule.market_close.iloc[-1], acquired)
    _equal(record["result"], calculated)
    observed = 100 * record["result"]["observed_volatility"]
    errors = {name: prediction - observed for name, prediction in row["predictions_pct"].items()}
    return {"observed_pct": observed, "acquired_at_utc": metadata["retrieved_at_utc"],
            "signed_error_pp": errors, "absolute_error_pp": {name: abs(error) for name, error in errors.items()}}


def acquire(archive, row):
    """Preserve every attempt; publish only a completely verified first vintage."""
    schedule = schedule_for(row)
    started = datetime.now(timezone.utc)
    if pd.Timestamp(started) <= schedule.market_close.iloc[-1]:
        raise ValueError("The full five-session target has not closed")
    directory = Path(archive) / "outcomes" / (started.strftime("%Y%m%dT%H%M%S") + "_" + uuid4().hex[:8])
    directory.mkdir(parents=True, exist_ok=False)
    record = {"kind": "operational_outcome", "status": "failed", "study": "operational",
              "origin": row["origin"], "forecast_sha256": row["id"], "model_fitted": False,
              "started_at_utc": started.isoformat(), "source_sha256": source_hashes(),
              "output_dir": str(directory), "data_config": _settings(schedule)}
    try:
        copy_source(directory / "source", record["source_sha256"])
        schedule.to_csv(directory / "calendar.csv")
        cache = Path(archive).parent / "cache/operational_yfinance"
        cache.mkdir(parents=True, exist_ok=True)
        pilot.yf.set_tz_cache_location(str(cache))
        prices, metadata, audit = get_snapshot(record["data_config"], directory / "snapshot")
        pilot.write_json(directory / "data_audit.json", audit)
        record["data"] = metadata
        record["result"] = realized_volatility(prices, schedule.index, schedule.market_close.iloc[-1],
                                                 pd.Timestamp(metadata["retrieved_at_utc"]))
        record["status"] = "success"
    except Exception as error:
        record["error"] = {"type": type(error).__name__, "message": str(error)}
        if hasattr(error, "report"):
            pilot.write_json(directory / "data_audit.json", error.report)
    record["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    record["artifact_sha256"] = {p.relative_to(directory).as_posix(): pilot.sha(p)
                               for p in sorted(directory.rglob("*")) if p.is_file()}
    pilot.write_json(directory / "outcome_record.json", record)
    return record
