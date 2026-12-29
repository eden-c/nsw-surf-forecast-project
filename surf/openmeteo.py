"""Fetch wave and wind forecasts from Open-Meteo and tidy them into hourly rows.

Things worth knowing about the API:

- Times are asked for as Unix seconds and converted to Sydney time here. Open-Meteo's own
  local times ignore daylight saving changes that fall inside the forecast.
- The wave model stops after 9 or 10 days, wind after 16. The API pads the rest with nulls,
  so the number of days that really came back is counted, never assumed.
- Waves are asked for 14 km out to sea. The wave model works in 8 km squares, and those on
  the coast are partly sheltered. Manly's is centred on Mosman, inside Sydney Harbour. Over
  one month, average swell ran from 0.71 to 1.15 m depending on which square a beach fell in.
  From 14 km out it was 1.09 to 1.25 m, and the score allows for each beach's angle itself.
- Wind is asked for over the water, 5 km out. Open-Meteo prefers land by default, where hills
  and houses slow the wind: a 40 km/h southerly at sea can read 20 on land. Further out would
  miss the light wind off the land at dawn.
- A variable with nothing for a place comes back with the unit "undefined".
"""

import time
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

from surf.spots import Spot

SYDNEY = ZoneInfo("Australia/Sydney")
DAYS_ASKED = 16  # the most the API allows
ATTEMPTS = 4


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    units: dict[str, str]  # each variable we ask for, and the unit we expect back
    east: float  # how many degrees east of the beach to ask about

    def place(self, spot: Spot) -> tuple[float, float]:
        return spot.lat, round(spot.lon + self.east, 4)


WAVES = Source(
    "waves",
    "https://marine-api.open-meteo.com/v1/marine",
    {
        "wave_height": "m",
        "wave_period": "s",
        "wave_direction": "°",
        "wind_wave_height": "m",
        "wind_wave_period": "s",
        "wind_wave_direction": "°",
        "swell_wave_height": "m",
        "swell_wave_period": "s",
        "swell_wave_direction": "°",
        "secondary_swell_wave_height": "m",
        "secondary_swell_wave_period": "s",
        "secondary_swell_wave_direction": "°",
        "sea_level_height_msl": "m",
    },
    east=0.15,  # 14 km. On this coast, east is always out to sea.
)
WIND = Source(
    "wind",
    "https://api.open-meteo.com/v1/forecast",
    {"wind_speed_10m": "km/h", "wind_direction_10m": "°", "wind_gusts_10m": "km/h"},
    east=0.05,  # 5 km
)
VARIABLES = (*WAVES.units, *WIND.units)


class ForecastUnavailable(RuntimeError):
    """Open-Meteo could not give us a forecast we can trust."""


def download(source: Source, spots: list[Spot], get=requests.get, sleep=time.sleep) -> list[dict]:
    """One request for every spot. Returns one block per spot, in the same order."""
    places = [source.place(s) for s in spots]
    params = {
        "latitude": ",".join(str(lat) for lat, _ in places),
        "longitude": ",".join(str(lon) for _, lon in places),
        "cell_selection": "sea",
        "hourly": ",".join(source.units),
        "timeformat": "unixtime",
        "timezone": SYDNEY.key,
        "forecast_days": DAYS_ASKED,
    }
    payload = _get_json(source, params, get, sleep)
    return payload if isinstance(payload, list) else [payload]  # a single spot is not in a list


