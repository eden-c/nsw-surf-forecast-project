"""Load spots.yaml and refuse anything that would quietly break the forecast."""

from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SPOTS_FILE = ROOT / "spots.yaml"

# A generous box around Newcastle to Wollongong. It catches swapped or mistyped numbers.
LAT_RANGE = (-34.7, -32.7)
LON_RANGE = (150.7, 152.0)
SURFLINE_PREFIX = "https://www.surfline.com/surf-report/"


@dataclass(frozen=True)
class Spot:
    id: str
    name: str
    region: str
    lat: float
    lon: float
    faces: float
    surfline_url: str | None = None
    check: dict[str, str] = field(default_factory=dict)


def load_spots(path: Path = SPOTS_FILE) -> list[Spot]:
    rows = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    spots = [_spot(row) for row in rows]
    ids = [s.id for s in spots]
    repeated = sorted({i for i in ids if ids.count(i) > 1})
    if repeated:
        raise ValueError(f"{path}: these ids are used more than once: {repeated}")
    return spots


def _spot(row: dict) -> Spot:
    spot = Spot(**{**row, "check": row.get("check") or {}})
    problems = []
    if not LAT_RANGE[0] <= spot.lat <= LAT_RANGE[1]:
        problems.append(f"lat {spot.lat} is not between Newcastle and Wollongong")
    if not LON_RANGE[0] <= spot.lon <= LON_RANGE[1]:
        problems.append(f"lon {spot.lon} is not on this stretch of coast")
    if not 0 <= spot.faces < 360:
        problems.append(f"faces must be from 0 to 359, not {spot.faces}")
    if spot.surfline_url and not spot.surfline_url.startswith(SURFLINE_PREFIX):
        problems.append(f"surfline_url must start with {SURFLINE_PREFIX}")
    if not set(spot.check) <= {"position", "direction"}:
        problems.append("check can only hold 'position' and 'direction'")
    if problems:
        raise ValueError(f"spot {spot.id!r}: " + "; ".join(problems))
    return spot
