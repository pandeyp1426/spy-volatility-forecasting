import json

import pandas as pd
import pytest

from test_operations import environment
from test_pilot import prepared
from test_operational_forecast import operational
from spy_volatility.core.outcomes import realized_volatility
from spy_volatility.workflows import pilot, public_reconstructions as recovery


@pytest.fixture
def archive(environment):
    worker, market, _ = environment
    worker.check()
    market.instant = pd.Timestamp("2026-11-28T21:00Z")
    directory = worker.root / "artifacts/recovered_pilot_data/artificial"
    directory.mkdir(parents=True)
    settings = {"ticker": "SPY", "calendar": "NYSE", "start": "2026-10-15", "end": "2026-11-28"}
    prices, metadata, _ = market.acquire(settings, directory / "snapshot")
    # This isolated fixture exercises the public live-vintage guard. It is
    # never copied into a production journal, release or retained package.
    metadata["synthetic"] = False
    pilot.write_json(directory / "snapshot/metadata.json", metadata)
    (directory / "model.json").write_bytes((worker.bundle / "model.json").read_bytes())
    rows = []
    for origin in ("2026-11-12", "2026-11-20"):
        close = worker.calendar.loc[origin].market_close
        schedule = pilot.pilot_schedule(close + pd.Timedelta(seconds=1))
        f, _, _ = pilot.calculate(prices.reindex(schedule.index[:21]), worker.model, schedule)
        row = {"origin":origin, "kind":"retrospective_reconstruction", "on_time_forecast":False,
               "scientific_primary_sample_eligible":False, "forecast":f}
        if schedule.market_close.iloc[-1] < market.instant:
            row["outcome"] = realized_volatility(prices.reindex(schedule.index[20:]), schedule.index[20:],
                                                 schedule.market_close.iloc[-1], market.instant)
            row["outcome_role"] = "retrospective_snapshot_not_original_timely_label"
        rows.append(row)
    record = {"kind":"retrospective_pilot_recovery", "status":"recovered_and_replayed", "on_time_forecasts_recovered":0,
              "prepared":worker.identity, "data_config":settings, "snapshot_sha256":metadata["sha256"],
              "completed_at_utc":market.instant.isoformat(), "origins":[r["origin"] for r in rows]}
    def seal():
        pilot.write_json(directory / "recovered_windows.json", rows)
        record["artifact_sha256"] = {name:pilot.sha(directory / name) for name in (
            "model.json", "recovered_windows.json", "snapshot/raw.csv", "snapshot/metadata.json")}
        pilot.write_json(directory / "recovery_record.json", record)
        (worker.root / "configs/public_reconstructions.toml").write_text(
            'schema_version=1\n[[recoveries]]\npath="artifacts/recovered_pilot_data/artificial"\n'
            f'record_sha256="{pilot.sha(directory / "recovery_record.json")}"\n')
    seal()
    return worker, directory, rows, record, seal


def test_recovery_replays_mature_outcomes_and_preserves_original_precedence(archive):
    worker, _, _, _, _ = archive
    rows = recovery.read_reconstructions(worker.root)
    assert len(rows) == 2
    assert rows[0]["outcome_status"] == "observed" and rows[1]["outcome_status"] == "pending"
    assert all(r["study"] == "retrospective_2026" and r["timing"] == "retrospective" for r in rows)
    assert all("issued_at_utc" not in r and r["calculated_at_utc"] == "2026-11-28T21:00:00+00:00" for r in rows)
    assert [r["origin"] for r in recovery.read_reconstructions(worker.root, {"2026-11-20"})] == ["2026-11-12"]
    assert not (worker.store_path / "journal.sqlite3").exists()


@pytest.mark.parametrize("corruption", ["changed_file", "prediction", "prospective_alias", "formal_origin", "future_outcome"])
def test_recovery_rejects_tampering_and_false_timing(archive, corruption):
    worker, directory, rows, record, seal = archive
    if corruption == "changed_file":
        (directory / "recovered_windows.json").write_text("[]")
    else:
        if corruption == "prediction":
            rows[0]["forecast"]["predictions"]["ridge"] += .01
        elif corruption == "prospective_alias":
            rows[0]["scientific_primary_sample_eligible"] = True
        elif corruption == "formal_origin":
            rows[0]["origin"] = "2027-01-04"
            record["origins"][0] = "2027-01-04"
        else:
            metadata = json.loads((directory / "snapshot/metadata.json").read_text())
            metadata["retrieved_at_utc"] = "2026-11-18T21:05:00Z"
            pilot.write_json(directory / "snapshot/metadata.json", metadata)
        seal()
    with pytest.raises(ValueError):
        recovery.read_reconstructions(worker.root)


