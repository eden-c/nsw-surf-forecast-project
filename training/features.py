"""Turns one hour of forecast at one beach into the numbers a model learns from.

Everything comes from Open-Meteo and spots.yaml, because that is all the web page has to go
on. Surfline's own height and wind are left out for that reason.
"""

from math import cos, radians, sin

from surf.score import angle_between, rough_score

SEAS = ("wave", "wind_wave", "swell_wave", "secondary_swell_wave")
FEATURES = (
    *(f"{sea}_{part}" for sea in SEAS for part in ("height", "period", "angle")),
    "wind_onshore",
    "wind_along",
    "wind_gusts",
    "sea_level",
    "rough_score",
)


def features(faces: float, hour) -> dict[str, float | None] | None:
    """None if the forecast has too many gaps to rate this hour, as on the web page."""
    rough = rough_score(faces, hour)
    if rough is None:
        return None
    row = {}
    for sea in SEAS:
        direction = hour[f"{sea}_direction"]
        row[f"{sea}_height"] = hour[f"{sea}_height"]
        row[f"{sea}_period"] = hour[f"{sea}_period"]
        row[f"{sea}_angle"] = None if direction is None else angle_between(direction, faces)  # 0 is straight on
    wind_angle = radians(angle_between(hour["wind_direction_10m"], faces))
    row["wind_onshore"] = hour["wind_speed_10m"] * cos(wind_angle)  # km/h, below zero when it blows off the land
    row["wind_along"] = hour["wind_speed_10m"] * sin(wind_angle)
    row["wind_gusts"] = hour["wind_gusts_10m"]
    row["sea_level"] = hour["sea_level_height_msl"]
    row["rough_score"] = rough.score
    return row
