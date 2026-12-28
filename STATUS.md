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
- [ ] 4. Web page
- [ ] 5. Daily job
- [ ] 6. Laptop collector
- [ ] 7. Training pipeline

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
