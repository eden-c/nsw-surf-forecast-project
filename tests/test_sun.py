from datetime import date, datetime

import pytest

from surf.openmeteo import SYDNEY
from surf.sun import sun_times, surfable_hours

MANLY = (-33.7916, 151.2869)


@pytest.mark.parametrize(
    "place, day, sunrise, sunset",
    [
        # Reference times from the astral library, including both daylight saving changes.
        (MANLY, date(2026, 12, 29), "05:45:21", "20:07:52"),
        (MANLY, date(2027, 4, 4), "06:08:55", "17:46:34"),
        (MANLY, date(2027, 6, 21), "06:59:37", "16:53:26"),
        (MANLY, date(2027, 10, 3), "06:30:23", "18:58:20"),
        ((-32.9217, 151.7941), date(2027, 9, 23), "05:42:12", "17:49:11"),
        ((-34.4141, 150.9013), date(2027, 3, 20), "06:59:09", "19:08:19"),
    ],
)
def test_sun_times_match_a_reference_library(place, day, sunrise, sunset):
    for got, want in zip(sun_times(*place, day), (sunrise, sunset)):
        expected = datetime.fromisoformat(f"{day}T{want}").replace(tzinfo=SYDNEY).timestamp()
        assert abs(got - expected) < 90


@pytest.mark.parametrize(
    "day, first, last",
    [(date(2026, 12, 29), 6, 19), (date(2027, 6, 21), 7, 15)],
)
def test_surfable_hours_leave_out_the_dark(day, first, last):
    earliest, latest = surfable_hours(*MANLY, day)
    hours = [h for h in range(24) if earliest <= datetime(day.year, day.month, day.day, h, tzinfo=SYDNEY).timestamp() <= latest]
    assert (hours[0], hours[-1]) == (first, last)
