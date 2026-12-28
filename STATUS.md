# Status

> **Not on GitHub yet.** No repository was attached to this session, and none of the
> ones I can see is a surf project. Each stage is committed locally, ready to push.

> **The forecast is sample data for now.** This session's network settings block
> `marine-api.open-meteo.com` (waves), and `api.open-meteo.com` (wind) answered
> "Daily API request limit exceeded". Nothing here has read a real wave forecast yet.

## Progress

- [x] 1. Spots
- [ ] 2. Forecast data
- [ ] 3. Rough score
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
