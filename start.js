// Gets Surfline's forecast for your spots and shows it on a page that only you can open.
//
//   npm start        the page opens on this laptop
//   npm run phone    phones on the same Wi-Fi can open it too
//
// While it runs, it asks Surfline again once a forecast is 8 hours old.

import { spawn } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { networkInterfaces } from "node:os";
import { join } from "node:path";
import { parseArgs } from "node:util";
import { Forecasts } from "./lib/forecast.js";
import { pageServer } from "./lib/server.js";
import { Surfline } from "./lib/surfline.js";
import { PROJECT, TOOL_SERVER } from "./lib/tool.js";

const PRIVATE = join(PROJECT, "private"); // git ignores this folder
const CHECK_EVERY = 5 * 60 * 1000;

const { values: options } = parseArgs({
  allowNegative: true,
  options: { phone: { type: "boolean" }, port: { type: "string", default: "8000" }, open: { type: "boolean", default: true } },
});
const port = Number(options.port);

if (!existsSync(TOOL_SERVER)) stop("Run this first: npm run setup");

const surfline = new Surfline([process.execPath, TOOL_SERVER]);
const forecasts = new Forecasts({
  spots: JSON.parse(readFileSync(join(PROJECT, "spots.json"), "utf8")),
  records: saved("forecasts.json") ?? {},
  ask: (tool, details) => surfline.ask(tool, details),
  save,
  log: console.log,
});

const server = pageServer(() => forecasts.page());
server.on("error", (error) =>
  stop(error.code === "EADDRINUSE" ? `Port ${port} is in use. If this page isn't already running in another window, try: npm start -- --port ${port + 1}` : error.message),
);
server.listen(port, options.phone ? "0.0.0.0" : "127.0.0.1", async () => {
  const address = `http://localhost:${port}`;
  console.log(`\nYour page: ${address}`);
  if (options.phone) for (const ip of wifiAddresses()) console.log(`On a phone on the same Wi-Fi: http://${ip}:${port}`);
  console.log("Keep this window open. Press Ctrl+C to stop.\n");
  if (options.open) openBrowser(address);
  await update();
  setInterval(() => forecasts.ready() && update(), CHECK_EVERY);
});

async function update() {
  const { length } = forecasts.due();
  if (!length) return console.log("The forecast is less than 8 hours old, so Surfline wasn't asked again.");
  console.log(`Asking Surfline about ${length} spot${length === 1 ? "" : "s"}, one at a time. This takes about ${Math.ceil(length / 5)} min.`);
  await forecasts.update();
  if (forecasts.problem) surfline.close(); // so the next try logs in afresh
  else console.log(`Done at ${new Date().toLocaleTimeString("en-AU", { hour: "numeric", minute: "2-digit" })}.`);
}

function saved(name) {
  try {
    return JSON.parse(readFileSync(join(PRIVATE, name), "utf8"));
  } catch {
    return null; // nothing saved yet
  }
}

function save(name, data) {
  mkdirSync(PRIVATE, { recursive: true });
  const file = join(PRIVATE, name);
  writeFileSync(`${file}.new`, JSON.stringify(data)); // swapped in whole, so a crash can't leave half a file
  renameSync(`${file}.new`, file);
}

function wifiAddresses() {
  return Object.values(networkInterfaces()).flat().filter((network) => network.family === "IPv4" && !network.internal).map((network) => network.address);
}

function openBrowser(address) {
  const [program, ...args] = { darwin: ["open"], win32: ["cmd", "/c", "start", ""] }[process.platform] ?? ["xdg-open"];
  spawn(program, [...args, address], { stdio: "ignore" }).on("error", () => {}); // the address is printed anyway
}

function stop(message) {
  console.error(message);
  process.exit(1);
}
