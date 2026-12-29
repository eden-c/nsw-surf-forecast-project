"""The rough estimate: a simple 0 to 100 score for one hour at one beach.

These are rules of thumb. They are not Surfline's rating and were not learned from it.

    score = 100 x size x period x wind        green at 60 or more

Size    Swell that arrives at an angle to the beach loses height on the way in (ANGLE).
        The two swells are then combined into one height at the beach. About 1.4 to
        2.2 m scores full marks. Under 0.4 m scores nothing, and over 3.5 m is too big
        for most beaches (SIZE).
Period  Longer gaps between waves mean more power. An average of 9.5 seconds or more
        scores full marks, and 5 or less scores nothing (PERIOD).
Wind    Wind off the sea does the most harm and counts in full. Wind along the beach
        counts half. Wind off the land does no harm until it is strong (HARM, STRONG).

Open-Meteo gives the average period of each swell. Surf sites usually show the peak period,
which reads about 2 seconds longer. PERIOD was chosen in peak seconds and then converted:
peaks of 8, 10 and 12 come out as averages of 6.5, 8.2 and 9.5. That is from comparing 92 days
of Open-Meteo's averages with the peaks from three other wave models, September to December
2026, off Newcastle, Sydney and Wollongong.

Known gaps: it ignores tide, sandbars, reefs, rips, and headlands that block or bend swell.
"""

from dataclasses import dataclass
from math import cos, hypot, radians, sin

GREEN_AT = 60

# Each line is a list of (value, result) points joined by straight lines.
ANGLE = ((0, 1.0), (45, 0.85), (70, 0.6), (90, 0.4), (135, 0.0))  # degrees off straight-on
SIZE = ((0.4, 0.0), (1.0, 0.8), (1.4, 1.0), (2.2, 1.0), (3.5, 0.3), (5.0, 0.0))  # metres
PERIOD = ((5, 0.0), (6.5, 0.45), (8.2, 0.85), (9.5, 1.0))  # seconds, averages not peaks
HARM = ((5, 1.0), (15, 0.6), (30, 0.1), (40, 0.0))  # km/h of unhelpful wind
STRONG = ((30, 1.0), (60, 0.5))  # km/h of wind off the land


@dataclass(frozen=True)
class Rating:
    score: int
    swell_height: float  # the swell that matters most at this beach, as forecast offshore
    swell_period: float
    swell_direction: float
    wind_effect: str  # offshore, cross-shore or onshore

    @property
    def green(self) -> bool:
        return self.score >= GREEN_AT


def rough_score(faces: float, hour: dict) -> Rating | None:
    """Score one hourly row at a beach facing `faces` degrees. None if the data has gaps."""
    wind_speed, wind_from = hour["wind_speed_10m"], hour["wind_direction_10m"]
    swells = [
        swell
        for kind in ("swell", "secondary_swell")
        if None not in (swell := tuple(hour[f"{kind}_wave_{part}"] for part in ("height", "period", "direction")))
    ]
    if not swells or wind_speed is None or wind_from is None:
        return None

    at_beach = [height * _line(ANGLE, angle_between(direction, faces)) for height, _, direction in swells]
    height = hypot(*at_beach)
    period = sum(h * h * swell[1] for h, swell in zip(at_beach, swells)) / (height**2) if height else 0
    main = swells[at_beach.index(max(at_beach))]

    off_land = angle_between(wind_from, faces + 180)  # 0 blows straight off the land, 180 straight off the sea
    from_land = wind_speed * cos(radians(off_land))
    along = wind_speed * sin(radians(off_land))
    wind = _line(HARM, max(0, -from_land) + along / 2) * _line(STRONG, max(0, from_land))

    return Rating(
        round(100 * _line(SIZE, height) * _line(PERIOD, period) * wind),
        *main,
        "offshore" if off_land <= 60 else "onshore" if off_land >= 120 else "cross-shore",
    )


def angle_between(a: float, b: float) -> float:
    """The smaller angle between two compass directions, from 0 to 180."""
    return abs((a - b + 180) % 360 - 180)


def _line(points, x: float) -> float:
    """Read a value off a line of points. Beyond either end it stays flat."""
    if x <= points[0][0]:
        return points[0][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]
