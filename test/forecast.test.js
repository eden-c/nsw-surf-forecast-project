// Turning Surfline's answers into the page's words, and deciding when to ask for more.

import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { test } from "node:test";
import { Forecasts, FRESH_FOR, readForecast } from "../lib/forecast.js";
import { SurflineProblem } from "../lib/surfline.js";

const require = createRequire(import.meta.url);
const { HOUR, START, idOf, spotForecast } = require("./invented.cjs");
const spots = require("../spots.json");
const narrabeen = spots.find((spot) => spot.name === "Narrabeen");

const clock = (time) => new Date(time * 1000).toLocaleTimeString("en-AU", { timeZone: "Australia/Sydney", hour: "numeric" });
const answerFor = (spot, change = () => {}) => {
  const answer = structuredClone(spotForecast(idOf(spot)));
  change(answer);
  return answer;
};

test("only Sydney daylight hours are offered, in order", () => {
  const { days } = readForecast(answerFor(narrabeen), narrabeen);
  assert.deepEqual(Object.keys(days), ["2027-01-05", "2027-01-06", "2027-01-07", "2027-01-08", "2027-01-09", "2027-01-10", "2027-01-11"]);
  for (const hours of Object.values(days)) {
    assert.equal(hours.length, 14);
    assert.equal(clock(hours[0].time), "6 am"); // sunrise is 5:52
    assert.equal(clock(hours.at(-1).time), "7 pm"); // sunset is 8:09
  }
});

test("the end of daylight saving doesn't shift the hours", () => {
  // The clocks go back at 3 am on Sunday 4 April 2027. Sunrise moves from 7:07 to 6:08.
  const midnights = [Date.UTC(2027, 3, 2, 13) / 1000, Date.UTC(2027, 3, 3, 13) / 1000];
  const sunrises = [midnights[0] + 7 * HOUR + 420, midnights[1] + 7 * HOUR + 480];
  const answer = answerFor(narrabeen, ({ ratings, surf, wind, sunlight }) => {
    for (const list of [ratings.data.rating, surf.data.surf, wind.data.wind]) list.forEach((hour, i) => (hour.timestamp = midnights[0] + i * HOUR));
    sunlight.data.sunlight = sunrises.map((sunrise) => ({ sunrise, sunset: sunrise + 11.7 * HOUR }));
  });
  const { days } = readForecast(answer, narrabeen);
  assert.deepEqual(Object.entries(days).map(([date, hours]) => [date, clock(hours[0].time)]), [["2027-04-03", "7 am"], ["2027-04-04", "6 am"]]);
});

test("Surfline's own labels come through untouched, including the two surfline-mcp leaves out", () => {
  const labels = ["VERY_POOR", "POOR", "POOR_TO_FAIR", "FAIR", "FAIR_TO_GOOD", "GOOD", "EPIC"];
  const answer = answerFor(narrabeen, ({ ratings }) => labels.forEach((key, i) => (ratings.data.rating[6 + i].rating = { key, value: i })));
  assert.deepEqual(readForecast(answer, narrabeen).days["2027-01-05"].slice(0, 7).map((hour) => hour.rating), labels);
});

test("surf and wind are put into words, in the units Surfline says it used", () => {
  const first = (change) => readForecast(answerFor(narrabeen, change), narrabeen).days["2027-01-05"][0];
  const surf = (values, unit = "FT") => first(({ surf }) => ((surf.data.surf[6].surf = values), (surf.associated.units = { waveHeight: unit }))).surf;
  assert.equal(surf({ min: 3, max: 4, plus: false, humanRelation: "Waist to chest" }), "3–4 ft, waist to chest");
  assert.equal(surf({ min: 4, max: 6, plus: true, humanRelation: "Chest to 1ft overhead" }), "4–6+ ft, chest to 1ft overhead");
  assert.equal(surf({ min: 2, max: 2, plus: false, humanRelation: "" }), "2 ft");
  assert.equal(surf({ min: 0, max: 0, plus: false, humanRelation: "Flat" }), "flat");
  assert.equal(surf({ min: null, max: null, plus: false, humanRelation: null }), "", "missing isn't the same as flat");
  assert.equal(surf({ min: 0.6, max: 0.9, plus: false, humanRelation: "Waist to chest" }, "M"), "0.6–0.9 m, waist to chest");

  const wind = (values, unit = "KTS") => first(({ wind }) => (Object.assign(wind.data.wind[6], values), (wind.associated.units = { windSpeed: unit }))).wind;
  assert.equal(wind({ speed: 10, direction: 292.5, directionType: "Offshore", gust: 15 }), "19 km/h WNW, offshore, gusts 28");
  assert.equal(wind({ speed: 10, direction: 359, directionType: "CROSS_SHORE", gust: 15 }, "MPH"), "16 km/h N, cross-shore, gusts 24");
  assert.equal(wind({ speed: 10, direction: 0, directionType: null, gust: null }), "19 km/h N");
  assert.equal(wind({ speed: null, direction: null, directionType: null, gust: null }), "", "missing isn't the same as calm");
  assert.throws(() => wind({}, "FURLONGS"), /wind is in FURLONGS/);
  const bare = first(({ surf, wind }) => ((surf.data.surf = []), (wind.data.wind = [])));
  assert.deepEqual([bare.surf, bare.wind], ["", ""], "a gap is left blank");
});

