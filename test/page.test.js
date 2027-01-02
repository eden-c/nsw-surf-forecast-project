// Drives the real page in Chrome at phone width, with made-up forecasts and a fixed clock.
// Set SAVE_SCREENSHOTS=1 to refresh the pictures in docs/screenshots.

import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { Forecasts } from "../lib/forecast.js";
import { pageServer } from "../lib/server.js";
import { PROJECT } from "../lib/tool.js";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const { HOUR, START, idOf, spotForecast } = require("./invented.cjs");
const spots = require("../spots.json");

const NOW = START + 5 * HOUR; // 5 am on Tuesday 5 January 2027 in Sydney
const NEAR_CURL_CURL = { latitude: -33.77, longitude: 151.288 }; // 650 m from the beach

let chrome, server, port;
let shown; // what the server gives the page

before(async () => {
  const forecasts = new Forecasts({ spots, pause: 0, sample: true, now: () => NOW, ask: async (_tool, { spotId }) => spotForecast(spotId) });
  await forecasts.update();
  shown = forecasts.page();
  server = pageServer(() => shown).listen(0, "127.0.0.1");
  await new Promise((done) => server.once("listening", done));
  port = server.address().port;
  // phone.test stands for the laptop's address on the Wi-Fi: reachable, but not a secure page.
  chrome = await chromium.launch({ args: ["--host-resolver-rules=MAP phone.test 127.0.0.1"] });
});
after(async () => {
  await chrome?.close();
  server?.close();
});

