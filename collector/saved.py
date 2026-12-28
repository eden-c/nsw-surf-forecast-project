"""Opens saved pages with the network off, and works out what they are.

In Chrome or Edge use Save as > "Webpage, Single File". That keeps the colours in one .mhtml
file. "Webpage, Complete" also works if its _files folder stays beside it.
"""

import email
import re
import shutil
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from playwright.sync_api import Browser

from collector import reader
from surf.openmeteo import SYDNEY
from surf.spots import Spot

KINDS = (".mhtml", ".mht", ".html", ".htm")


class NotUsable(ValueError):
    """This file can't be imported as it is."""


def read_file(browser: Browser, file: Path, seen_at: float) -> tuple[list[reader.Slot], int]:
    """What the reader makes of a saved page. Scripts are off, and nothing can reach the internet."""
    context = browser.new_context(java_script_enabled=False, offline=True)
    try:
        context.route(lambda url: not url.startswith("file:"), lambda route: route.abort())
        page = context.new_page()
        page.goto(file.resolve().as_uri())
        return reader.read(page, seen_at)
    finally:
        context.close()


def which_spot(file: Path, spots: list[Spot]) -> Spot:
    """The spot whose Surfline address is written inside the file by the browser that saved it."""
    if file.suffix.lower() in (".mhtml", ".mht"):
        address = _header(file, "Snapshot-Content-Location")
    else:
        text = file.read_text(encoding="utf-8", errors="replace")
        found = re.search(r"<!-- saved from url=\(\d+\)(\S+)", text) or re.search(
            r'<link[^>]+rel="canonical"[^>]+href="([^"]+)"', text
        )
        address = found[1] if found else ""
    for spot in spots:
        if spot.surfline_url and spot.surfline_url.rsplit("/", 1)[-1] in address:
            return spot
    raise NotUsable(
        f"{file.name}: can't tell which spot this is (address: {address or 'not found'}). "
        "Add that address to spots.yaml, or name the spot with --spot."
    )


def when_saved(file: Path) -> float:
    """When the page was saved: written inside .mhtml files, otherwise the file's own date."""
    written = file.suffix.lower() in (".mhtml", ".mht") and _header(file, "Date")
    if not written:
        return file.stat().st_mtime
    saved = parsedate_to_datetime(written)
    return (saved if saved.tzinfo else saved.replace(tzinfo=timezone.utc)).timestamp()


def keep_copy(file: Path, folder: Path) -> Path:
    """Copy a page, with its _files folder if it has one, into `folder`. Returns the copy."""
    folder.mkdir(parents=True, exist_ok=True)
    extras = file.with_name(f"{file.stem}_files")
    if extras.is_dir():
        shutil.copytree(extras, folder / extras.name, dirs_exist_ok=True)
    return Path(shutil.copy2(file, folder))


def sydney_time(text: str) -> float:
    """For --saved-at "2026-12-30 07:15"."""
    return datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=SYDNEY).timestamp()


def _header(file: Path, name: str) -> str:
    with file.open("rb") as f:
        return email.message_from_binary_file(f).get(name, "")