test("surf heights say which scale they're on, going by the answer", () => {
  const read = (units) => readForecast(answerFor(narrabeen, ({ surf }) => ((surf.data.surf[6].surf = { min: 1, max: 3, plus: false, humanRelation: "Waist to chest" }), (surf.associated.units = units))), narrabeen);
  const both = ({ days, scale }) => [scale, days["2027-01-05"][0].surf];
  assert.deepEqual(both(read({ waveHeight: "HI" })), ["HI", "1–3 ft, waist to chest"]);
  assert.deepEqual(both(read({ waveHeight: "FT" })), ["FT", "1–3 ft, waist to chest"]);
  assert.deepEqual(both(read(undefined)), ["FT", "1–3 ft, waist to chest"], "never claims surfline.com's scale without being told");
});

test("tides and weather are put into words, in the units Surfline says it used", () => {
  const { tides } = readForecast(answerFor(narrabeen), narrabeen);
  assert.equal(tides.length, 27, "the hours in between are left out");
  assert.deepEqual(tides.slice(0, 2), [
    { time: START + 5 * HOUR + 12 * 60, type: "high", height: "1.6 m" },
    { time: START + 11 * HOUR + 24.5 * 60, type: "low", height: "0.4 m" },
  ]);
  const inFeet = answerFor(narrabeen, (answer) => (answer.tides = { associated: { units: { tideHeight: "FT" } }, data: { tides: [{ timestamp: START, type: "LOW", height: -0.04 }, { timestamp: START + 1, type: "HIGH", height: 5 }] } }));
  assert.deepEqual(readForecast(inFeet, narrabeen).tides.map((tide) => tide.height), ["0.0 ft", "5.0 ft"]);

  const weather = (values, unit = "C") =>
    readForecast(answerFor(narrabeen, (answer) => (Object.assign(answer.weather.data.weather[6], values), (answer.weather.associated.units = { temperature: unit }))), narrabeen).days["2027-01-05"][0].weather;
  assert.equal(weather({ temperature: 21.6, condition: "MOSTLY_CLOUDY" }), "22°C, mostly cloudy");
  assert.equal(weather({ temperature: 17, condition: "NIGHT_CLEAR" }), "17°C, clear");
  assert.equal(weather({ temperature: 71, condition: "CLEAR" }, "F"), "71°F, clear");
  assert.equal(weather({ temperature: 0, condition: null }), "0°C");
  assert.equal(weather({ temperature: null, condition: "LIGHT_RAIN" }), "light rain");
});

test("missing or odd tides and weather are left out, and everything else stays", () => {
  const plain = readForecast(answerFor(narrabeen), narrabeen).days["2027-01-05"].map((hour) => ({ ...hour, weather: "" }));
  const oddTides = [null, 3, {}, { type: "HIGH" }, { type: "HIGH", timestamp: START, height: "high" }, { type: "LOW", timestamp: null, height: 1 }];
  const oddWeather = [null, 3, {}, { timestamp: START + 6 * HOUR }, { timestamp: START + 7 * HOUR, temperature: "warm", condition: 4 }];
  const odd = [undefined, null, "", 7, [], {}, { data: null }, { data: {} }, { data: { tides: "soon", weather: {} } }, { associated: { units: null }, data: { tides: oddTides, weather: oddWeather } }];
  for (const part of odd) {
    const { days, tides } = readForecast(answerFor(narrabeen, (answer) => Object.assign(answer, { tides: part, weather: part })), narrabeen);
    assert.deepEqual([tides, days["2027-01-05"]], [[], plain], JSON.stringify(part));
  }
});