def _get_json(source: Source, params: dict, get, sleep):
    wait = 5
    for attempt in range(1, ATTEMPTS + 1):
        try:
            response = get(source.url, params=params, timeout=60)
            if response.ok:
                return response.json()
            reason = _reason(response)
        except requests.exceptions.ProxyError as error:
            raise ForecastUnavailable(f"{source.name}: a network proxy blocked {source.url}") from error
        except requests.RequestException as error:  # includes a reply that is not valid JSON
            reason = f"{type(error).__name__}: {error}"
        else:
            if response.status_code == 429:
                if "hourly" in reason.lower() or "daily" in reason.lower():
                    raise ForecastUnavailable(f"{source.name}: {reason}")  # waiting a minute won't help
                wait = max(wait, 65)
            elif response.status_code < 500:
                raise ForecastUnavailable(f"{source.name}: {reason}")  # our request is wrong
        if attempt < ATTEMPTS:
            print(f"{source.name}: {reason}. Trying again in {wait} seconds.")
            sleep(wait)
            wait *= 3
    raise ForecastUnavailable(f"{source.name}: gave up after {ATTEMPTS} tries. Last problem: {reason}")


def _reason(response) -> str:
    try:
        detail = response.json()["reason"]
    except (ValueError, KeyError, TypeError):
        detail = "no reason given"
    return f"HTTP {response.status_code}, {detail}"


def tidy(spots: list[Spot], waves: list[dict], wind: list[dict]) -> dict[str, list[dict]]:
    """Join waves and wind into one row per hour for each spot. Missing values are None."""
    for source, blocks in ((WAVES, waves), (WIND, wind)):
        if len(blocks) != len(spots):
            raise ForecastUnavailable(f"{source.name}: asked for {len(spots)} spots, got {len(blocks)}")
    hours = {}
    for spot, wave_block, wind_block in zip(spots, waves, wind, strict=True):
        by_time: dict[int, dict] = {}
        for source, block in ((WAVES, wave_block), (WIND, wind_block)):
            for t, values in _read_block(source, spot, block):
                by_time.setdefault(t, {"time": t, **dict.fromkeys(VARIABLES)}).update(values)
        hours[spot.id] = [by_time[t] for t in sorted(by_time)]
    return hours


def _read_block(source: Source, spot: Spot, block: dict):
    where = f"{source.name} for {spot.name}"
    lat, lon = source.place(spot)
    try:
        hourly, units = block["hourly"], block["hourly_units"]
        times = hourly["time"]
        far_away = max(abs(block["latitude"] - lat), abs(block["longitude"] - lon)) > 0.5
        columns = {name: hourly[name] for name in source.units}
        got_units = {name: units[name] for name in source.units}
    except (KeyError, TypeError) as error:
        raise ForecastUnavailable(f"{where}: the reply is not in the expected shape ({error!r})") from error
    if units.get("time") != "unixtime":
        raise ForecastUnavailable(f"{where}: times are not Unix seconds")
    if far_away:
        raise ForecastUnavailable(f"{where}: the reply is for a place more than 50 km away")
    for name, expected in source.units.items():
        if got_units[name] == "undefined":
            columns[name] = [None] * len(times)
        elif got_units[name] != expected:
            raise ForecastUnavailable(f"{where}: {name} is in {got_units[name]}, expected {expected}")
        elif len(columns[name]) != len(times):
            raise ForecastUnavailable(f"{where}: {name} has {len(columns[name])} values for {len(times)} hours")
    for i, t in enumerate(times):
        yield t, {name: values[i] for name, values in columns.items()}


def sydney(t: float) -> datetime:
    """Unix seconds to Sydney local time, daylight saving included."""
    return datetime.fromtimestamp(t, SYDNEY)


def days_returned(hours_by_spot: dict[str, list[dict]]) -> dict[str, int]:
    """For each variable, how many days really came back rather than nulls.

    A day counts when at least three quarters of its hours have a value. Where spots
    differ, this is the lowest count among the spots that have any data.
    """
    result = {}
    for name in VARIABLES:
        counts = []
        for hours in hours_by_spot.values():
            total: dict = {}
            filled: dict = {}
            for hour in hours:
                day = sydney(hour["time"]).date()
                total[day] = total.get(day, 0) + 1
                filled[day] = filled.get(day, 0) + (hour[name] is not None)
            counts.append(sum(filled[day] >= 0.75 * total[day] for day in total))
        result[name] = min((n for n in counts if n), default=0)
    return result
