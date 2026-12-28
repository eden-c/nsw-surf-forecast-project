"""Reads the ratings off a Surfline page.

    UNTESTED. This was written without ever seeing a real page, so treat what it reads as a
    guess. Ratings are stored as unverified, and training refuses them, while VERIFIED is False.

It goes by the words on the page, because its code was not available to look at. It finds a
rating such as "FAIR TO GOOD", takes the smallest block around it that also shows a time of
day, and reads the height and wind from that block. The date is the last one shown above it.

To verify it: save a real page, run `python -m collector import`, and compare the table it
prints with the page. Fix what is wrong here, set VERIFIED to True, then run
`python -m collector reread` to read every saved page again.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from playwright.sync_api import Page

from surf.openmeteo import SYDNEY, sydney

VERIFIED = False

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
DAYS_SHOWN = 17  # how far ahead a date on the page can be

SCRIPT = r"""
() => {
  const RATING = /^(flat|very poor|poor|poor to fair|fair|fair to good|good|good to epic|epic)$/i;
  const WEEKDAY = "mon(?:day)?|tue(?:s|sday)?|wed(?:nesday)?|thu(?:rs|rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?";
  const DAY = new RegExp(`^(?:today|tomorrow|${WEEKDAY})\\b.{0,25}$`, "i");
  const TIME = /\b(?:noon|midnight|(?:1[0-2]|0?[1-9])(?::[0-5]\d)? ?[ap]m|(?:[01]?\d|2[0-3]):[0-5]\d)\b/gi;
  const HEIGHT = /\b\d+(?:\.\d+)?(?: ?[-–] ?\d+(?:\.\d+)?)? ?(?:ft|m)\b\+?|\bflat\b/i;
  const WIND = /(?:\b[NESW]{1,3} )?\b\d+ ?(?:kts?|kph|km\/h|mph)\b(?: [NESW]{1,3}\b)?/i;

  // The visible words inside an element, with a space between neighbouring pieces.
  const words = (element) => {
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
    const pieces = [];
    while (walker.nextNode()) {
      if (walker.currentNode.parentElement.checkVisibility()) pieces.push(walker.currentNode.data);
    }
    return pieces.join(" ").replace(/\s+/g, " ").trim();
  };

  // The colour painted on the rating itself, inside it, or else on whatever holds it.
  const colour = (element, block) => {
    const holders = [];
    for (let e = element.parentElement; e && block.contains(e); e = e.parentElement) holders.push(e);
    for (const e of [element, ...element.querySelectorAll("*"), ...holders]) {
      const style = getComputedStyle(e);
      const paint = e instanceof SVGElement ? style.fill : style.backgroundColor;
      if (paint.startsWith("rgb(")) return paint; // see-through colours start with "rgba("
    }
    return null;
  };

  const slots = [];
  let unplaced = 0, day = null, dayElement = null, labelElement = null;
  for (const element of document.body.querySelectorAll("*")) {
    if (element.textContent.length > 200 || !element.checkVisibility()) continue;
    const text = words(element);
    if (DAY.test(text) && !dayElement?.contains(element)) [day, dayElement] = [text, element];
    const label = [text, element.getAttribute("aria-label"), element.getAttribute("title")].find((t) => RATING.test(t));
    if (!label || labelElement?.contains(element)) continue;
    labelElement = element;

    let block = element, times = [];
    while (block && !times.length) {
      times = words(block).match(TIME) ?? [];
      if (!times.length) block = block.parentElement;
    }
    if (!day || new Set(times).size !== 1) {
      unplaced += 1; // no date, no time, or several times to choose from
      continue;
    }
    const all = words(block);
    slots.push({
      day, time: times[0], label, colour: colour(element, block),
      height: all.match(HEIGHT)?.[0] ?? null, wind: all.match(WIND)?.[0] ?? null,
    });
  }
  return { slots, unplaced };
}
"""


@dataclass(frozen=True)
class Slot:
    time: int
    label: str
    colour: str | None
    height: str | None
    wind: str | None


def read(page: Page, seen_at: float) -> tuple[list[Slot], int]:
    """The slots on an open page, and how many ratings had no clear date and time."""
    found = page.evaluate(SCRIPT)
    seen = day = sydney(seen_at).date()
    slots: dict[int, Slot] = {}
    unplaced = found["unplaced"]
    for raw in found["slots"]:
        read_day = which_date(raw["day"], seen, day)
        if read_day is None:
            unplaced += 1
            continue
        day = read_day
        start = int(datetime.combine(day, which_time(raw["time"]), SYDNEY).timestamp())
        # A page may show the same hour twice, say in a summary and a table. Keep the first.
        slots.setdefault(start, Slot(start, raw["label"].upper(), as_hex(raw["colour"]), raw["height"], raw["wind"]))
    return [slots[start] for start in sorted(slots)], unplaced


def which_date(text: str, seen: date, earliest: date) -> date | None:
    """The date meant by "Today", "Thu 12/31", "Thursday 31 December" or just "Thursday".

    None if the text contradicts itself, or the day the page was seen.
    """
    first, *rest = re.findall(r"[a-z]+|\d+", text.lower())
    if first in ("today", "tomorrow"):
        days = [seen if first == "today" else seen + timedelta(days=1)]
        earliest = seen
    else:
        days = [seen + timedelta(days=ahead) for ahead in range(-1, DAYS_SHOWN + 1)]
        days = [day for day in days if WEEKDAYS[day.weekday()] == first[:3]]
    numbers = {int(word) for word in rest if word.isdigit()}
    months = {word[:3] for word in rest} & set(MONTHS)
    for day in days:
        matches = day.day in numbers if numbers else day >= earliest
        if matches and numbers <= {day.day, day.month, day.year} and months <= {MONTHS[day.month - 1]}:
            return day
    return None


def which_time(text: str) -> time:
    text = text.lower()
    if text == "noon":
        return time(12)
    if text == "midnight":
        return time(0)
    hour, minute, half = re.fullmatch(r"(\d+)(?::(\d\d))? ?([ap]m)?", text).groups()
    hour = int(hour)
    if half:
        hour = hour % 12 + (12 if half == "pm" else 0)
    return time(hour, int(minute or 0))


def as_hex(colour: str | None) -> str | None:
    return colour and "#%02x%02x%02x" % tuple(int(float(n)) for n in re.findall(r"[\d.]+", colour)[:3])
