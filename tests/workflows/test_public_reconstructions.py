import json

import pandas as pd
import pytest

from test_operations import environment
from test_pilot import prepared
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
