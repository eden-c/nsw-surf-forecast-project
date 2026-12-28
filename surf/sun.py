"""Sunrise, sunset and which hours are light enough to surf."""

from calendar import timegm
from datetime import date
from math import acos, asin, atan2, cos, degrees, radians, sin

FIRST_LIGHT = 30 * 60  # start up to 30 minutes before sunrise
LAST_START = 60 * 60  # start at least an hour before sunset


def sun_times(lat: float, lon: float, day: date) -> tuple[float, float]:
    """Sunrise and sunset as Unix seconds, good to about a minute on this coast.

    Uses the US Naval Observatory's short formula for the sun's position at local noon.
    """
    noon_utc = timegm((day.year, day.month, day.day, 12, 0, 0)) - lon * 240
    days = (noon_utc - 946_728_000) / 86_400  # since noon on 1 January 2000
    anomaly = radians(357.529 + 0.98560028 * days)
    mean_longitude = 280.459 + 0.98564736 * days
    longitude = radians(mean_longitude + 1.915 * sin(anomaly) + 0.020 * sin(2 * anomaly))
    tilt = radians(23.439 - 0.00000036 * days)
    right_ascension = degrees(atan2(cos(tilt) * sin(longitude), cos(longitude)))
    declination = asin(sin(tilt) * sin(longitude))
    clock_error = ((mean_longitude - right_ascension + 180) % 360 - 180) * 240
    noon = noon_utc - clock_error
    # -0.833 degrees allows for the width of the sun and the bending of light near the horizon.
    half_day = acos(
        (sin(radians(-0.833)) - sin(radians(lat)) * sin(declination))
        / (cos(radians(lat)) * cos(declination))
    )
    return noon - degrees(half_day) * 240, noon + degrees(half_day) * 240


def surfable_hours(lat: float, lon: float, day: date) -> tuple[float, float]:
    """The earliest and latest times, in Unix seconds, that a surf could start in daylight."""
    sunrise, sunset = sun_times(lat, lon, day)
    return sunrise - FIRST_LIGHT, sunset - LAST_START