/** Open the page on a phone. `change` edits the forecast first. */
async function open(t, { change, location, now = NOW, width = 390, host = "localhost", ...options } = {}) {
  const site = `http://${host}:${port}/`;
  const context = await chrome.newContext({
    viewport: { width, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true,
    locale: "en-AU", timezoneId: "Australia/Sydney", geolocation: location, permissions: location ? ["geolocation"] : [], ...options,
  });
  t.after(() => context.close());
  context.setDefaultTimeout(5000);
  await context.clock.install({ time: now * 1000 });
  await context.clock.pauseAt(now * 1000 + 1);
  const page = await context.newPage();
  const requests = [];
  const errors = [];
  page.on("request", (request) => requests.push(request.url()));
  page.on("pageerror", (error) => errors.push(String(error)));
  page.on("console", (message) => message.type() === "error" && errors.push(message.text()));
  const data = structuredClone(shown);
  change?.(data);
  await context.route("**/forecast.json", async (route) => {
    const reply = await route.fetch({ url: `http://127.0.0.1:${port}/forecast.json` }); // only Chrome knows phone.test
    await route.fulfill({ response: reply, json: { ...(await reply.json()), ...data } });
  });
  await page.goto(site);
  await page.locator("#summary:not(:text('Loading'))").waitFor();
  return { page, context, requests, errors, site, data };
}

const text = (page, selector) => page.locator(selector).innerText();
const names = (page) => page.locator(".spot h3").allTextContents();
const distances = async (page) => (await page.locator(".distance").allTextContents()).map(parseFloat);
const isSorted = (numbers) => numbers.every((n, i) => i === 0 || numbers[i - 1] <= n);
const tapDay = (page, words) => page.locator("#days button", { hasText: words }).tap();
async function shoot(page, name) {
  if (process.env.SAVE_SCREENSHOTS) await page.screenshot({ path: join(PROJECT, "docs", "screenshots", `${name}.png`) });
}

test("sharing your location puts the closest green spot first", async (t) => {
  const { page, context, errors } = await open(t);
  const northToSouth = await names(page);
  const latitudes = northToSouth.map((name) => spots.find((spot) => spot.name === name).lat);
  assert.ok(isSorted(latitudes.map((lat) => -lat)), "north to south until it knows where you are");
  await context.grantPermissions(["geolocation"]);
  await context.setGeolocation(NEAR_CURL_CURL);
  await page.getByRole("button", { name: "Use my location" }).tap();
  await page.getByText("Closest first, in a straight line.").waitFor();
  assert.equal((await names(page))[0], "Curl Curl");
  assert.equal((await distances(page))[0], 0.6);
  assert.ok(isSorted(await distances(page)));
  assert.deepEqual((await names(page)).sort(), northToSouth.sort(), "sorting must not change which spots are green");
  const card = await page.locator(".spot").first().innerText();
  assert.match(card, /(Fair|Fair to good|Good|Epic)\s+6 am to 10 am/);
  assert.match(card, /Surf\s+\d–\d\+? ft, \w+ to \w+/);
  assert.match(card, /Wind\s+10 km\/h WNW, offshore, gusts 15/);
  await shoot(page, "1-closest-first");
  assert.deepEqual(errors, []);
});

test("refusing location brings up the suburb picker, and the suburb is remembered", async (t) => {
  const { page, context } = await open(t);
  await page.getByRole("button", { name: "Use my location" }).tap();
  await page.getByText("Location is turned off for this page. Choose a suburb instead.").waitFor();
  await page.getByLabel("Closest to").selectOption("Wollongong");
  assert.ok(isSorted(await distances(page)));
  const [first] = await names(page);
  await page.reload();
  await page.getByText("Closest first, in a straight line.").waitFor();
  assert.equal(await page.getByLabel("Closest to").inputValue(), "Wollongong");
  assert.equal((await names(page))[0], first);
  await context.grantPermissions(["geolocation"]);
  await context.setGeolocation(NEAR_CURL_CURL);
  await page.getByRole("button", { name: "Use my location" }).tap();
  await page.getByText("Measured from your location").waitFor();
  assert.equal((await names(page))[0], "Curl Curl");
  assert.equal(await page.evaluate("localStorage.getItem('suburb')"), "", "the last choice wins next time");
});

test("a phone on the Wi-Fi is offered suburbs, because its browser won't share location there", async (t) => {
  const { page } = await open(t, { host: "phone.test", location: NEAR_CURL_CURL });
  assert.equal(await page.evaluate("window.isSecureContext"), false);
  assert.equal(await text(page, "#place-note"), "Browsers only share your location with secure (https) pages, so choose a suburb.");
  assert.equal(await page.locator("#locate").isVisible(), false);
  await page.getByLabel("Closest to").selectOption("Manly");
  await page.getByText("Closest first, in a straight line.").waitFor();
  await shoot(page, "2-phone-on-wifi");
});

test("your location never leaves the browser", async (t) => {
  const { page, requests, errors, site } = await open(t, { location: NEAR_CURL_CURL }); // already allowed, so no tap is needed
  await page.getByText("Closest first, in a straight line.").waitFor();
  for (const button of await page.locator("#days button").all()) await button.tap();
  const asked = new Set(requests.map((url) => url.replace(site, "")));
  assert.deepEqual([...asked].filter((path) => !["", "style.css", "app.js", "icon.svg", "forecast.json"].includes(path)), []);
  const saved = await page.evaluate("JSON.stringify([{...localStorage}, {...sessionStorage}, document.cookie, location.href])");
  assert.ok(!saved.includes("33.7") && !saved.includes("151.2"), "only a chosen suburb may be saved");
  // Even a mistake in the script couldn't send it: the page's own policy refuses.
  assert.equal(await page.evaluate("fetch('https://example.com/?lat=-33.77').then(() => 'sent', () => 'refused')"), "refused");
  assert.ok(errors.some((error) => error.includes("Content Security Policy")));
});

test("each day's list matches its count, and a day with nothing green says what is best", async (t) => {
  const { page } = await open(t, { location: NEAR_CURL_CURL });
  const buttons = await page.locator("#days button").all();
  assert.equal(buttons.length, 7);
  assert.match(await buttons[0].innerText(), /^Today\s+5 Jan/);
  for (const button of buttons) {
    await button.tap();
    assert.equal(await page.locator("#days [aria-pressed=true]").count(), 1);
    assert.equal(await page.locator(".spot").count(), parseInt(await button.locator(".count").innerText()));
  }
  await tapDay(page, "7 Jan");
  assert.equal(await text(page, "#summary"), "No green spots on Thu 7 Jan");
  assert.match(await text(page, "#hint"), /^The best is Poor at [A-Z][\w ()]+, 6 am to 10 am\. The next green day is Friday 8 Jan, with \d+ spots\.$/);
  await shoot(page, "3-no-green-spots");
});

test("green means Fair or better, and a card shows the best stretch of the day", async (t) => {
  const set = (spot, ratings) => Object.entries(ratings).forEach(([hour, rating]) => (spot.days["2027-01-05"][hour - 6].rating = rating));
  const all = (rating) => Object.fromEntries(Array.from({ length: 14 }, (_, i) => [i + 6, rating]));
  const { page } = await open(t, {
    change: ({ spots: list }) => {
      list.splice(7);
      set(list[0], all("POOR_TO_FAIR"));
      set(list[1], { ...all("POOR"), 9: "FAIR" });
      set(list[2], { ...all("POOR"), 7: "FAIR", 8: "FAIR_TO_GOOD", 9: "FAIR_TO_GOOD", 10: "FAIR", 15: "FAIR_TO_GOOD" });
      set(list[3], { ...all("FAIR"), 12: "GOOD" });
      set(list[4], { ...all("VERY_POOR"), 18: "EPIC", 19: "EPIC" });
      set(list[5], { ...all("FAIR"), 11: "POOR" });
      set(list[6], all("UNHEARD_OF"));
    },
  });
  const cards = await page.locator(".spot").allInnerTexts();
  const lines = cards.map((card) => card.split(/\n+/).filter((line) => / to \d+ [ap]m$|^Green/.test(line)).join(" | "));
  assert.deepEqual(lines, [
    "Fair 9 am to 10 am",
    "Fair to good 8 am to 10 am | Green from 7 am to 11 am",
    "Good 12 pm to 1 pm | Green from 6 am to 8 pm",
    "Epic 6 pm to 8 pm",
    "Fair 12 pm to 8 pm",
  ]);
  assert.match(await text(page, "#gaps"), /ratings this page doesn't know, so it didn't count them as green: Unheard of\./);
});

test("hours that have passed aren't offered, and a finished day is dropped", async (t) => {
  const midday = await open(t, { now: NOW + 7.5 * HOUR, change: ({ spots: list }) => list.forEach((spot) => spot.days["2027-01-05"].forEach((hour) => (hour.rating = "FAIR"))) });
  assert.match(await midday.page.locator(".spot").first().innerText(), /Fair 12 pm to 8 pm/);
  const night = await open(t, { now: NOW + 16 * HOUR });
  assert.match(await night.page.locator("#days button").first().innerText(), /^Wed\s+6 Jan/);
});

test("times are Sydney times wherever the phone thinks it is", async (t) => {
  const here = await open(t);
  const abroad = await open(t, { timezoneId: "Europe/London" });
  assert.equal(await text(abroad.page, "main"), await text(here.page, "main"));
});

test("made-up ratings are never shown as Surfline's", async (t) => {
  const sample = await open(t);
  assert.equal(await text(sample.page, "#sample"), "Sample data. These ratings are made up. They are not Surfline's.");
  assert.equal(await text(sample.page, "#meaning"), "Newcastle to Wollongong. Made-up ratings, for testing only.");
  assert.equal(await sample.page.getByRole("link", { name: "See it on Surfline" }).count(), 0);
  assert.equal(await sample.page.locator("#source").isVisible(), false);

  const real = await open(t, { change: (data) => (data.sample = false) });
  assert.equal(await real.page.locator("#sample").isVisible(), false);
  assert.equal(await text(real.page, "#meaning"), "Newcastle to Wollongong. Green means Surfline rates it Fair or better.");
  assert.match(await text(real.page, "#source"), /Keep this page to yourself/);
  const link = real.page.getByRole("link", { name: "See it on Surfline" }).first();
  assert.match(await link.getAttribute("href"), /^https:\/\/www\.surfline\.com\/surf-report\/[a-z-]+\/[0-9a-f]{24}$/);
  assert.equal(await text(real.page, "#made"), "Updated at 5:00 am today, Sydney time.");
});

test("surf heights from before the change of scale are marked, and the rest aren't", async (t) => {
  const surf = (page) => page.locator(".spot dd").filter({ hasText: " ft" }).allTextContents();
  const matching = await open(t);
  for (const words of await surf(matching.page)) assert.match(words, /^\d–\d\+? ft, /);
  assert.equal(await matching.page.locator("#scale").isVisible(), false);

  const partway = await open(t, {
    change: ({ spots: list }) => {
      for (const spot of list) spot.days["2027-01-05"].forEach((hour) => (hour.rating = "FAIR"));
      delete list[1].scale; // saved by the earlier version
      list[1].days["2027-01-05"].forEach((hour) => (hour.surf = "4–6+ ft, chest to 1ft overhead"));
      list[2].scale = "FT";
      list[2].days["2027-01-05"].forEach((hour) => (hour.surf = "flat"));
    },
  });
  const cards = await partway.page.locator(".spot dl").allInnerTexts();
  assert.match(cards[1], /Surf\s+4–6\+ ft face height, chest to 1ft overhead/);
  assert.match(cards[2], /Surf\s+flat/);
  assert.equal(cards.filter((card) => card.includes("face height")).length, 1);
  assert.equal(await text(partway.page, "#scale"), "Surf marked “face height” is from an older forecast, on a scale about double surfline.com's. The next update replaces it.");
  await tapDay(partway.page, "7 Jan");
  assert.equal(await partway.page.locator("#scale").isVisible(), false, "nothing to explain on a day with no cards");
});

test("a refused update is explained on the page, next to how old the forecast is", async (t) => {
  const { page } = await open(t, {
    now: NOW + 24 * HOUR,
    change: (data) => (data.problem = { at: NOW + 23 * HOUR, text: "Surfline blocked the request (error 403). Leave it for a day before you start it again." }),
  });
  assert.equal(
    await text(page, "#alert"),
    "The update stopped at 4:00 am today. Surfline blocked the request (error 403). Leave it for a day before you start it again. This forecast is from 5:00 am on Tue 5 Jan.",
  );
  await shoot(page, "4-update-refused");

  const first = await open(t, {
    change: (data) => {
      data.problem = { at: NOW, text: "Surfline blocked the request (error 403). Leave it for a day before you start it again." };
      for (const spot of data.spots) delete spot.days;
    },
  });
  assert.equal(await text(first.page, "#summary"), "No forecast yet");
  assert.match(await text(first.page, "#alert"), /Leave it for a day/);
  assert.equal(await first.page.locator("#hint").isVisible(), false, "nothing tells you to start it again now");
});

test("the first update fills the page in as it goes", async (t) => {
  const { page, data } = await open(t, {
    change: (d) => {
      d.updating = { done: 0, total: 25 };
      d.spots = d.spots.map(({ days, at, ...spot }) => spot);
    },
  });
  assert.equal(await text(page, "#summary"), "Getting your first forecast");
  assert.equal(await text(page, "#hint"), "0 of 25 spots done. This page fills in by itself.");
  data.updating.done = 3;
  data.spots = [...shown.spots.slice(0, 3), ...data.spots.slice(3)];
  await page.clock.runFor(11_000);
  await page.getByText("Updating from Surfline: 3 of 25 spots done.").waitFor();
  assert.equal(await page.locator("#days button").count(), 7);
  Object.assign(data, { updating: null, spots: shown.spots });
  await page.clock.runFor(11_000);
  await page.locator("#progress").waitFor({ state: "hidden" });
  assert.equal(await page.locator("#alert").isVisible(), false);
});

test("an old or finished forecast says so, and missing spots are named", async (t) => {
  const old = await open(t, { now: NOW + 48 * HOUR });
  assert.equal(await text(old.page, "#alert"), "This forecast is from 5:00 am on Tue 5 Jan. Start this page on your laptop again to update it.");
  const finished = await open(t, { now: NOW + 30 * 24 * HOUR });
  assert.equal(await text(finished.page, "#summary"), "This forecast has run out");
  assert.equal(await finished.page.locator(".spot").count(), 0);
  const gap = await open(t, {
    change: ({ spots: list }) => {
      delete list[4].days;
      list[4].why = "Surfline doesn't rate it";
      delete list[5].days["2027-01-05"];
    },
  });
  assert.equal(await text(gap.page, "#gaps"), "No forecast for Redhead (Surfline doesn't rate it). Nothing for this day at Catherine Hill Bay.");
});

test("if the laptop can't be reached, the page says so and can try again", async (t) => {
  const { page, context } = await open(t);
  await context.route("**/forecast.json", (route) => route.abort());
  await page.reload();
  await page.getByText("The forecast didn't load").waitFor();
  assert.equal(await text(page, "#hint"), "Check that the page is still running on your laptop, then try again.");
  await context.unroute("**/forecast.json");
  await page.getByRole("button", { name: "Try again" }).tap();
  await page.locator(".spot").first().waitFor();
  assert.equal(await page.getByRole("button", { name: "Try again" }).isVisible(), false);
});

test("nothing spills off the side, and buttons are big enough for a thumb", async (t) => {
  for (const width of [320, 390, 430, 820, 1280]) {
    const { page } = await open(t, { width, location: NEAR_CURL_CURL, change: (data) => (data.sample = false) });
    await page.locator("details summary").tap();
    assert.ok((await page.evaluate("document.documentElement.scrollWidth")) <= width, `at ${width} pixels wide`);
    const small = await page.evaluate("[...document.querySelectorAll('button, select')].filter((e) => e.offsetParent && e.offsetHeight < 44).map((e) => e.id || e.textContent)");
    assert.deepEqual(small, []);
    if (width >= 820) assert.ok(await page.evaluate("document.querySelector('#days').scrollWidth <= document.querySelector('#days').clientWidth"), "a mouse can reach every day");
  }
  const dark = await open(t, { location: NEAR_CURL_CURL, colorScheme: "dark" });
  await tapDay(dark.page, "9 Jan");
  await shoot(dark.page, "5-dark-mode");
});

test("the server gives out the page and nothing else", async () => {
  const get = (path, options) => fetch(`http://127.0.0.1:${port}${path}`, options);
  assert.equal((await get("/")).headers.get("content-type"), "text/html; charset=utf-8");
  assert.equal((await get("/forecast.json?x=1")).status, 200);
  for (const path of ["/../spots.json", "/%2e%2e/start.js", "/surfline-mcp/.env", "/private/forecasts.json", "/web/app.js", "/constructor", "//"]) assert.equal((await get(path).catch(() => ({ status: 404 }))).status, 404, path);
  assert.equal((await get("/", { method: "POST" })).status, 405);
  assert.equal(await (await get("/app.js", { method: "HEAD" })).text(), "");
});
