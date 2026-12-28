"""Loads collected ratings with the forecast saved alongside them, and splits them by date."""

import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, time

import numpy as np

from surf.openmeteo import SYDNEY, sydney
from surf.spots import Spot
from surf.sun import surfable_hours
from training.features import FEATURES, features

# CHECK THIS against a real page. It assumes green starts at "Fair", and that anything better
# than green counts too. Training prints each label with its colour so you can compare.
GREEN = ("FAIR", "FAIR TO GOOD", "GOOD", "GOOD TO EPIC", "EPIC")

TEST_SHARE = 0.25  # the latest quarter of the collection dates is kept for testing
MIN_DATES = 8


class NotEnoughData(ValueError):
    """There is nothing sensible to learn from yet."""


@dataclass(frozen=True)
class Data:
    """One entry per rated time slot in every array."""

    x: np.ndarray  # one column per name in FEATURES, NaN where the forecast had a gap
    green: np.ndarray  # was it rated green?
    collected: np.ndarray  # the Sydney date its page was collected
    start: np.ndarray  # when the slot starts, in Unix seconds
    daylight: np.ndarray  # would the web page offer this hour?
    labels: Counter  # how often each (label, colour) was seen
    synthetic: bool  # true if any of it is invented


def load(db: sqlite3.Connection, spots: list[Spot]) -> Data:
    count = "SELECT COUNT(*) FROM ratings JOIN pages ON id = page_id WHERE NOT reader_verified"
    unverified = db.execute(count).fetchone()[0]
    if unverified:
        print(f"Left out {unverified} ratings from the untested page reader. See the top of collector/reader.py.")
    by_id = {spot.id: spot for spot in spots}
    kept, labels, synthetic = [], Counter(), False
    for row in db.execute(
        """SELECT source, seen_at, label, colour, forecast_hours.*
           FROM ratings
           JOIN pages ON pages.id = ratings.page_id
           JOIN forecast_hours USING (forecast_id, spot_id, time)
           WHERE reader_verified ORDER BY seen_at, spot_id, time"""
    ):
        spot = by_id.get(row["spot_id"])
        values = spot and features(spot.faces, row)
        if not values:
            continue
        first, last = surfable_hours(spot.lat, spot.lon, sydney(row["time"]).date())
        seen = sydney(row["seen_at"]).date()
        columns = [values[name] for name in FEATURES]
        kept.append((columns, row["label"] in GREEN, seen, row["time"], first <= row["time"] <= last))
        labels[row["label"], row["colour"]] += 1
        synthetic = synthetic or row["source"] == "synthetic"
    if not kept:
        raise NotEnoughData("There are no usable ratings yet.")
    x, green, collected, start, daylight = zip(*kept, strict=True)
    return Data(
        np.array(x, dtype=float), np.array(green), np.array(collected, dtype="datetime64[D]"),
        np.array(start), np.array(daylight), labels, synthetic,
    )


def split(data: Data) -> tuple[np.ndarray, np.ndarray]:
    """Learn from the earlier collection dates and test on the later ones. Rows are never shuffled.

    The same hour shows up on many collection dates. So the earlier dates also lose every hour
    that falls in the test period, or the models would be tested on hours they had already seen.
    """
    dates = np.unique(data.collected)
    if len(dates) < MIN_DATES:
        raise NotEnoughData(f"Ratings were collected on {len(dates)} dates. Training needs at least {MIN_DATES}.")
    first_test_date = dates[-round(len(dates) * TEST_SHARE)]
    midnight = datetime.combine(first_test_date.item(), time(), SYDNEY).timestamp()
    learn = (data.collected < first_test_date) & (data.start < midnight)
    test = (data.collected >= first_test_date) & data.daylight
    for name, rows in (("learn from", learn), ("test on", test)):
        if len(np.unique(data.green[rows])) < 2:
            raise NotEnoughData(f"The dates to {name} need both green and not-green hours. Collect more days.")
    return learn, test
