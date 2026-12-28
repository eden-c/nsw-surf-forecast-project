# NSW surf forecast

A mobile web page that lists surf spots near you, from Newcastle to Wollongong,
that look good on the day you pick.

See `STATUS.md` for what works, what is untested and what to do next.

![The page on a phone, with sample data](docs/screenshots/2-closest-first.png)

## Try it on your computer

You need Python 3.11 or newer.

    pip install -e .
    python -m surf.build --source sample
    python -m http.server --directory _site

Then open http://localhost:8000. Use `--source live` for the real forecast.

## Run the tests

    pip install -e ".[dev]"
    playwright install chromium
    pytest

The tests never touch the internet. Add `SAVE_SCREENSHOTS=1` to refresh `docs/screenshots`.

## Where things are

| Path | What it does |
| --- | --- |
| `spots.yaml` | The surf spots. Edit this to add, fix or remove one. |
| `suburbs.yaml` | Suburbs for people who don't share their location. |
| `surf/` | Fetches the forecast, scores it and builds the page. |
| `web/` | The page itself: plain HTML, CSS and JavaScript. |
| `.github/workflows/` | The daily refresh, and the tests on pull requests. |

## How the rough estimate works

Every daylight hour at every beach gets a score from 0 to 100. Green means 60 or more.
It is a set of rules of thumb in `surf/score.py`. It is not Surfline's rating.

    score = 100 x size x period x wind

| Part | Full marks | No marks |
| --- | --- | --- |
| Size at the beach | 1.4 to 2.2 m | under 0.4 m, or over 5 m |
| Swell period | 11 seconds or more | 5 seconds or less |
| Wind | light, or off the land up to 30 km/h | 40 km/h or more off the sea |

- **Swell angle** works through size. Swell coming straight at the beach keeps its full
  height. At 45 degrees off it keeps 85%, at 90 degrees 40%, and from behind, nothing.
- **Two swells** at once are combined into one height and one period.
- **Wind along the beach** counts half as much as wind off the sea.
- **Tide, sandbars, reefs and headlands** are ignored.
- **Periods** are averages, so they read a second or so shorter than on most surf sites.
