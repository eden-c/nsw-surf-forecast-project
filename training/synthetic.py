"""SYNTHETIC DATA. Invented forecasts and ratings, only for checking that the training code runs.

The ratings follow a made-up rule plus noise. It isn't Surfline's, and it is unlike the rough
estimate on purpose, so scores on this data say nothing about either. Every page is stored
with the source "synthetic", and a model trained on one can't be saved.
"""

from datetime import date, datetime, time, timedelta

import numpy as np

from collector.reader import Slot
from collector.store import Store
from surf.openmeteo import DAYS_ASKED, SYDNEY, WAVES
from surf.score import angle_between
from surf.spots import Spot

LABELS = ("VERY POOR", "POOR", "POOR TO FAIR", "FAIR", "FAIR TO GOOD", "GOOD")
CUTS = (40, 52, 64, 76, 88)  # quality needed for each label after the first


def fill(store: Store, spots: list[Spot], dates: int = 24, seed: int = 0) -> None:
    """Pretend to collect every spot at 7 am on `dates` days in a row."""
    rng = np.random.default_rng(seed)
    first = date(2026, 9, 1)
    start = int(datetime.combine(first, time(), SYDNEY).timestamp())
    weather = _weather(rng, 24 * (dates + DAYS_ASKED))
    luck = {spot.id: rng.normal(0, 6, len(weather["wave_height"])) for spot in spots}
    for n in range(dates):
        ahead = range(24 * n, 24 * (n + DAYS_ASKED))
        hours = {}
        for spot in spots:
            miss = 1 + rng.normal(0, 0.1)  # each day's forecast is a little off
            hours[spot.id] = [_hour(weather, i, start, miss, no_waves=i - ahead[0] >= 240) for i in ahead]
        seen_at = datetime.combine(first + timedelta(days=n), time(7), SYDNEY).timestamp()
        forecast_id = store.add_forecast(seen_at, hours)
        for spot in spots:
            page_id = store.add_page("synthetic", spot.id, seen_at, None, forecast_id)
            labels = {start + 3600 * i: _label(spot, weather, i, luck[spot.id][i]) for i in ahead[::3]}
            store.set_ratings(page_id, [Slot(t, label, None, None, None) for t, label in labels.items()], verified=True)


def _weather(rng, n: int) -> dict[str, np.ndarray]:
    def wander(middle, spread, hours):
        """Drifts around `middle`, taking about this many hours to forget where it was."""
        keep = np.exp(-1 / hours)
        values = [rng.normal()]
        for step in rng.normal(size=n - 1):
            values.append(keep * values[-1] + (1 - keep**2) ** 0.5 * step)
        return middle + spread * np.array(values)

    east, north = wander(0, 12, 15), wander(0, 12, 15)
    speed, wind_from = np.hypot(east, north), np.degrees(np.arctan2(east, north)) % 360
    swell, second = np.exp(wander(0.2, 0.45, 40)), np.exp(wander(-0.7, 0.4, 40))
    return {
        "wave_height": np.sqrt(swell**2 + second**2 + (0.03 * speed) ** 2),
        "wave_period": wander(8, 1, 40),
        "wave_direction": wander(150, 25, 60) % 360,
        "wind_wave_height": 0.03 * speed,
        "wind_wave_period": 2 + 0.1 * speed,
        "wind_wave_direction": wind_from,
        "swell_wave_height": swell,
        "swell_wave_period": wander(10, 1.8, 40).clip(5, 17),
        "swell_wave_direction": wander(155, 30, 60) % 360,
        "secondary_swell_wave_height": second,
        "secondary_swell_wave_period": wander(7.5, 1, 40).clip(4, 12),
        "secondary_swell_wave_direction": wander(80, 20, 60) % 360,
        "sea_level_height_msl": 0.6 * np.cos(2 * np.pi * np.arange(n) / 12.42),
        "wind_speed_10m": speed,
        "wind_direction_10m": wind_from,
        "wind_gusts_10m": 1.4 * speed,
    }


def _hour(weather: dict, i: int, start: int, miss: float, no_waves: bool) -> dict:
    """One forecast hour, slightly wrong, with the same kinds of gaps as the real forecast."""
    row = {name: float(values[i]) * (miss if "height" in name else 1) for name, values in weather.items()}
    for name in row:
        if (no_waves and name in WAVES.units) or (name.startswith("secondary") and i % 50 < 4):
            row[name] = None
    return {"time": start + 3600 * i, **row}


def _label(spot: Spot, weather: dict, i: int, luck: float) -> str:
    straight_on = angle_between(weather["swell_wave_direction"][i], spot.faces) < 60
    onshore = np.cos(np.radians(weather["wind_direction_10m"][i] - spot.faces)) * weather["wind_speed_10m"][i]
    size = min(weather["swell_wave_height"][i], 3)
    quality = 15 * size + 3 * weather["swell_wave_period"][i] + 12 * straight_on - 1.2 * max(onshore, -5) + luck
    return LABELS[int(np.digitize(quality, CUTS))]
