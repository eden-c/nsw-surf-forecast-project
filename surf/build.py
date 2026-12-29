"""Build the web page: fetch the forecast, rate every daylight hour, write the site.

    python -m surf.build --source live      the real forecast, as the daily job does
    python -m surf.build --source sample    invented numbers, for trying out the page

Then open it with:  python -m http.server --directory _site
"""

import argparse
import json
import shutil
import time
from datetime import date
from pathlib import Path

import yaml

from surf.openmeteo import DAYS_ASKED, WAVES, WIND, ForecastUnavailable, days_returned, download, sydney, tidy
from surf.sample import sample_waves, sample_wind
from surf.score import rough_score
from surf.spots import ROOT, Spot, load_spots
from surf.sun import surfable_hours

ENOUGH = 0.75  # a day is only offered if this share of its daylight hours could be rated


def build(out: Path, source: str, now: float | None = None) -> dict:
    now = now or time.time()
    spots = load_spots()
    if source == "sample":
        today = sydney(now).date()
        waves, wind = sample_waves(spots, today), sample_wind(spots, today)
    else:
        waves, wind = download(WAVES, spots), download(WIND, spots)
    hours = tidy(spots, waves, wind)

    returned = days_returned(hours)
    print(f"Asked for {DAYS_ASKED} days. Days that really came back:")
    for name, days in returned.items():
        print(f"  {days:2d}  {name}")

    data = page_data(spots, hours, made_at=int(now))
    data["sample"] = any(block.get("sample_data", False) for block in waves + wind)
    if not data["days"]:
        raise ForecastUnavailable("no day came back with enough waves and wind to rate")
    for day in data["days"]:
        green = sum(bool(s["green"].get(day["date"])) for s in data["spots"])
        print(f"{day['date']}: {green} of {len(spots)} spots green")

    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(ROOT / "web", out)
    (out / "data").mkdir()
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    (out / "data" / "forecast.json").write_text(text, encoding="utf-8")
    print(f"Wrote {out}{' with SAMPLE DATA, not a real forecast' if data['sample'] else ''}")
    return data


def page_data(spots: list[Spot], hours_by_spot: dict[str, list[dict]], made_at: int) -> dict:
    """Everything the page needs: the green hours at each spot, and the best hour of each day."""
    last_start: dict[date, int] = {}
    best: dict[date, dict] = {}  # each day's top hour anywhere, to show when nothing is green
    listed = []
    for spot in spots:
        by_day: dict[date, list[dict]] = {}
        for hour in hours_by_spot[spot.id]:
            by_day.setdefault(sydney(hour["time"]).date(), []).append(hour)
        green = {}
        for day, hours in by_day.items():
            first, last = surfable_hours(spot.lat, spot.lon, day)
            light = [h for h in hours if first <= h["time"] <= last]
            rated = [(h, rating) for h in light if (rating := rough_score(spot.faces, h))]
            if not light or len(rated) < ENOUGH * len(light):
                continue  # the page says there is no forecast here that day
            last_start[day] = max(last_start.get(day, 0), light[-1]["time"])
            for hour, rating in rated:
                if day not in best or rating.score > best[day]["score"]:
                    best[day] = {"name": spot.name, "time": hour["time"], "score": rating.score}
            green[day.isoformat()] = [_slot(h, rating) for h, rating in rated if rating.green]
        listed.append({"name": spot.name, "region": spot.region, "lat": spot.lat, "lon": spot.lon, "green": green})
    suburbs = yaml.safe_load((ROOT / "suburbs.yaml").read_text(encoding="utf-8"))
    return {
        "made_at": made_at,
        "days": [{"date": day.isoformat(), "last_start": last_start[day], "best": best[day]} for day in sorted(last_start)],
        "spots": listed,
        "suburbs": suburbs,
    }


def _slot(hour: dict, rating) -> dict:
    gusts = hour["wind_gusts_10m"]
    return {
        "time": hour["time"],
        "score": rating.score,
        "swell": [round(rating.swell_height, 1), round(rating.swell_period), round(rating.swell_direction)],
        "wind": [round(hour["wind_speed_10m"]), round(hour["wind_direction_10m"]), rating.wind_effect],
        "gusts": None if gusts is None else round(gusts),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the surf page.")
    parser.add_argument("--source", choices=("live", "sample"), required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "_site")
    args = parser.parse_args()
    try:
        build(args.out, args.source)
    except ForecastUnavailable as error:
        raise SystemExit(f"No page was built. {error}") from error


if __name__ == "__main__":
    main()
