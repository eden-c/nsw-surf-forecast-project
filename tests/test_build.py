import json
from datetime import datetime

import pytest

import surf.build
from surf.build import build
from surf.openmeteo import SYDNEY, WAVES, ForecastUnavailable, sydney
from surf.sample import sample_waves, sample_wind
from surf.score import GREEN_AT
from surf.spots import load_spots
from surf.sun import sun_times

NOW = datetime(2026, 12, 29, 5, 0, tzinfo=SYDNEY).timestamp()
SPOTS = load_spots()


def fake_download(spoil=lambda waves, wind: None):
    """Stand in for the real API: the sample numbers without the sample mark."""
    today = sydney(NOW).date()
    waves, wind = sample_waves(SPOTS, today), sample_wind(SPOTS, today)
    for block in waves + wind:
        del block["sample_data"]
    spoil(waves, wind)
    return lambda source, spots: waves if source is WAVES else wind


def test_sample_pages_are_marked_and_real_ones_are_not(tmp_path, monkeypatch):
    assert build(tmp_path / "a", "sample", NOW)["sample"] is True
    monkeypatch.setattr(surf.build, "download", fake_download())
    build(tmp_path / "b", "live", NOW)
    assert json.loads((tmp_path / "b/data/forecast.json").read_text())["sample"] is False


def test_only_days_with_enough_data_are_offered(tmp_path):
    days = [d["date"] for d in build(tmp_path / "site", "sample", NOW)["days"]]
    assert (days[0], days[-1], len(days)) == ("2026-12-29", "2027-01-07", 10)


def test_every_listed_hour_is_green_and_in_daylight(tmp_path):
    data = build(tmp_path / "site", "sample", NOW)
    checked = 0
    for spot in data["spots"]:
        for day, hours in spot["green"].items():
            sunrise, sunset = sun_times(spot["lat"], spot["lon"], datetime.fromisoformat(day).date())
            for hour in hours:
                assert hour["score"] >= GREEN_AT
                assert sunrise - 1800 <= hour["time"] <= sunset - 3600
                assert sydney(hour["time"]).date().isoformat() == day
                checked += 1
    assert checked > 100


def test_each_day_names_its_best_hour(tmp_path):
    data = build(tmp_path / "site", "sample", NOW)
    kinds = set()
    for day in data["days"]:
        green = {(s["name"], h["time"]): h["score"] for s in data["spots"] for h in s["green"][day["date"]]}
        best = day["best"]
        if green:
            assert best["score"] == max(green.values()) == green[best["name"], best["time"]]
        else:
            assert 0 < best["score"] < GREEN_AT
        assert sydney(best["time"]).date().isoformat() == day["date"]
        kinds.add(bool(green))
    assert kinds == {True, False}, "the sample should have both green and poor days"


def test_a_spot_without_data_is_left_out_for_that_day_not_called_flat(tmp_path, monkeypatch):
    def lose_newport(waves, wind):
        hourly = waves[[s.id for s in SPOTS].index("newport")]["hourly"]
        for name in WAVES.units:
            hourly[name] = [None] * len(hourly["time"])

    monkeypatch.setattr(surf.build, "download", fake_download(lose_newport))
    spots = {s["name"]: s for s in build(tmp_path / "site", "live", NOW)["spots"]}
    assert spots["Newport"]["green"] == {}
    assert len(spots["Avalon"]["green"]) == 10


def test_a_failed_fetch_leaves_the_last_good_page_alone(tmp_path, monkeypatch):
    site = tmp_path / "site"
    build(site, "sample", NOW)
    before = (site / "data/forecast.json").read_bytes()

    def fail(source, spots):
        raise ForecastUnavailable("waves: HTTP 429")

    monkeypatch.setattr(surf.build, "download", fail)
    with pytest.raises(ForecastUnavailable):
        build(site, "live", NOW)
    assert (site / "data/forecast.json").read_bytes() == before


def test_an_empty_forecast_is_never_published(tmp_path, monkeypatch):
    def lose_everything(waves, wind):
        for block in waves:
            for name in WAVES.units:
                block["hourly"][name] = [None] * len(block["hourly"]["time"])

    monkeypatch.setattr(surf.build, "download", fake_download(lose_everything))
    with pytest.raises(ForecastUnavailable, match="no day came back"):
        build(tmp_path / "site", "live", NOW)
    assert not (tmp_path / "site").exists()


def test_the_suburb_list_covers_the_coast(tmp_path):
    suburbs = build(tmp_path / "site", "sample", NOW)["suburbs"]
    places = [at for group in suburbs.values() for at in group.values()]
    assert len(places) >= 40
    assert all(-34.7 < lat < -32.8 and 150.6 < lon < 151.9 for lat, lon in places)
    names = [name for group in suburbs.values() for name in group]
    assert len(names) == len(set(names))
