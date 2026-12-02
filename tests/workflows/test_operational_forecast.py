"""Cloud-feed evidence, retry and calendar checks without real market requests."""
from datetime import datetime
import json

import pandas as pd
import pytest

from test_pilot import prepared, prices_for
from spy_volatility.core import data
from spy_volatility.workflows import operational_forecast as feed, pilot


@pytest.fixture
def operational(prepared, monkeypatch):
    config, bundle = prepared
    root = config.parent.parent
    (root / "configs/operational.toml").write_text(
        config.read_text().replace('output_dir = "artifacts/pilots"',
                                   'output_dir = "artifacts/operational_forecasts/runs"'))
    current = {"instant": pd.Timestamp("2026-12-01T21:07Z")}
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return current["instant"].to_pydatetime()
    monkeypatch.setattr(pilot, "datetime", Clock)
    monkeypatch.setattr(data, "datetime", Clock)
    def download(**kwargs):
        prices = prices_for(pilot.pilot_schedule(current["instant"]))
        return pd.DataFrame({"Adj Close": prices, "Close": prices * 1.01})
    monkeypatch.setattr(data.yf, "download", download)
    return root, current, bundle


@pytest.mark.parametrize("instant,origin", [
    ("2026-11-27T18:07Z", "2026-11-27"),  # early close
    ("2026-11-30T16:00Z", "2026-11-27"),  # delayed weekend retry
    ("2026-12-01T09:50Z", "2026-11-30"),  # incident: outside research issue window
    ("2026-12-31T21:07Z", "2026-12-31"),  # targets cross the year boundary
    ("2027-01-04T21:07Z", "2027-01-04"),  # separate from the formal study
    ("2027-03-15T20:07Z", "2027-03-15"),  # daylight saving time
    ("2028-01-03T21:07Z", "2028-01-03"),
])
def test_continuous_forecasts_keep_actual_issue_time_and_five_exchange_targets(operational, instant, origin):
    root, clock, bundle = operational
    clock["instant"] = pd.Timestamp(instant)
    frozen = {p.relative_to(bundle): p.read_bytes() for p in bundle.rglob("*") if p.is_file()}
    result = feed.collect(root, now=clock["instant"])
    assert result["status"] == "forecast_created", result
    row, = feed.read_rows(root)
    assert row["origin"] == origin
    assert pd.Timestamp(row["issued_at_utc"]) == clock["instant"]
    schedule = pilot.pilot_schedule(clock["instant"])
    assert row["target_sessions"] == schedule.index[21:].strftime("%Y-%m-%d").tolist()
    assert len(row["target_sessions"]) == 5
    assert row["study"] == row["timing"] == "operational"
    assert row["outcome_status"] == "withheld" and "outcome" not in row
    assert pd.Timestamp(row["next_update_after_utc"]) > schedule.market_close.iloc[21]
    assert not (root / "artifacts/operations").exists()
    assert frozen == {p.relative_to(bundle): p.read_bytes() for p in bundle.rglob("*") if p.is_file()}


def test_retries_replay_first_forecast_without_acquisition_and_next_close_adds_one(operational, monkeypatch):
    root, clock, _ = operational
    first = feed.collect(root, now=clock["instant"])
    original = feed.read_rows(root)[0]
    download = data.yf.download
    monkeypatch.setattr(data.yf, "download", lambda **kwargs: pytest.fail("Duplicate origin must not download"))
    clock["instant"] += pd.Timedelta(hours=12)
    again = feed.collect(root, now=clock["instant"])
    assert again["status"] == "already_recorded"
    assert again["issued_at_utc"] == first["issued_at_utc"]
    assert feed.read_rows(root) == [original]
    monkeypatch.setattr(data.yf, "download", download)
    clock["instant"] = pd.Timestamp("2026-12-02T21:07Z")
    assert feed.collect(root, now=clock["instant"])["status"] == "forecast_created"
    assert [r["origin"] for r in feed.read_rows(root)] == ["2026-12-02", "2026-12-01"]
    assert feed.read_rows(root)[1] == original


