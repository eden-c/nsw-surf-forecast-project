import json
import threading
from dataclasses import replace
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import pytest
import requests

from surf.openmeteo import (
    SYDNEY,
    VARIABLES,
    WAVES,
    WIND,
    ForecastUnavailable,
    days_returned,
    download,
    sydney,
    tidy,
)
from surf.sample import sample_waves, sample_wind
from surf.spots import load_spots

SPOTS = load_spots()
START = date(2026, 12, 29)


@pytest.fixture
def api():
    """A stand-in for Open-Meteo on this machine. Queue up replies, then read the requests."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            server.requests.append(parse_qs(urlparse(self.path).query))
            status, body = server.replies.pop(0)
            self.send_response(status)
            self.end_headers()
            self.wfile.write(body.encode() if isinstance(body, str) else json.dumps(body).encode())

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.replies, server.requests = [], []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    server.waves = replace(WAVES, url=f"http://127.0.0.1:{server.server_port}/v1/marine")
    yield server
    server.shutdown()


def error(reason):
    return {"error": True, "reason": reason}


def test_one_request_asks_for_everything_in_unix_time(api):
    api.replies.append((200, sample_waves(SPOTS, START)))
    blocks = download(api.waves, SPOTS)
    assert len(blocks) == len(SPOTS)
    (query,) = api.requests
    assert query["timeformat"] == ["unixtime"]
    assert query["timezone"] == ["Australia/Sydney"]
    assert query["forecast_days"] == ["16"]
    assert query["hourly"] == [",".join(WAVES.units)]
    assert query["latitude"][0].split(",") == [str(s.lat) for s in SPOTS]


def test_waves_and_wind_are_read_over_open_water_not_land(api):
    api.replies += [(200, sample_waves(SPOTS, START)), (200, sample_wind(SPOTS, START))]
    download(api.waves, SPOTS)
    download(replace(WIND, url=api.waves.url), SPOTS)
    for query, east in zip(api.requests, (0.15, 0.05), strict=True):
        assert query["cell_selection"] == ["sea"]
        assert [float(lon) for lon in query["longitude"][0].split(",")] == pytest.approx([s.lon + east for s in SPOTS])


def test_a_single_spot_comes_back_without_a_list(api):
    api.replies.append((200, sample_waves(SPOTS[:1], START)[0]))
    assert len(download(api.waves, SPOTS[:1])) == 1


def test_the_variables_you_asked_for_are_all_requested():
    assert {f"{kind}wave_{part}" for kind in ("", "wind_", "swell_", "secondary_swell_") for part in ("height", "period", "direction")} < set(WAVES.units)
    assert "sea_level_height_msl" in WAVES.units
    assert list(WIND.units) == ["wind_speed_10m", "wind_direction_10m", "wind_gusts_10m"]


@pytest.mark.parametrize("reason", ["Daily API request limit exceeded. Please try again tomorrow.", "Hourly API request limit exceeded. Please try again in the next hour."])
def test_long_rate_limits_fail_at_once(api, reason):
    api.replies.append((429, error(reason)))
    waits = []
    with pytest.raises(ForecastUnavailable, match=reason[:5]):
        download(api.waves, SPOTS, sleep=waits.append)
    assert waits == []


def test_short_rate_limit_waits_a_minute_then_works(api):
    api.replies += [(429, error("Minutely API request limit exceeded.")), (200, sample_waves(SPOTS, START))]
    waits = []
    assert len(download(api.waves, SPOTS, sleep=waits.append)) == len(SPOTS)
    assert waits == [65]


def test_a_reply_cut_off_half_way_is_tried_again(api):
    broken = json.dumps(sample_waves(SPOTS, START))[:5000] + "Unexpected error while streaming data"
    api.replies += [(200, broken), (503, "busy"), (200, sample_waves(SPOTS, START))]
    waits = []
    assert len(download(api.waves, SPOTS, sleep=waits.append)) == len(SPOTS)
    assert waits == [5, 15]


def test_a_server_that_stays_down_ends_in_a_clear_error(api):
    api.replies += [(500, "oops")] * 4
    with pytest.raises(ForecastUnavailable, match="gave up after 4 tries.*HTTP 500"):
        download(api.waves, SPOTS, sleep=lambda s: None)


def test_a_bad_request_is_not_repeated(api):
    api.replies.append((400, error("Cannot initialize variable")))
    with pytest.raises(ForecastUnavailable, match="Cannot initialize variable"):
        download(api.waves, SPOTS, sleep=lambda s: None)


def test_a_blocked_network_is_reported_at_once():
    def blocked(*args, **kwargs):
        raise requests.exceptions.ProxyError("403")

    with pytest.raises(ForecastUnavailable, match="proxy blocked"):
        download(WAVES, SPOTS, get=blocked, sleep=lambda s: pytest.fail("should not wait"))


def test_times_convert_to_sydney_across_both_clock_changes():
    assert sydney(1798462800) == datetime(2026, 12, 29, 0, 0, tzinfo=SYDNEY)
    assert sydney(1798462800).isoformat() == "2026-12-29T00:00:00+11:00"
    # Clocks go back at 3am on 4 April 2027: 2am happens twice, then 6am is standard time.
    before = int(datetime(2027, 4, 4, 0, tzinfo=SYDNEY).timestamp())
    assert [sydney(before + 3600 * i).strftime("%H%z") for i in range(5)] == ["00+1100", "01+1100", "02+1100", "02+1000", "03+1000"]
    # Clocks go forward at 2am on 3 October 2027: there is no 2am.
    before = int(datetime(2027, 10, 3, 0, tzinfo=SYDNEY).timestamp())
    assert [sydney(before + 3600 * i).strftime("%H%z") for i in range(4)] == ["00+1000", "01+1000", "03+1100", "04+1100"]


def test_waves_and_wind_join_into_hourly_rows_with_nulls_kept():
    hours = tidy(SPOTS, sample_waves(SPOTS, START), sample_wind(SPOTS, START))
    assert list(hours) == [s.id for s in SPOTS]
    rows = hours["manly"]
    assert len(rows) == 16 * 24
    assert set(rows[0]) == {"time", *VARIABLES}
    assert sydney(rows[0]["time"]).isoformat() == "2026-12-29T00:00:00+11:00"
    assert rows[30]["swell_wave_height"] is None and rows[30]["wind_speed_10m"] is not None
    assert rows[61]["secondary_swell_wave_height"] is None and rows[61]["swell_wave_height"] is not None


def test_days_that_really_came_back_are_counted():
    hours = tidy(SPOTS, sample_waves(SPOTS, START), sample_wind(SPOTS, START))
    days = days_returned(hours)
    assert days["swell_wave_height"] == 10
    assert days["wind_speed_10m"] == 16


def test_a_part_day_at_the_end_is_not_counted():
    waves = sample_waves(SPOTS, START)
    for block in waves:
        block["hourly"]["swell_wave_height"][9 * 24 + 11 :] = [None] * (6 * 24 + 13)  # stops at 11am
    assert days_returned(tidy(SPOTS, waves, sample_wind(SPOTS, START)))["swell_wave_height"] == 9


def test_a_variable_with_no_data_becomes_none_instead_of_failing():
    waves = sample_waves(SPOTS, START)
    for block in waves:
        block["hourly_units"]["sea_level_height_msl"] = "undefined"
    hours = tidy(SPOTS, waves, sample_wind(SPOTS, START))
    assert all(row["sea_level_height_msl"] is None for row in hours["manly"])
    assert days_returned(hours)["sea_level_height_msl"] == 0


@pytest.mark.parametrize(
    "spoil, message",
    [
        (lambda b: b["hourly_units"].update(swell_wave_height="ft"), "is in ft, expected m"),
        (lambda b: b["hourly_units"].update(time="iso8601"), "not Unix seconds"),
        (lambda b: b.update(latitude=33.79), "more than 50 km away"),
        (lambda b: b["hourly"].pop("wave_height"), "not in the expected shape"),
        (lambda b: b["hourly"]["wave_height"].pop(), "383 values for 384 hours"),
    ],
)
def test_replies_that_would_mislead_are_refused(spoil, message):
    waves = sample_waves(SPOTS, START)
    spoil(waves[3])
    with pytest.raises(ForecastUnavailable, match=message):
        tidy(SPOTS, waves, sample_wind(SPOTS, START))


def test_a_missing_spot_is_noticed():
    with pytest.raises(ForecastUnavailable, match="asked for 25 spots, got 24"):
        tidy(SPOTS, sample_waves(SPOTS, START)[1:], sample_wind(SPOTS, START))


def test_sample_data_always_says_so():
    assert all(b["sample_data"] is True for b in sample_waves(SPOTS, START) + sample_wind(SPOTS, START))
