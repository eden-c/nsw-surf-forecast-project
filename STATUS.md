# Status

> **Not yet tried on the real Surfline.** It can only run on your laptop, so every test so far
> has used made-up answers. Your first `npm start` is the real test.

This version lives on the `surfline` branch. All 41 tests pass on Windows, macOS and Linux.

## Your next steps

1. **Set it up on your laptop.** Follow "Set it up, once" in `README.md`, then run `npm start`.
2. **Check it against Surfline.** Pick three or four spots and compare the rating, surf and wind
   for the same hour on surfline.com. If something differs, tell Claude which spot and hour.
3. **If it stops,** tell Claude the message it gives. Never share `surfline-mcp/.env`, which
   holds your password.
4. **Try your phone** with `npm run phone`.
5. **Once you're happy, merge it.** Open
   [this comparison](https://github.com/eden-c/nsw-surf-forecast-project/compare/main...surfline),
   create a pull request and merge it. Until then, `main` keeps the old version, and its daily
   job fails twice a day because GitHub Pages is off.

## What works, with made-up answers

- `npm run setup` downloads and builds surfline-mcp, and saves your login where only your user
  account can read it.
- The real surfline-mcp program logs in once and gets all 25 spots, one at a time.
- It stops at the first refusal: a block, too many requests, a wrong password or an odd answer.
  If the connection drops, it tries again after an hour.
- A spot Surfline doesn't know or doesn't rate is named on the page, and the rest still show.
- The page: closest first, day picker, best time, Sydney times, suburb picker, dark mode.
- Your location stays in your browser.

## What's untested

- **Everything that depends on the real Surfline:** logging in, whether it lets the tool
  through, and whether its answers look as expected. Two good signs: surfline-mcp's author
  checked it against Surfline on 19 September 2026, and this project reads real answers from
  2023 correctly.
- **22 of the 25 spot addresses.** You gave three. The rest come from a public list, and each
  one matches by name and is within 1 km. The page says so if one turns out to be more than
  5 km off.
- **Real phones.** The tests use Chrome at phone width.
- **Tailscale,** for using your phone's location or opening the page away from home.

## Decisions

- **Green means Fair or better** on Surfline's own scale.
- **It runs only on your laptop.** Your password and Surfline's forecasts shouldn't be on GitHub,
  and Surfline locks accounts that are used in several places at once.
- **It goes slowly on purpose.** One spot at a time with a 10-second pause, and no spot more than
  once in 8 hours. An update is about 150 requests.
- **It uses one exact version of surfline-mcp** (`a545547`). Claude read all of that version's
  own code: it sends your login only to Surfline and doesn't save it anywhere else. One package
  it uses, `impit`, comes ready-built, so its code hasn't been read.
- **It skips the tool's "surfable hours" answers,** which are wrong for Sydney. They miss the
  morning, and leave out hours rated Fair to good or Epic.
- **Best time** is the longest unbroken stretch at the day's best rating, in daylight.
- **Surf height instead of swell,** because the tool doesn't fetch swell size, period or
  direction.
- **Seven days,** because that's as far ahead as the tool goes.

`npm audit` lists 10 problems in packages surfline-mcp installs. They are in web-server and
sign-in code that this project doesn't use.

## What this replaces

The rough score, the page collector, the training pipeline, the daily job and the GitHub Pages
site. They're all still on `main` until you merge.
