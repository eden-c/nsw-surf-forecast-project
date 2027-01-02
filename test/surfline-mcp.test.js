// Runs the real surfline-mcp program with made-up answers in place of its network calls.
// Nothing here can contact Surfline. Run "npm run setup" first.

import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { Forecasts } from "../lib/forecast.js";
import { Surfline } from "../lib/surfline.js";
import { loginFile, PROJECT, TOOL_COMMAND, TOOL_SERVER } from "../lib/tool.js";

const require = createRequire(import.meta.url);
const { START, idOf } = require("./invented.cjs");
const spots = require("../spots.json");
const EMAIL = "surfer@example.com";
const PASSWORD = "it's \"fine\" #1";

/** surfline-mcp with no network. `lines()` lists every request it tried to make. */
function cutOff(t, { goesWrong = "", email = EMAIL, password = PASSWORD, patience } = {}) {
  const folder = mkdtempSync(join(tmpdir(), "surf-"));
  const login = join(folder, ".env");
  const requests = join(folder, "requests.txt");
  writeFileSync(login, email ? loginFile(email, password) : "");
  writeFileSync(requests, "");
  const extra = { GOES_WRONG: goesWrong, REQUESTS: requests, TOOL_SERVER, DOTENV_CONFIG_PATH: login };
  const before = Object.fromEntries(Object.keys(extra).map((name) => [name, process.env[name]]));
  Object.assign(process.env, extra); // surfline-mcp is given this program's settings
  const [node, ...rest] = TOOL_COMMAND;
  const surfline = new Surfline([node, "--require", join(PROJECT, "test", "no-network.cjs"), ...rest], { patience });
  t.after(() => {
    surfline.close();
    for (const [name, value] of Object.entries(before)) value === undefined ? delete process.env[name] : (process.env[name] = value);
    rmSync(folder, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  });
  const lines = () => readFileSync(requests, "utf8").split("\n").filter(Boolean);
  return { surfline, lines };
}

async function updateAll(surfline) {
  const forecasts = new Forecasts({ spots, pause: 0, now: () => START, ask: (tool, details) => surfline.ask(tool, details) });
  await forecasts.update();
  return forecasts;
}

test("one login, then every spot's forecast, one spot at a time", async (t) => {
  const { surfline, lines } = cutOff(t);
  const forecasts = await updateAll(surfline);
  assert.equal(forecasts.problem, null);
  const page = forecasts.page();
  assert.equal(page.spots.filter((spot) => Object.keys(spot.days).length === 7).length, spots.length);
  const ratings = new Set(page.spots.flatMap((spot) => Object.values(spot.days).flat()).map((hour) => hour.rating));
  assert.ok(ratings.has("FAIR_TO_GOOD") && ratings.has("GOOD"), "no rating is lost on the way");
  assert.ok(page.spots.every((spot) => spot.scale === "HI"), "surf heights are on the scale surfline.com uses in Australia");

  const [login, ...asked] = lines();
  assert.equal(login, "POST /trusted/token");
  assert.equal(asked.length, spots.length * 6);
  spots.forEach((spot, i) => {
    const own = asked.slice(i * 6, i * 6 + 6);
    assert.ok(own.every((line) => line.endsWith(idOf(spot))), `${spot.name} is finished before the next spot starts`);
  });
});

const cases = [
  { goesWrong: "blocked-login", says: /blocked the request \(error 403\)/, requests: 1 },
  { goesWrong: "blocked 3", says: /blocked the request \(error 403\)/, requests: 1 + 4 * 6 },
  { goesWrong: "busy 3", says: /asked too often \(error 429\)/, requests: 1 + 4 * 6 },
  { goesWrong: "broken 3", says: /answered with error 500/, requests: 1 + 4 * 6 },
  { password: "wrong", says: /didn't accept your email and password\. .*npm run setup/, requests: 1 },
  { email: "", says: /login isn't saved yet\. Run: npm run setup/, requests: 0 },
  { goesWrong: "offline", says: /couldn't be reached/, requests: 1, later: true },
  { goesWrong: "silent", says: /took too long to answer/, requests: 1, later: true, patience: 1500 },
];
for (const { says, requests, later = false, ...setting } of cases) {
  test(`stops at the first refusal: ${JSON.stringify(setting)}`, async (t) => {
    const { surfline, lines } = cutOff(t, setting);
    const { problem } = await updateAll(surfline);
    assert.match(problem.text, says);
    assert.equal(lines().length, requests, "nothing more is asked");
    assert.equal(problem.retry_at !== Infinity, later);
  });
}

test("a spot Surfline doesn't know is skipped, and the rest still arrive", async (t) => {
  const { surfline } = cutOff(t, { goesWrong: "unknown-spot 2" });
  const forecasts = await updateAll(surfline);
  assert.equal(forecasts.problem, null);
  const page = forecasts.page();
  assert.equal(page.spots[2].why, "Surfline doesn't know its link");
  assert.equal(page.spots.filter((spot) => spot.days).length, spots.length - 1);
});

test("if surfline-mcp dies, that is reported instead of waiting for ever", async (t) => {
  const surfline = new Surfline([process.execPath, "--eval", "console.error('out of luck'); process.exit(3)"]);
  t.after(() => surfline.close());
  await assert.rejects(surfline.ask("get_spot_forecast", {}), { message: "surfline-mcp stopped running (out of luck).", scope: "stop" });
  const missing = new Surfline(["no-such-program-here"]);
  await assert.rejects(missing.ask("get_spot_forecast", {}), /surfline-mcp stopped running/);
});

test("passwords with awkward characters reach surfline-mcp unchanged", () => {
  const { parse } = createRequire(TOOL_SERVER)("dotenv");
  for (const password of ["simple", "sp ace ", " # not a comment", "a=b$c\\n\\", "it's", 'say "hi"', "it's \"both\" \\n", "back`tick's", "$HOME ${HOME}", "émoji🏄"])
    assert.deepEqual(parse(loginFile(EMAIL, password)), { SURFLINE_EMAIL: EMAIL, SURFLINE_PASSWORD: password });
});
