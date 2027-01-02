# Status

> **It works on the real Surfline.** The first run, on a Mac on 2 January 2027, loaded all 25
> spots with no errors. You checked the data and it looked right, **except the surf heights**:
> they were about double the ones on surfline.com. That's fixed, but the fix hasn't been tried
> on the real Surfline yet.

All 53 tests pass on Windows, macOS and Linux.

## Your next steps

1. **After the next update, compare a few surf heights and tides with surfline.com.** They should
   match. Until then, older heights are marked "face height", and there are no tides or weather.
2. **Try your phone** with `npm run phone`.
3. **If it stops,** tell Claude the message it gives. Never share `surfline-mcp/.env`, which
   holds your password.

## What works

On the real Surfline:

- `npm run setup` downloads and builds surfline-mcp, and saves your login where only your user
  account can read it.
- `npm start` logs in and gets 7 days for all 25 spots, one at a time.
- Every spot's Surfline address is for a rated spot within 5 km of the right place.

Tested with made-up answers only:

- It stops at the first refusal: a block, too many requests, a wrong password or an odd answer.
  If the connection drops, it tries again after an hour.
- A spot Surfline doesn't know or doesn't rate is named on the page, and the rest still show.
- The page: closest first, day picker, best time, Sydney times, suburb picker, dark mode.
- "Free from": pick a place and a time, such as Sydney Airport from 5:30 am. It lists the spots you
  can still get to while they're green, best rating first, then the shortest drive.
- Tides and weather on each card. If Surfline leaves them out or changes how they look, the card
  goes without them and everything else still works.
- Your location stays in your browser.

## What's untested

- **Tides and weather from the real Surfline.** Their layout comes from surfline-mcp's own code and
  two other public projects. If `npm start` prints "no tides" or "no weather" beside a spot, tell
  Claude.
- **Surf heights on surfline.com's scale.** The tests only use made-up answers. If Surfline still
  sends face heights, the page marks them instead of passing them off as surfline.com's.
- **Whether Surfline keeps letting it through.** It has worked once. Surfline could block it or
  change its answers at any time.
- **Real phones.** The tests use Chrome at phone width.
- **Tailscale,** for using your phone's location or opening the page away from home.

## Decisions

- **Green means Fair or better** on Surfline's own scale.
- **It runs only on your laptop.** Your password and Surfline's forecasts shouldn't be on GitHub,
  and Surfline can lock accounts that are used in several places at once.
- **It goes slowly on purpose.** One spot at a time with a 10-second pause, and no spot more than
  once in 8 hours. An update is about 150 requests.
- **It uses one exact version of surfline-mcp** (`a545547`). Claude read all of that version's
  own code: it sends your login only to Surfline and doesn't save it anywhere else. One package
  it uses, `impit`, comes ready-built, so its code hasn't been read.
- **It skips the tool's "surfable hours" answers,** which are wrong for Sydney. They miss the
  morning, and leave out hours rated Fair to good or Epic.
- **Best time** is the longest unbroken stretch at the day's best rating, in daylight.
- **Drive times are estimates for light traffic,** rounded up to 5 minutes. `drives.json` holds
  real routes from each suburb to each spot, because straight lines are badly wrong across the
  water: Palm Beach to MacMasters Beach is 14 km, but 109 minutes by road.
- **Your own location is never sent anywhere to get a drive time.** The page uses the nearest
  suburb's routes, and allows for how much closer or further away you are. For 100 random places,
  9 in 10 drives came within about 8 minutes of the real route.
- **With a "free from" time, an hour counts** only if you'd get there with at least half of it
  left. The time isn't remembered, so yesterday's can't hide today's surf.
- **Surf heights are on the Hawaiian scale,** like surfline.com's in Australia: about half the
  height of the wave's face. surfline-mcp asks for feet under a name Surfline doesn't seem to
  use, and gets face heights. `lib/surf-scale.cjs` changes that one setting as the tool starts,
  so the downloaded code stays as it was read, and there are no extra requests.
- **Surf height instead of swell,** because the tool doesn't fetch swell size, period or
  direction.
- **Seven days,** because that's as far ahead as the tool goes.

`npm audit` lists 10 problems in packages surfline-mcp installs. They are in web-server and
sign-in code that this project doesn't use.

## What this replaces

The rough score, the page collector, the training pipeline, the daily job and the GitHub Pages
site. They're no longer in the project, but you can still
[browse that version](https://github.com/eden-c/nsw-surf-forecast-project/tree/4c8d5b22185246a0a153dbe29a642222bf9b5ecb).