def test_bad_download_keeps_previous_release_and_recovers_on_retry(operational, monkeypatch):
    root, clock, _ = operational
    feed.collect(root, now=clock["instant"])
    index = root / feed.ARCHIVE / "index.json"
    before = index.read_bytes()
    download = data.yf.download
    clock["instant"] = pd.Timestamp("2026-12-02T21:07Z")
    monkeypatch.setattr(data.yf, "download", lambda **kwargs: pd.DataFrame())
    assert feed.collect(root, now=clock["instant"])["status"] == "waiting_for_prices"
    assert index.read_bytes() == before
    monkeypatch.setattr(data.yf, "download", download)
    assert feed.collect(root, now=clock["instant"])["status"] == "forecast_created"


@pytest.mark.parametrize("position,expected", [(-1, "waiting_for_prices"), (-2, "failed")])
def test_missing_latest_price_waits_but_historical_gaps_still_fail(operational, monkeypatch, position, expected):
    root, clock, _ = operational
    feed.collect(root, now=clock["instant"])
    index = root / feed.ARCHIVE / "index.json"
    before = index.read_bytes()
    download = data.yf.download
    clock["instant"] = pd.Timestamp("2026-12-02T21:07Z")
    def incomplete(**kwargs):
        frame = download(**kwargs)
        frame.iloc[position, frame.columns.get_loc("Adj Close")] = float("nan")
        return frame
    monkeypatch.setattr(data.yf, "download", incomplete)
    result = feed.collect(root, now=clock["instant"])
    assert result["status"] == expected
    assert index.read_bytes() == before
    state = feed.service_status(feed.read_rows(root), now=clock["instant"])
    assert state["status"] == "waiting_for_prices"
    assert state["latest_origin"] == "2026-12-01" and state["expected_origin"] == "2026-12-02"
    monkeypatch.setattr(data.yf, "download", download)
    assert feed.collect(root, now=clock["instant"])["status"] == "forecast_created"
    assert feed.service_status(feed.read_rows(root), now=clock["instant"])["status"] == "current"


@pytest.mark.parametrize("difference,accepted", [(1e-14, True), (0.01, False)])
def test_cloud_replay_retains_issued_values_with_only_verified_ridge_roundoff(operational, monkeypatch, difference, accepted):
    root, clock, _ = operational
    feed.collect(root, now=clock["instant"])
    original = feed.read_rows(root)
    calculate = pilot.calculate
    def different_kernel(*args):
        result, verification, returns = calculate(*args)
        result["predictions"]["ridge"] += difference
        result["predictions"]["ridge_raw"] += difference
        return result, verification, returns
    monkeypatch.setattr(pilot, "calculate", different_kernel)
    if accepted:
        assert feed.read_rows(root) == original
    else:
        with pytest.raises(ValueError, match="Recomputed forecast differs"):
            feed.read_rows(root)


@pytest.mark.parametrize("tamper", ["record", "snapshot", "escape", "origin"])
def test_publication_rejects_tampered_or_misdirected_evidence(operational, tamper):
    root, clock, _ = operational
    feed.collect(root, now=clock["instant"])
    path = root / feed.ARCHIVE / "index.json"
    index = json.loads(path.read_bytes())
    entry = index["forecasts"]["2026-12-01"]
    directory = root / feed.ARCHIVE / entry["path"]
    if tamper in ("record", "snapshot"):
        artifact = directory / ("pilot_record.json" if tamper == "record" else "snapshot/raw.csv")
        artifact.write_bytes(artifact.read_bytes() + b"\n")
    elif tamper == "escape":
        entry["path"] = "../../protocols"
    else:
        index["forecasts"] = {"2026-12-02": entry}
    path.write_text(json.dumps(index))
    with pytest.raises(ValueError):
        feed.read_rows(root)
