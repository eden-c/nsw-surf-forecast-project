"""The private folder: the database, the saved pages and the browser profile. Git ignores it all.

A page and the forecast fetched with it share a `forecast_id`. All times are Unix seconds.
"""

import sqlite3
from datetime import date
from pathlib import Path

from surf.openmeteo import VARIABLES, sydney
from surf.spots import ROOT

PRIVATE = ROOT / "private"
NEAR = 12 * 3600  # a forecast this close to a page counts as being from the same time

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS forecasts (
    id INTEGER PRIMARY KEY,
    fetched_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS forecast_hours (
    forecast_id INTEGER NOT NULL REFERENCES forecasts,
    spot_id TEXT NOT NULL,
    time INTEGER NOT NULL,
    {", ".join(f"{name} REAL" for name in VARIABLES)},
    PRIMARY KEY (forecast_id, spot_id, time)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pages (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL CHECK (source IN ('browser', 'import', 'synthetic')),
    spot_id TEXT NOT NULL,
    seen_at INTEGER NOT NULL,             -- when the page was open in a browser
    file TEXT UNIQUE,                     -- the saved page, inside the private folder
    forecast_id INTEGER REFERENCES forecasts,
    reader_verified INTEGER NOT NULL DEFAULT 0,  -- 1 once the reader is checked on real pages
    UNIQUE (spot_id, seen_at)
);
CREATE TABLE IF NOT EXISTS ratings (      -- one row per time slot, worded as on the page
    page_id INTEGER NOT NULL REFERENCES pages,
    time INTEGER NOT NULL,
    label TEXT NOT NULL,
    colour TEXT,
    height TEXT,
    wind TEXT,
    PRIMARY KEY (page_id, time)
) WITHOUT ROWID;
"""


class Store:
    def __init__(self, folder: Path = PRIVATE):
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.folder = folder
        self.db = sqlite3.connect(folder / "surf.db")
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)

    def add_forecast(self, fetched_at: float, hours_by_spot: dict[str, list[dict]]) -> int:
        columns = ("forecast_id", "spot_id", "time", *VARIABLES)
        with self.db:
            forecast_id = self.db.execute("INSERT INTO forecasts (fetched_at) VALUES (?)", (int(fetched_at),)).lastrowid
            self.db.executemany(
                f"INSERT INTO forecast_hours ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
                (
                    (forecast_id, spot_id, hour["time"], *(hour[name] for name in VARIABLES))
                    for spot_id, hours in hours_by_spot.items()
                    for hour in hours
                ),
            )
        return forecast_id

    def forecast_near(self, spot_id: str, when: float) -> int | None:
        """The stored forecast for this spot fetched closest to `when`, if one is near enough."""
        row = self.db.execute(
            """SELECT id FROM forecasts
               WHERE ABS(fetched_at - :when) <= :near
                 AND EXISTS (SELECT 1 FROM forecast_hours WHERE forecast_id = id AND spot_id = :spot)
               ORDER BY ABS(fetched_at - :when) LIMIT 1""",
            {"when": when, "near": NEAR, "spot": spot_id},
        ).fetchone()
        return row and row["id"]

    def add_page(self, source: str, spot_id: str, seen_at: float, file: Path | None, forecast_id: int | None) -> int:
        name = file and file.relative_to(self.folder).as_posix()
        with self.db:
            return self.db.execute(
                "INSERT INTO pages (source, spot_id, seen_at, file, forecast_id) VALUES (?, ?, ?, ?, ?)",
                (source, spot_id, int(seen_at), name, forecast_id),
            ).lastrowid

    def has_page(self, spot_id: str, seen_at: float) -> bool:
        found = self.db.execute("SELECT 1 FROM pages WHERE spot_id = ? AND seen_at = ?", (spot_id, int(seen_at)))
        return found.fetchone() is not None

    def set_ratings(self, page_id: int, slots: list, verified: bool) -> None:
        """Store what was read from a page, replacing whatever was read from it before."""
        with self.db:
            self.db.execute("DELETE FROM ratings WHERE page_id = ?", (page_id,))
            self.db.executemany(
                "INSERT INTO ratings (page_id, time, label, colour, height, wind) VALUES (?, ?, ?, ?, ?, ?)",
                ((page_id, s.time, s.label, s.colour, s.height, s.wind) for s in slots),
            )
            self.db.execute("UPDATE pages SET reader_verified = ? WHERE id = ?", (int(verified), page_id))

    def pages(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM pages ORDER BY seen_at").fetchall()

    def collection_dates(self) -> set[date]:
        """The Sydney dates on which at least one rating was collected."""
        rows = self.db.execute("SELECT DISTINCT seen_at FROM pages JOIN ratings ON page_id = id")
        return {sydney(row["seen_at"]).date() for row in rows}
