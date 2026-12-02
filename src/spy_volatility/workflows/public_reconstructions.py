"""Replay explicitly approved 2026 reconstructions without issuing forecasts."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tomllib

import pandas as pd

from spy_volatility.core.data import get_snapshot
from spy_volatility.core.models import FEATURE_COLUMNS
from spy_volatility.core.outcomes import forecast_errors, realized_volatility, study_for
from spy_volatility.workflows import pilot
from spy_volatility.workflows.public_forecasts import METHODS, _pilot_replay_matches


def project(directory, record, model, identity, excluded):
    """Validate archived inputs and return public fields, with calculation time."""
    if (record.get("kind") != "retrospective_pilot_recovery"
            or record.get("status") != "recovered_and_replayed"
            or record.get("on_time_forecasts_recovered") != 0):
        raise ValueError("Expected a separately labelled retrospective recovery")
    for key in ("bundle_id", "model_sha256", "freeze_record_sha256"):
        if record["prepared"][key] != identity[key]:
            raise ValueError("Recovery uses a different frozen model or protocol")
    pilot.verify_files(directory, record["artifact_sha256"])
    if pilot.sha(directory / "model.json") != identity["model_sha256"]:
        raise ValueError("Recovery model differs from the designated model")
    prices, metadata, _ = get_snapshot(record["data_config"], directory / "snapshot", offline=True)
    acquired, calculated = pd.Timestamp(metadata["retrieved_at_utc"]), pd.Timestamp(record["completed_at_utc"])
    if (metadata.get("synthetic") or metadata["sha256"] != record["snapshot_sha256"]
            or metadata["request_settings"]["tickers"] != "SPY" or metadata["calendar"] != "NYSE"
            or acquired.tz is None or calculated.tz is None or acquired > calculated):
        raise ValueError("Recovery acquisition identity or chronology is invalid")
    saved = json.loads((directory / "recovered_windows.json").read_text(encoding="utf-8"))
    if [r["origin"] for r in saved] != record["origins"] or len(set(record["origins"])) != len(saved):
        raise ValueError("Recovery origins differ from the approved record")
    digest = pilot.sha(directory / "recovery_record.json")
    result = []
    for row in saved:
        if (row["kind"] != "retrospective_reconstruction" or row["on_time_forecast"] is not False
                or row["scientific_primary_sample_eligible"] is not False):
            raise ValueError("A reconstruction cannot claim prospective eligibility")
        f = row["forecast"]
        close = pd.Timestamp(f["scheduled_close_utc"])
        if close.tz is None or acquired <= close:
            raise ValueError("Recovery vintage must follow the historical origin")
        schedule = pilot.pilot_schedule(close + pd.Timedelta(seconds=1))
        origin = schedule.index[20].date().isoformat()
        if (origin != row["origin"] or not origin.startswith("2026-")
                or any(day.year != 2026 for day in schedule.index[21:])):
            raise ValueError("Only contained 2026 retrospective windows may be released")
        verified, _, _ = pilot.calculate(prices.reindex(schedule.index[:21]), model, schedule)
        if not _pilot_replay_matches(verified, f):
            raise ValueError("Retrospective forecast replay mismatch")
        public = {"id": hashlib.sha256(f"retrospective:{digest}:{origin}".encode()).hexdigest(),
                  "origin": origin, "target_sessions": f["target_sessions"],
                  "calculated_at_utc": calculated.isoformat(), "acquired_at_utc": acquired.isoformat(),
                  "scheduled_close_utc": close.isoformat(), "study": "retrospective_2026",
                  "timing": "retrospective", "validation": "verified", "source": "Yahoo Finance via yfinance",
                  "model_id": identity["bundle_id"], "outcome_status": "pending",
                  "predictions_pct": {name: 100*f["predictions"][key] for name,key in METHODS.items()},
                  "predictors": {name: f["features"][name] for name in FEATURE_COLUMNS}}
        if "outcome" in row:
            if row.get("outcome_role") != "retrospective_snapshot_not_original_timely_label":
                raise ValueError("Recovery outcome is not labelled retrospective")
            observed = realized_volatility(prices.reindex(schedule.index[20:]), schedule.index[20:],
                                           schedule.market_close.iloc[-1], acquired)
            if observed != row["outcome"]:
                raise ValueError("Retrospective outcome replay mismatch")
            errors = forecast_errors(f, observed["observed_volatility"], calculated)["errors"]
            public["outcome"] = {"observed_pct": 100*observed["observed_volatility"],
                                 "acquired_at_utc": acquired.isoformat(),
                                 "signed_error_pp": {name:errors[key]["signed_error_pp"] for name,key in METHODS.items()},
                                 "absolute_error_pp": {name:errors[key]["absolute_error_pp"] for name,key in METHODS.items()}}
            public["outcome_status"] = "observed"
        # An original always wins, regardless of whether it was late. No journal
        # event is overwritten and these rows never enter operational scoring.
        if origin not in excluded:
            result.append(public)
    return result


def read_reconstructions(root: Path, excluded=()):
    config_path = root / "configs/public_reconstructions.toml"
    if not config_path.exists():
        return []
    config = tomllib.loads(config_path.read_text(encoding="utf-8"))
    if config.get("schema_version") != 1 or set(config) != {"schema_version", "recoveries"}:
        raise ValueError("Unknown reconstruction release policy")
    operations = tomllib.loads((root / "configs/operations.toml").read_text(encoding="utf-8"))
    prepared = operations["prepared"]
    model, identity = pilot.load_prepared(root / prepared["bundle"], prepared)
    results, seen = [], set(excluded)
    for approval in config["recoveries"]:
        if set(approval) != {"path", "record_sha256"}:
            raise ValueError("Unknown reconstruction approval fields")
        directory = (root / approval["path"]).resolve()
        evidence_root = (root / "artifacts/recovered_pilot_data").resolve()
        if directory == evidence_root or not directory.is_relative_to(evidence_root):
            raise ValueError("Recovery must belong to the separate recovery archive")
        pilot.verify_files(directory, {"recovery_record.json": approval["record_sha256"]})
        record = json.loads((directory / "recovery_record.json").read_text(encoding="utf-8"))
        rows = project(directory, record, model, identity, seen)
        seen.update(r["origin"] for r in rows)
        results.extend(rows)
    return results


def mature_reconstructions(rows, vintages):
    """Complete pending retrospective windows from replayed private vintages.

    The original reconstruction is immutable. The first suitable verified
    vintage supplies its outcome, never a new prediction or issuance time.
    """
    result = [dict(row) for row in rows]
    pending = []
    for row in result:
        if row["study"] != "retrospective_2026" or study_for(row["origin"], row["target_sessions"]) != "pilot_2026":
            raise ValueError("Only 2026 retrospective outcomes may mature here")
        if row["outcome_status"] != "pending":
            continue
        schedule = pilot.pilot_schedule(pd.Timestamp(row["scheduled_close_utc"]) + pd.Timedelta(seconds=1))
        sessions = pd.DatetimeIndex([row["origin"], *row["target_sessions"]])
        if not sessions.equals(schedule.index[20:]):
            raise ValueError("Reconstruction outcome targets differ from the calendar")
        pending.append((row, sessions, schedule.market_close.iloc[-1]))
    if not pending:
        return result
    for prices, acquired in vintages:
        instant = pd.Timestamp(acquired)
        for row, sessions, close in pending:
            if row["outcome_status"] != "pending" or instant <= close or not sessions.isin(prices.index).all():
                continue
            observed = realized_volatility(prices.reindex(sessions), sessions, close, instant)["observed_volatility"]
            forecast = {"forecast_session": row["origin"], "target_sessions": row["target_sessions"],
                        "predictions": {key: row["predictions_pct"][name] / 100 for name, key in METHODS.items()}}
            errors = forecast_errors(forecast, observed, instant)["errors"]
            row["outcome"] = {"observed_pct": 100 * observed, "acquired_at_utc": instant.isoformat(),
                              "signed_error_pp": {name: errors[key]["signed_error_pp"] for name, key in METHODS.items()},
                              "absolute_error_pp": {name: errors[key]["absolute_error_pp"] for name, key in METHODS.items()}}
            row["outcome_status"] = "observed"
        if all(row["outcome_status"] == "observed" for row, _, _ in pending):
            break
    return result
