# NSW surf forecast

A mobile web page that lists surf spots near you, from Newcastle to Wollongong,
that look good on the day you pick.

**The page:** https://eden-c.github.io/nsw-surf-forecast-project/ (once GitHub Pages is on)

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
| `collector/` | Collects Surfline ratings on your laptop. |
| `training/` | Learns from those ratings. |
| `.github/workflows/` | The daily refresh, and the tests on pull requests. |

## Collecting Surfline ratings

This runs on your own laptop, never on GitHub. Set it up once:

    pip install -e ".[collector]"
    playwright install chromium

**By hand.** Open a spot's page in Chrome or Edge and choose Save page as > "Webpage, Single
File". Within 12 hours, run:

    python -m collector import ~/Downloads/Narrabeen.mhtml

**With the collector.** Surfline's terms are reported to ban automated access, and this is
automated access, so read them first and decide for yourself.

    python -m collector login      # once, to log in yourself in the window that opens
    python -m collector collect    # once a day

It opens each spot that has a Surfline address in `spots.yaml`, one at a time, 30 seconds
apart. If Surfline blocks it, it stops and tells you.

Both ways save the Open-Meteo forecast alongside the ratings.

**The page reader is untested.** It was written without seeing a real page, so compare what it
prints with the page. The top of `collector/reader.py` says how to fix it. Pages are kept, so
`python -m collector reread` can read them all again afterwards.

Everything stays in the `private` folder, which git ignores. Don't share that folder: it holds
your Surfline login.

## Training a classifier

    pip install -e ".[training]"
    python -m training --synthetic        # try the code on invented data; never saves a model
    python -m training                    # compare the models on the ratings you collected
    python -m training --save boosting    # also save one, trained on every date

It compares a baseline that always says green, logistic regression and gradient boosting, next
to the rough estimate. For each one it prints precision and recall for green, measured on the
latest quarter of your collection dates. Hours close together are much alike, so treat small
differences as noise.

It needs ratings from at least 8 dates, read by a verified page reader. More dates with
different swells will teach it more than more hours will.

The web page can't use a trained model yet. It still shows the rough estimate.

## How the rough estimate works

Every daylight hour at every beach gets a score from 0 to 100. Green means 60 or more.
It is a set of rules of thumb in `surf/score.py`. It is not Surfline's rating.

    score = 100 x size x period x wind

| Part | Full marks | No marks |
| --- | --- | --- |
| Size at the beach | 1.4 to 2.2 m | under 0.4 m, or over 5 m |
| Swell period | 9.5 seconds or more | 5 seconds or less |
| Wind | light, or off the land up to 30 km/h | 40 km/h or more off the sea |

- **Swell angle** works through size. Swell coming straight at the beach keeps its full
  height. At 45 degrees off it keeps 85%, at 90 degrees 40%, and from behind, nothing.
- **Two swells** at once are combined into one height and one period.
- **Wind along the beach** counts half as much as wind off the sea.
- **Tide, sandbars, reefs and headlands** are ignored.
- **Periods** are averages, because that is what Open-Meteo gives. Surf sites show the peak
  period, which reads about 2 seconds longer. So 6.5, 8.2 and 9.5 seconds here match about
  8, 10 and 12 there.
- **Waves are read 14 km out to sea, and wind 5 km out.** On the coast itself, the wave model's
  squares are partly sheltered and wind slowed by the land reads too light.
