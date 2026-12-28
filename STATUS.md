# Status

> **Not on GitHub yet.** No repository was attached to this session, and none of the
> ones I can see is a surf project. Each stage is committed locally, ready to push.

> **The forecast is sample data for now.** This session's network settings block
> `marine-api.open-meteo.com` (waves), and `api.open-meteo.com` (wind) answered
> "Daily API request limit exceeded". Nothing here has read a real wave forecast yet.

## Progress

- [x] 1. Spots
- [x] 2. Forecast data
- [x] 3. Rough score
- [x] 4. Web page
- [x] 5. Daily job
- [x] 6. Laptop collector (written, never run)
- [x] 7. Training pipeline (tested on invented data only)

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
  back. Its wave model runs about 10 days, so expect about 10 on the page.
- One request covers all 25 spots, so a run uses roughly 60 of the 10,000 free calls a day.
- If a real forecast can't be fetched, the run fails. It never falls back to sample data.
- Replies with the wrong units, missing spots or a far-away location are refused.
- Sample data carries a mark inside the data itself, which switches on the page's warning.

**Rough score**
- Size, period and wind multiply together, so one bad part sinks the hour.
- Swell angle shrinks the wave height instead of the score. That lets a big south swell
  suit sheltered Manly while being too big for open beaches.
- Green starts at 60. That is my judgement and has not been compared with real surf.
- Point breaks score too low in swell that bends around a corner.

**Web page**
- Your location is held in memory only. It isn't saved or sent, and the page's security
  policy blocks connections to any other site. A suburb you pick is remembered.
- Before you share a location, green spots are listed north to south, so the page is
  useful straight away.
- Distances are straight lines. Broken Bay makes Whale Beach look close to MacMasters
  Beach when the drive is well over an hour.
- Each day shows how many spots are green, and a day with none points to the next that has some.
- Hours already past and hours in the dark are never offered.
- Swell shown is the height out at sea, in metres. Wind is in km/h.

**Daily job**
- It runs at 3:43 am and 11:43 am Sydney time (an hour earlier in winter). A new wave
  forecast is ready before each run.
- The second run is there because GitHub's machines share internet addresses, so they can
  hit the same "Daily API request limit exceeded" that I did. That limit resets in between.
- It also runs when something is merged to `main`, or when you press "Run workflow".
- If the forecast can't be fetched, the run fails and the last page stays online. The page
  warns people once its forecast is more than 36 hours old.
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
