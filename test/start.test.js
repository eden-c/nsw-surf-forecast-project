// Runs "npm start" for real, in a copy of this project with two spots and made-up answers.
// Run "npm run setup" first.

import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { cpSync, existsSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { setTimeout as sleep } from "node:timers/promises";
import { loginFile, PROJECT, TOOL, TOOL_SERVER } from "../lib/tool.js";

const freePort = () =>
  new Promise((done) => {
    const server = createServer().listen(0, "127.0.0.1", () => {
      const { port } = server.address();
      server.close(() => done(port));
    });
  });

function isRunning(processNumber) {
  try {
    return process.kill(processNumber, 0); // signal 0 only asks whether it exists
  } catch {
    return false;
  }
}

async function until(check, seconds = 30) {
  for (let i = 0; i < seconds * 10; i++) {
    const result = await check();
    if (result) return result;
    await sleep(100);
  }
  assert.fail(`Still not true after ${seconds} seconds: ${check}`);
}

test("npm start gets the forecasts, serves the page, and cleans up after itself", async (t) => {
  const folder = mkdtempSync(join(tmpdir(), "surf-start-"));
  for (const name of ["start.js", "package.json", "suburbs.json", "drives.json", "lib", "web"]) cpSync(join(PROJECT, name), join(folder, name), { recursive: true });
  const spots = JSON.parse(readFileSync(join(PROJECT, "spots.json"), "utf8")).slice(0, 2);
  writeFileSync(join(folder, "spots.json"), JSON.stringify(spots));
  symlinkSync(TOOL, join(folder, "surfline-mcp"), "junction");
  const requests = join(folder, "requests.txt");
  const processes = join(folder, "processes.txt");
  for (const file of [requests, processes]) writeFileSync(file, "");
  const lines = (file) => readFileSync(file, "utf8").split("\n").filter(Boolean);
  writeFileSync(join(folder, "login"), loginFile("surfer@example.com", "it's \"fine\" #1"));
  const port = await freePort();

  const running = [];
  t.after(async () => {
    for (const program of running) program.kill("SIGKILL");
    await sleep(500);
    rmSync(join(folder, "surfline-mcp"), { force: true }); // only the link, never what it points to
    rmSync(folder, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
    assert.ok(existsSync(TOOL_SERVER));
  });
  function start() {
    const noNetwork = join(PROJECT, "test", "no-network.cjs").replaceAll("\\", "/");
    const program = spawn(process.execPath, ["start.js", "--no-open", "--port", String(port)], {
      cwd: folder,
      env: { ...process.env, NODE_OPTIONS: `--require="${noNetwork}"`, TOOL_SERVER, REQUESTS: requests, PROCESSES: processes, DOTENV_CONFIG_PATH: join(folder, "login") },
    });
    running.push(program);
    program.output = "";
    for (const stream of [program.stdout, program.stderr]) stream.on("data", (chunk) => (program.output += chunk));
    program.ended = new Promise((done) => program.once("exit", done));
    return program;
  }
  const page = async () => (await fetch(`http://127.0.0.1:${port}/forecast.json`).catch(() => null))?.json();

  const first = start();
  await until(async () => (await page())?.updating?.done === 1);
  const halfway = await page();
  assert.equal(halfway.updating.total, 2);
  assert.ok(halfway.spots[0].days && !halfway.spots[1].days, "each spot shows up as soon as it arrives");

  const second = start(); // started twice by mistake
  assert.equal(await second.ended, 1);
  assert.match(second.output, new RegExp(`Port ${port} is in use\\..* npm start -- --port ${port + 1}`));

  await until(async () => (await page()).updating === null);
  assert.equal((await page()).problem, null);
  assert.ok((await page()).spots.every((spot) => spot.scale === "HI"), "it asks for surf heights the way surfline.com does");
  assert.match(first.output, new RegExp(`Your page: http://localhost:${port}`));
  assert.match(first.output, /1 of 2 {2}Nobbys Beach\n +2 of 2 {2}Newcastle Beach\nDone at/);
  assert.equal(lines(requests).length, 1 + 2 * 6, "the second copy asked Surfline for nothing");

  const [tool] = lines(processes);
  assert.ok(isRunning(tool));
  first.kill("SIGKILL"); // as if the window had been closed
  await until(() => !isRunning(tool), 10);

  const third = start();
  await until(() => third.output.includes("less than 8 hours old, so Surfline wasn't asked again"));
  assert.ok((await page()).spots.every((spot) => spot.days), "the saved forecast is shown straight away");
  assert.equal(lines(processes).length, 1, "surfline-mcp wasn't even started");
});
