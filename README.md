# Green surf spots near you

A page that lists the surf spots near you, from Newcastle to Wollongong, that Surfline rates
green (Fair or better) on the day you pick. Closest first.

The ratings are Surfline's own. [surfline-mcp](https://github.com/bengro/surfline-mcp) fetches
them with your paid account, and everything runs on your laptop. `STATUS.md` says what has been
tested and what hasn't.

![The page on a phone, with made-up ratings](docs/screenshots/1-closest-first.png)

## Before you start

- **Surfline probably doesn't allow this.** Its [terms](https://www.surfline.com/terms-of-use)
  ban automated access, and it blocks programs, so surfline-mcp makes its requests look like
  Chrome's. Surfline could lock your account. That's your call to make.
- **Keep it to yourself.** Don't put the page, the `private` folder or the `surfline-mcp` folder
  online. Git already ignores both folders.

## Set it up, once

Install [Node 26](https://nodejs.org) and [Git](https://git-scm.com). Then open Terminal (on
Windows, open Command Prompt, because PowerShell often refuses to run `npm`):

    git clone https://github.com/eden-c/nsw-surf-forecast-project.git
    cd nsw-surf-forecast-project
    npm run setup

The last command downloads surfline-mcp, builds it, and asks for your Surfline email and
password. They're saved only on your laptop, in `surfline-mcp/.env`, and sent only to Surfline.

If you sign in to Surfline with Apple, set a Surfline password on surfline.com first. Never type
your Apple password here.

## Use it

    npm start

The page opens in your browser and fills in over about 5 minutes, one spot at a time. Keep the
window open while you use the page. Ctrl+C stops it.

**If you're only free from a certain time,** such as after dropping someone at the airport, choose
where you'll be and set "Free from". The page then lists the spots you can still get to while
they're green, best rating first. Drive times are estimates for light traffic.

Surf heights are on the Hawaiian scale, like surfline.com's in Australia. That's about half the
height of the wave's face.

It keeps what it fetched and asks Surfline again only once a forecast is 8 hours old. If
Surfline refuses, it stops, says why, and doesn't ask again until you restart it.

## On your phone

    npm run phone

This also prints an address for phones on the same Wi-Fi. Use it at home only, because anyone on
that Wi-Fi can open the page. If your laptop asks whether to allow incoming connections, say yes.

Phones share their location only with secure (https) pages, so here you choose a suburb instead.

**To use your phone's location, or open the page away from home,** you can try
[Tailscale](https://tailscale.com), which links your own devices privately. Nobody has tested
this part yet:

1. Install it on your laptop and phone, and
   [turn on HTTPS](https://tailscale.com/docs/how-to/set-up-https-certificates).
2. On the laptop, leave `npm start` running, and in a second window run
   `tailscale serve --bg 8000`.
3. Open the https address it prints on your phone.

Don't use `tailscale funnel`. It would make the page public.

## If it stops

| It says | What to do |
| --- | --- |
| Surfline blocked the request | Leave it for a day. If it happens again, surfline-mcp may need updating. |
| Surfline says it was asked too often | Leave it for a day. |
| Surfline didn't accept your email and password | Run `npm run setup` and type them again. |
| Surfline couldn't be reached | Check your internet. It tries again by itself after an hour. |
| Surfline's answer wasn't laid out as expected | Show Claude the file `private/unreadable.json`. |

Never show anyone `surfline-mcp/.env`. Your password is in it.

## Change the spots

Edit `spots.json`, then restart. Each spot needs a name, a region, its latitude and longitude,
and the address of its page on surfline.com. A spot you add gets a rougher drive time, worked out
from the straight-line distance, until someone adds its routes to `drives.json`.

## Ask Claude about the surf

You can also connect surfline-mcp to Claude Code on your laptop. Use the full path to this
folder, both times:

    claude mcp add --scope user surfline -- node --require "/full/path/nsw-surf-forecast-project/lib/surf-scale.cjs" "/full/path/nsw-surf-forecast-project/surfline-mcp/dist/presentation/mcp/server.js"

The first file makes its surf heights match surfline.com's.

Tell Claude to use `get_spot_forecast`. The tool's "surfable hours" answers are wrong for
Sydney: they miss the morning, and leave out hours rated Fair to good or Epic.

## Run the tests

    npm ci
    npx playwright install chromium
    npm run setup
    npm test

They run the real surfline-mcp with made-up answers in place of its network calls, so they never
contact Surfline. In macOS or Linux, put `SAVE_SCREENSHOTS=1` in front of `npm test` to refresh
`docs/screenshots`.

## Where things are

| Path | What it does |
| --- | --- |
| `spots.json` | The surf spots and their Surfline pages. |
| `suburbs.json` | Suburbs, and the airport, for people who don't share their location. |
| `drives.json` | Minutes by road from each suburb to each spot, in light traffic. |
| `setup.js` | Gets surfline-mcp ready. |
| `start.js` | Updates the forecast and serves the page. |
| `lib/` | Talks to surfline-mcp, reads its answers, and serves the page's files. |
| `web/` | The page itself: plain HTML, CSS and JavaScript. |
| `test/` | The tests and their made-up forecasts. |

## Credits

- Ratings, surf, wind, tides and weather: [Surfline](https://www.surfline.com), for your own use
  only.
- Fetching them: [surfline-mcp](https://github.com/bengro/surfline-mcp) by bengro.
- Most of the spots' Surfline addresses: [surf-report](https://github.com/uxhawk/surf-report) by
  uxhawk.
- Beach positions: [CoastSat](https://zenodo.org/records/15614554), CC BY 4.0.
- Suburbs: [GeoNames](https://www.geonames.org), CC BY 4.0.
- Drive times: worked out with [OSRM](https://project-osrm.org) from map data ©
  [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). `drives.json` is
  available under the [ODbL](https://opendatacommons.org/licenses/odbl/1-0/).