test("an hour Surfline didn't rate is left out, and the rest of the day stays", () => {
  const answer = answerFor(narrabeen, ({ ratings }) => ((ratings.data.rating[8].rating = null), (ratings.data.rating[9].rating = { key: null, value: null })));
  assert.deepEqual(readForecast(answer, narrabeen).days["2027-01-05"].slice(0, 4).map(({ time }) => clock(time)), ["6 am", "7 am", "10 am", "11 am"]);
});

test("answers that can't be right are refused", () => {
  const refuses = (change, reason) => assert.throws(() => readForecast(answerFor(narrabeen, change), narrabeen), reason);
  const unrated = { message: "Surfline doesn't rate it", scope: "spot" };
  refuses(({ ratings }) => (ratings.data.rating = null), unrated);
  refuses(({ ratings }) => ratings.data.rating.forEach((hour) => (hour.rating = null)), unrated);
  refuses(({ ratings }) => ratings.data.rating.forEach((hour) => delete hour.rating), /an hour has no rating/);
  refuses(({ ratings }) => (ratings.data.rating = ratings.data.rating.filter((_, i) => i % 3 === 0)), /it isn't hour by hour/);
  refuses(({ ratings }) => (ratings.associated.location = { lat: -28.64, lon: 153.62 }), { message: /^its link is for a place \d+ km away$/, scope: "spot" });
  refuses(({ sunlight }) => sunlight.data.sunlight.forEach((day) => (day.sunrise += 11 * HOUR)), /sunrise isn't in the morning/);
  refuses(({ sunlight }) => (sunlight.data.sunlight = []), /sunrise isn't in the morning/);
});

/** Four spots, a clock that only moves when told to, and a record of every question. */
function setUp(answer = (spot) => spotForecast(idOf(spot)), records = {}) {
  const four = spots.slice(0, 4);
  const world = { time: START, asked: [], saved: {}, printed: [], busy: 0 };
  world.forecasts = new Forecasts({
    spots: four,
    records,
    pause: 5,
    now: () => world.time,
    save: (name, data) => (world.saved[name] = structuredClone(data)),
    log: (line) => world.printed.push(line.trim()),
    ask: async (tool, { spotId, days, intervalHours }) => {
      assert.deepEqual([tool, days, intervalHours, world.busy], ["get_spot_forecast", 7, 1, 0], "one question at a time");
      const spot = four.find((s) => idOf(s) === spotId);
      world.asked.push(spot.name);
      world.busy += 1;
      await new Promise((done) => setTimeout(done, 2));
      world.busy -= 1;
      return answer(spot);
    },
  });
  return world;
}
const problem = (message, scope) => {
  throw new SurflineProblem(message, scope);
};

test("each spot is asked about once, then left alone for 8 hours", async () => {
  const world = setUp();
  const began = performance.now();
  await world.forecasts.update();
  assert.deepEqual(world.asked, ["Nobbys Beach", "Newcastle Beach", "Bar Beach", "Merewether"]);
  assert.ok(performance.now() - began >= 3 * 5, "with a pause between spots");
  assert.equal(world.forecasts.page().spots.filter((spot) => spot.days).length, 4);
  world.time += FRESH_FOR - 1;
  assert.equal(world.forecasts.ready(), false);
  world.time += 1;
  assert.equal(world.forecasts.ready(), true);
});

test("a refusal ends the update, and nothing starts again by itself", async () => {
  const yesterday = { [spots[3].surfline]: { at: START - 24 * HOUR, days: { "2027-01-05": [] } } };
  let blocked = true;
  const world = setUp((spot) => (blocked && spot.name === "Bar Beach" ? problem("Surfline blocked the request (error 403).") : spotForecast(idOf(spot))), yesterday);
  await world.forecasts.update();
  assert.deepEqual(world.asked, ["Nobbys Beach", "Newcastle Beach", "Bar Beach"], "Merewether wasn't asked about");
  const page = world.forecasts.page();
  assert.deepEqual(page.problem, { at: START, text: "Surfline blocked the request (error 403)." });
  assert.equal(page.updating, null);
  assert.deepEqual(page.spots.map((spot) => spot.at), [START, START, undefined, START - 24 * HOUR], "older forecasts are kept");
  world.time += 30 * 24 * HOUR;
  assert.equal(world.forecasts.ready(), false, "not even a month later");

  // Starting the program again carries on from the spots that are missing.
  blocked = false;
  const restarted = setUp(undefined, world.saved["forecasts.json"]);
  restarted.time = START + HOUR;
  await restarted.forecasts.update();
  assert.deepEqual(restarted.asked, ["Bar Beach", "Merewether"]);
  assert.equal(restarted.forecasts.page().problem, null);
});

test("a spot Surfline can't help with doesn't stop the others, and isn't asked about over and over", async () => {
  const world = setUp((spot) => (spot.name === "Bar Beach" ? problem("Surfline doesn't know its link", "spot") : spotForecast(idOf(spot))));
  await world.forecasts.update();
  assert.equal(world.asked.length, 4);
  assert.equal(world.forecasts.page().spots[2].why, "Surfline doesn't know its link");
  assert.equal(world.forecasts.page().problem, null);
  world.time += HOUR;
  assert.equal(world.forecasts.ready(), false);
});

test("after losing the connection it waits an hour, then may try again", async () => {
  const world = setUp(() => problem("Surfline couldn't be reached.", "later"));
  await world.forecasts.update();
  assert.equal(world.asked.length, 1);
  world.time += HOUR - 1;
  assert.equal(world.forecasts.ready(), false);
  world.time += 1;
  assert.equal(world.forecasts.ready(), true);
});

test("an answer in a new layout is saved for fixing, and stops the update", async () => {
  const world = setUp(() => ({ ratings: { data: { rating: [{}] }, associated: {} }, surprise: true }));
  await world.forecasts.update();
  assert.equal(world.asked.length, 1);
  assert.match(world.forecasts.problem.text, /^Surfline's answer wasn't laid out as expected .+private\/unreadable\.json/);
  assert.equal(world.saved["unreadable.json"].surprise, true);
});

test("an answer without tides or weather is used all the same, and kept so the reason can be found", async () => {
  const world = setUp((spot) => {
    const { tides, weather, ...rest } = spotForecast(idOf(spot));
    if (spot.name === "Nobbys Beach") return { ...rest, tides, weather };
    return spot.name === "Bar Beach" ? rest : { ...rest, weather, tides: { surprise: spot.name } };
  });
  await world.forecasts.update();
  assert.deepEqual(world.printed, ["1 of 4  Nobbys Beach", "2 of 4  Newcastle Beach (no tides)", "3 of 4  Bar Beach (no tides or weather)", "4 of 4  Merewether (no tides)"]);
  assert.equal(world.forecasts.problem, null);
  assert.ok(world.forecasts.page().spots.every((spot) => Object.keys(spot.days).length === 7));
  assert.equal(world.saved["unreadable.json"].tides.surprise, "Merewether");
});

test("a spot without a usable link is named, not asked about", async () => {
  const world = setUp();
  world.forecasts.spots = [{ name: "No link", lat: 0, lon: 0, surfline: "" }, { name: "Odd link", lat: 0, lon: 0, surfline: "https://example.com" }];
  await world.forecasts.update();
  assert.deepEqual(world.asked, []);
  assert.deepEqual(world.forecasts.page().spots.map((spot) => spot.why), ["it has no link in spots.json", "its link in spots.json isn't a Surfline spot"]);
});

test("every spot in the list has its own Surfline link and a place in NSW", () => {
  assert.equal(new Set(spots.map(idOf)).size, spots.length);
  for (const { name, region, lat, lon } of spots) assert.ok(name && region && lat < -28 && lat > -38 && lon > 149 && lon < 154, name);
});

test("there is a drive time from every suburb to every spot", () => {
  const drives = require("../drives.json");
  const suburbs = Object.values(require("../suburbs.json")).flatMap(Object.keys);
  assert.ok(suburbs.includes("Sydney Airport") && suburbs.includes("Mascot"));
  for (const { name } of spots) for (const suburb of suburbs) assert.ok(drives[name][suburb] > 0 && drives[name][suburb] < 240, `${suburb} to ${name}`);
  assert.ok(drives["MacMasters Beach"]["Palm Beach"] > 90, "14 km over the water, but a long way by road");
  assert.ok(drives.Maroubra.Mascot < 15);
});
