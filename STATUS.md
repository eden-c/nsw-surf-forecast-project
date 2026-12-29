# Status

> **The forecast is real.** On 29 December 2026 Open-Meteo gave 9 days of waves and 16 of wind,
> so the page covers 9 days. **None of them has a green spot.** It's a small week with one windy
> south swell. The best hour is 8 am on Saturday 2 January at Catherine Hill Bay, which scores
> 57. Green needs 60.

> **Not on GitHub yet.** No repository was attached to this session, so nothing is pushed and
> there is no pull request. Everything is committed on the branch `claude/surf-forecast`.

All seven stages are built. All 165 tests pass on Python 3.11, 3.13 and 3.14.

## Your next steps

1. **Create the repository.** Use the form in the Claude session. Name it `surf-forecast` and
   make it public, because GitHub Pages is only free for public repositories. I can then push
   everything and open the pull request.
2. **Turn on GitHub Pages before you merge.** In the repository, go to Settings > Pages >
   Build and deployment > Source, and pick **GitHub Actions**.
3. **Merge the pull request** from `claude/surf-forecast` into `main`.
4. **Check the first run.** Merging starts "Daily forecast" in the Actions tab. When it
   finishes, open `https://YOUR-NAME.github.io/surf-forecast/` on your phone and tap "Use my
   location". If it failed with "Daily API request limit exceeded", press Run workflow after
   11 am Sydney time, when the limit resets (10 am in winter).
5. **Check the spots.** 11 of them have a `check` note in `spots.yaml`. Add any Surfline
   addresses you know, too. Only three spots have one, and the collector skips the rest.
6. **Set up your laptop.** You need Python 3.11 or newer.

       git clone https://github.com/YOUR-NAME/surf-forecast.git
       cd surf-forecast
       python3 -m venv .venv            # Windows: py -m venv .venv
       source .venv/bin/activate        # Windows: .venv\Scripts\activate
       pip install -e ".[collector,training]"
       playwright install chromium

7. **Try the page reader on a real page.** Open a spot on Surfline in Chrome and choose Save
   page as > "Webpage, Single File". Then run this and compare what it prints with the page:

       python -m collector import ~/Downloads/NAME-OF-FILE.mhtml

   It will probably be wrong at first. Give the saved page to Claude and ask it to fix
   `collector/reader.py`. When it's right, set `VERIFIED = True` in `collector/reader.py` and
   run `python -m collector reread`. Keep the saved page out of the public repository, because
   it may contain your account details.
