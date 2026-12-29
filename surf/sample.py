"""SAMPLE DATA. Invented waves and wind, for building and testing without the real API.

The numbers copy the exact shape of an Open-Meteo reply, nulls included, so the same code
reads both. Every block carries "sample_data": true, and the page shows a warning whenever
it finds that mark, so invented numbers can't pass as a forecast.
"""

from datetime import date, datetime, timedelta
from math import cos, pi, sin

from surf.openmeteo import DAYS_ASKED, SYDNEY, WAVES, WIND, Source
from surf.spots import Spot

WAVE_DAYS = 10  # like the real wave model, which stops before the wind does

# One line per day, then it repeats: main swell (m, s, degrees it comes from), north-east
# swell (m, s), and the kind of wind. Chosen to give a mix of green and not green.
PATTERN = [
    (1.1, 8, 180, 0.4, 6.5, "sea breeze"),
    (1.2, 9, 175, 0.4, 6.5, "sea breeze"),
    (0.9, 8, 150, 0.8, 7.5, "northerly"),
    (0.6, 7, 160, 0.9, 6.5, "southerly"),
    (2.6, 8, 185, 0.5, 5.5, "southerly"),
    (2.9, 10, 175, 0.4, 6.5, "offshore"),
    (1.7, 10, 170, 0.4, 6.5, "offshore"),
    (1.1, 9, 165, 0.5, 6.5, "sea breeze"),
    (0.4, 7, 150, 0.3, 5.5, "sea breeze"),
    (1.0, 9.5, 120, 0.4, 6.5, "sea breeze"),
]


def sample_waves(spots: list[Spot], start: date) -> list[dict]:
    return [_block(WAVES, spot, start, _waves) for spot in spots]


def sample_wind(spots: list[Spot], start: date) -> list[dict]:
    return [_block(WIND, spot, start, _wind) for spot in spots]


def _block(source: Source, spot: Spot, start: date, make) -> dict:
    midnight = datetime(start.year, start.month, start.day, tzinfo=SYDNEY)
    times = [int(midnight.timestamp()) + 3600 * i for i in range(24 * DAYS_ASKED)]
    rows = [make(spot, i) for i in range(len(times))]
    return {
        "sample_data": True,
        "latitude": round(source.place(spot)[0], 2),
        "longitude": round(source.place(spot)[1], 2),
        "generationtime_ms": 0.0,
        "utc_offset_seconds": int(midnight.utcoffset() / timedelta(seconds=1)),
        "timezone": SYDNEY.key,
        "timezone_abbreviation": midnight.tzname(),
        "hourly_units": {"time": "unixtime", **source.units},
        "hourly": {"time": times, **{name: [row[name] for row in rows] for name in source.units}},
    }


def _blend(i: int, column: int) -> float:
    """Slide smoothly from one day's value in PATTERN to the next."""
    day, hour = divmod(i, 24)
    today = PATTERN[day % len(PATTERN)][column]
    tomorrow = PATTERN[(day + 1) % len(PATTERN)][column]
    return today + (tomorrow - today) * hour / 24


def _waves(spot: Spot, i: int) -> dict:
    if i >= 24 * WAVE_DAYS or i == 30:  # nothing past day 10, and one hour lost on day 2
        return dict.fromkeys(WAVES.units)
    bigger_south = 1 + 0.15 * (-33.7 - spot.lat)  # south swell is a little bigger down south
    south, south_s, south_from = _blend(i, 0) * bigger_south, _blend(i, 1), _blend(i, 2)
    east, east_s = _blend(i, 3), _blend(i, 4)
    chop = 0.02 * _wind(spot, i)["wind_speed_10m"]
    row = {
        "wave_height": (south**2 + east**2 + chop**2) ** 0.5,
        "wave_period": (south * south_s + east * east_s) / (south + east),
        "wave_direction": (south_from * south + 70 * east) / (south + east),
        "wind_wave_height": chop,
        "wind_wave_period": 2 + 3 * chop,
        "wind_wave_direction": _wind(spot, i)["wind_direction_10m"],
        "swell_wave_height": south,
        "swell_wave_period": south_s,
        "swell_wave_direction": south_from,
        "secondary_swell_wave_height": east,
        "secondary_swell_wave_period": east_s,
        "secondary_swell_wave_direction": 70 + 12 * cos(i / 30),
        "sea_level_height_msl": 0.55 * cos(2 * pi * i / 12.42) + 0.12 * cos(2 * pi * i / 24.84),
    }
    row = {name: round(value, 2) for name, value in row.items()}
    if 60 <= i < 66:  # the second swell drops out for a few hours
        row.update(dict.fromkeys(name for name in row if name.startswith("secondary")))
    return row


def _wind(spot: Spot, i: int) -> dict:
    day, hour = divmod(i, 24)
    kind = PATTERN[day % len(PATTERN)][5]
    if kind == "southerly":
        speed, direction = 34 + 6 * sin(i / 5), 190
    elif kind == "northerly":
        speed, direction = 18 + 6 * sin(pi * hour / 24), 25
    elif kind == "offshore":
        speed, direction = 11 + 4 * sin(pi * hour / 24), 285
    elif hour < 11:  # sea breeze days start with a light westerly
        speed, direction = 7 + hour / 4, 290
    else:
        speed, direction = 12 + 14 * sin(pi * (hour - 10) / 13), 45
    return {
        "wind_speed_10m": round(speed, 1),
        "wind_direction_10m": round(direction),
        "wind_gusts_10m": round(speed * 1.5, 1),
    }