def test_retrospective_pending_outcome_uses_first_complete_mature_vintage(archive):
    worker, _, _, _, _ = archive
    from spy_volatility.workflows.operations_demo import SyntheticMarket
    prices = SyntheticMarket().prices
    rows = recovery.read_reconstructions(worker.root)
    pending = rows[1]
    close = worker.calendar.loc[pending["target_sessions"][-1]].market_close
    assert recovery.mature_reconstructions(rows, [(prices, close.isoformat())]) == rows
    acquired = (close + pd.Timedelta(minutes=5)).isoformat()
    # An incomplete snapshot cannot provide a placeholder observation.
    assert recovery.mature_reconstructions(rows, [(prices.drop(pending["target_sessions"][2]), acquired)]) == rows
    completed = recovery.mature_reconstructions(rows, [(prices, acquired), (prices * 2, acquired)])
    assert completed[0] == rows[0]
    assert completed[1]["outcome_status"] == "observed"
    assert completed[1]["outcome"]["acquired_at_utc"] == acquired
    assert pending["outcome_status"] == "pending" and "outcome" not in pending
    assert {key: value for key, value in completed[1].items() if key not in ("outcome", "outcome_status")} == {
        key: value for key, value in pending.items() if key != "outcome_status"}
    assert recovery.mature_reconstructions(completed, [(prices * 3, acquired)]) == completed
    with pytest.raises(ValueError, match="Only 2026"):
        recovery.mature_reconstructions([{**pending, "study": "formal_2027"}], [])


def test_public_export_matures_recovery_from_replayed_later_forecast(archive):
    from spy_volatility.workflows import operations, public_forecasts
    from spy_volatility.workflows.operations_demo import SyntheticMarket
    old, directory, _, _, _ = archive
    market = SyntheticMarket("2026-11-30T21:05:00Z")
    def fixture_provider(settings, output):
        prices, metadata, audit = market.acquire(settings, output)
        metadata["synthetic"] = False  # Isolated temporary fixture only.
        pilot.write_json(output / "metadata.json", metadata)
        return prices, metadata, audit
    worker = operations.Operations(old.config_path, clock=market.now, acquire=fixture_provider)
    (worker.root / "configs/public_forecasts.toml").write_text(
        'schema_version=1\nautomatic_2026_pilots=true\nautomatic_2026_outcomes=true\n')
    forecast = worker.execute("forecast")[0]
    assert forecast["kind"] == "forecast", forecast
    original = pilot.sha(directory / "recovery_record.json")
    rows = public_forecasts.read_forecasts(worker.root)
    assert rows[0]["origin"] == "2026-11-30" and rows[0]["outcome_status"] == "pending"
    recovered = next(row for row in rows if row["origin"] == "2026-11-20")
    assert recovered["outcome_status"] == "observed" and recovered["study"] == "retrospective_2026"
    assert recovered["outcome"]["acquired_at_utc"] == market.instant.isoformat()
    assert recovered["calculated_at_utc"] == "2026-11-28T21:00:00+00:00"
    assert pilot.sha(directory / "recovery_record.json") == original


def test_november_23_outcome_uses_cloud_prices_without_research_forecasts(operational, monkeypatch):
    from spy_volatility.workflows import operational_forecast as feed, public_forecasts
    root, clock, _ = operational
    feed.collect(root, now=clock["instant"])
    cloud_row, = feed.read_rows(root)
    schedule = pilot.pilot_schedule(pd.Timestamp("2026-11-23T21:01Z"))
    retrospective = {**cloud_row, "id": "b" * 64, "origin": "2026-11-23",
        "study": "retrospective_2026", "timing": "retrospective",
        "scheduled_close_utc": schedule.market_close.iloc[20].isoformat(),
        "target_sessions": schedule.index[21:].strftime("%Y-%m-%d").tolist(),
        "calculated_at_utc": "2026-11-28T21:00:00Z"}
    retrospective.pop("issued_at_utc")
    retrospective.pop("next_update_after_utc")
    monkeypatch.setattr(recovery, "read_reconstructions", lambda *args: [retrospective])
    policy = root / "configs/public_forecasts.toml"
    policy.write_text('schema_version=1\nautomatic_2026_outcomes=true\n')
    rows = public_forecasts.read_forecasts(root)
    observed = rows[-1]
    assert observed["origin"] == "2026-11-23" and observed["target_sessions"][-1] == "2026-12-01"
    assert observed["outcome_status"] == "observed"
    prices, acquired = next(feed.read_vintages(root))
    expected = realized_volatility(prices.reindex(schedule.index[20:]), schedule.index[20:],
        schedule.market_close.iloc[-1], pd.Timestamp(acquired))
    assert observed["outcome"]["observed_pct"] == 100 * expected["observed_volatility"]
    assert observed["predictions_pct"] == retrospective["predictions_pct"]
    assert observed["calculated_at_utc"] == retrospective["calculated_at_utc"]
    assert "issued_at_utc" not in observed
    clock["instant"] = pd.Timestamp("2026-12-02T21:07Z")
    feed.collect(root, now=clock["instant"])
    assert public_forecasts.read_forecasts(root)[-1] == observed
    policy.write_text('schema_version=1\nautomatic_2026_outcomes=false\n')
    assert public_forecasts.read_forecasts(root)[-1]["outcome_status"] == "pending"
    assert not (root / "artifacts/operations").exists()