8. **Collect ratings once a day.** Either save pages by hand and import them within 12 hours,
   or use the collector:

       python -m collector login        # once, to log in yourself
       python -m collector collect      # daily

   **Read Surfline's terms before using `collect`.** They are reported to ban "any robot,
   spider, scraper or other automated means" of access. I only have that from
   [another project](https://github.com/bengro/surfline-mcp), because I didn't open Surfline's
   site. Importing pages you saved by hand involves no automation.
9. **Train a model** once you have ratings from at least 8 dates, and ideally 30 or more:

       python -m training

   If one clearly beats the rough estimate, the next job is to put it on the page. That part
   isn't built.

## What works

- **The real forecast**, from Open-Meteo to the finished page.
- **The page.** Location button, suburb list if location is refused, day picker, and green
  spots by distance with best time, swell and wind. Tested in Chrome at phone width. In
  `docs/screenshots`, pictures 1 to 7 use labelled sample data so there is something green to
  show. Picture 8 is the real forecast.
- **The forecast code's safety checks.** It copes with gaps, retries short outages, refuses bad
  data, and leaves the last good page alone when something fails.
- **The daily job's steps**, run here in a clean copy.
- **Importing, storing and re-reading saved pages**, using a page I made up.
- **Training**, using invented ratings. No model was saved.

## What is untested

- **The jobs on GitHub.** They pass a workflow checker but have never run there.
- **The Surfline page reader.** It was written without seeing a real page.
- **The collector.** I never ran it. The browser window and your saved login are untried.
- **Training on real ratings.**
- **Real phones, and Safari.** I only had Chrome.
- **Whether green means good surf.** Compare it with what you see at the beach.

## Decisions I made

**Spots**
- 25 spots, denser around Sydney. I left out Sandon Point because it is a point break that
  bends swell around a corner, which a simple score gets wrong.
- Positions and directions come from CoastSat's beach survey lines, not from memory. They
  agree with GeoNames place locations.
- 11 spots have a `check` note in `spots.yaml` where the beach curves a lot or I had to
  choose which part of it to use.

**Forecast data**
- Each run asks for 16 days, the most Open-Meteo allows, then counts how many really came
  back. Waves stop first, so expect 9 days on the page.
- Waves are read 14 km out to sea. The wave model works in 8 km squares, and those on the coast
  are partly sheltered. Manly's was inside Sydney Harbour.
- Wind is read over the water, 5 km out. Open-Meteo prefers land by default, and that made a
  40 km/h southerly on 1 January look like 20. The page would have called 16 blown-out beaches
  green that day.
- One request covers all 25 spots, so a run uses roughly 60 of the 10,000 free calls a day.
- If a real forecast can't be fetched, the run fails. It never falls back to sample data.
- Replies with the wrong units, missing spots or a far-away location are refused.
- Sample data carries a mark inside the data itself, which switches on the page's warning.

**Rough score**
- Size, period and wind multiply together, so one bad part sinks the hour.
- Swell angle shrinks the wave height instead of the score. That lets a big south swell
  suit sheltered Manly while being too big for open beaches.
- Open-Meteo gives average periods, not the longer peak periods surf sites show. I compared 92
  days of its averages with the peaks from three other wave models, then converted the marks.
- Green starts at 60. That is my judgement and has not been compared with real surf. Over the 92
  days to 29 December, each of seven beaches from Merewether to North Wollongong would have been
  green on 17% to 41% of days, mostly in the mornings.
- Point breaks score too low in swell that bends around a corner.

**Web page**
- Your location is held in memory only. It isn't saved or sent, and the page's security
  policy blocks connections to any other site. A suburb you pick is remembered.
- Before you share a location, green spots are listed north to south, so the page is
  useful straight away.
- Distances are straight lines. Broken Bay makes Whale Beach look close to MacMasters
  Beach when the drive is well over an hour.
- Each day shows how many spots are green. A day with none names its best hour and points to the
  next day that has some.
- Hours already past and hours in the dark are never offered.
- Swell shown is the height out at sea, in metres. Wind is in km/h, over the water.

**Daily job**
- It runs at 3:43 am and 11:43 am Sydney time (an hour earlier in winter). A new wave
  forecast is ready before each run.
- The second run is there because GitHub's machines share internet addresses, so they can
  hit the same "Daily API request limit exceeded" that I did. That limit resets in between.
- It also runs when something is merged to `main`, or when you press "Run workflow".
- If the forecast can't be fetched, the run fails and the last page stays online. The page
  warns people once its forecast is more than 36 hours old.
- GitHub pauses scheduled jobs in a public repository after 60 days without a commit. If that
  happens, turn the job back on in the Actions tab.
- I added a second small workflow that runs the tests on pull requests, so changes to
  `spots.yaml` get checked too.

**Laptop collector**
- Every page is saved first, then read from the saved copy with the network off. Once the
  reader is fixed against a real page, `reread` goes back over everything, so pages
  collected before then aren't wasted.
- The reader goes by the words on the page, because I couldn't see its code. Its ratings are
  stored as unverified, and training refuses them until you mark the reader as verified.
- It waits 30 seconds between pages and never retries. An error, a redirect, a CAPTCHA or a
  page it can't read ends the run.
- It fetches the forecast before opening the browser, so Surfline isn't visited for nothing.
- An imported page is only paired with a forecast from within 12 hours of saving it. A later
  forecast would know things Surfline didn't at the time.
- Height and wind are stored as worded on the page. Training doesn't use them, because the
  web page won't have them.

**Training**
- Green means a label of Fair or better. I couldn't check where Surfline's green starts, so
  training prints every label with its colour for you to compare.
- The latest quarter of the collection dates is the test. The same hour appears on many
  dates, so hours from the test period are also removed from the earlier dates. Without that,
  models scored well even on random labels.
- The baseline says green every time. A model is only worth using if it beats the rough
  estimate too, so that is in the same table.
- Gradient boosting normally holds out rows at random to decide when to stop. I turned that off.
- Models see only Open-Meteo data and the beach's direction, because that is all the page has.
- Nothing is tuned. There is no point until there are real ratings.
- A model can't be saved if any of its data is synthetic.
