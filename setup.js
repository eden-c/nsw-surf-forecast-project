// Gets this laptop ready: downloads surfline-mcp, builds it, and saves your Surfline login for it.
// Run it with: npm run setup

import { spawnSync } from "node:child_process";
import { chmodSync, existsSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { createInterface } from "node:readline/promises";
import { Writable } from "node:stream";
import { loginFile, TOOL, TOOL_LOGIN, TOOL_SERVER, TOOL_SOURCE, TOOL_VERSION } from "./lib/tool.js";

const npm = process.env.npm_execpath;
if (Number(process.versions.node.split(".")[0]) < 24) stop(`This needs Node 26, and you have ${process.versions.node}. Get it from https://nodejs.org`);
if (!npm?.endsWith("npm-cli.js")) stop("Please run this as: npm run setup");

console.log("1 of 3  Downloading surfline-mcp");
if (!existsSync(join(TOOL, ".git"))) run("git", "-c", "init.defaultBranch=main", "init", "--quiet", TOOL);
const current = spawnSync("git", ["-C", TOOL, "rev-parse", "HEAD"], { encoding: "utf8" }).stdout?.trim();
if (current !== TOOL_VERSION) {
  run("git", "-C", TOOL, "fetch", "--quiet", "--depth", "1", TOOL_SOURCE, TOOL_VERSION);
  run("git", "-C", TOOL, "-c", "advice.detachedHead=false", "checkout", "--quiet", "--force", TOOL_VERSION);
  rmSync(join(TOOL, "dist"), { recursive: true, force: true });
}

console.log("2 of 3  Building it (about a minute the first time)");
if (!existsSync(TOOL_SERVER)) {
  // --ignore-scripts stops packages running code of their own while they install.
  run(process.execPath, npm, "ci", "--prefix", TOOL, "--ignore-scripts", "--no-audit", "--no-fund", "--loglevel", "error");
  run(process.execPath, join(TOOL, "node_modules", "typescript", "bin", "tsc"), "--project", TOOL);
}

console.log("3 of 3  Your Surfline login");
if (process.stdin.isTTY) await saveLogin();
else console.log("Nobody is at the keyboard, so no login was saved.");

async function saveLogin() {
  const saved = existsSync(TOOL_LOGIN);
  console.log("It's saved only on this laptop, in surfline-mcp/.env, and sent only to Surfline.");
  console.log("If you sign in to Surfline with Apple, set a Surfline password on surfline.com first. Never type your Apple password here.");
  const email = (await ask(saved ? "Email (press Enter to keep the login you saved before): " : "Email: ")).trim();
  if (!email) return console.log(saved ? "\nReady. Now run: npm start" : "\nNo login saved. Run this again when you have it.");
  const password = await ask("Password (it won't show as you type): ", { hidden: true });
  if (!password) return console.log("\nNo password typed, so nothing was changed. Run this again when you have it.");

  writeFileSync(TOOL_LOGIN, loginFile(email, password), { mode: 0o600 }); // only your user account can read it
  chmodSync(TOOL_LOGIN, 0o600);
  const read = createRequire(TOOL_SERVER)("dotenv").parse(readFileSync(TOOL_LOGIN));
  if (read.SURFLINE_EMAIL !== email || read.SURFLINE_PASSWORD !== password) {
    rmSync(TOOL_LOGIN);
    stop("Your password mixes quote marks in a way surfline-mcp can't read, so it wasn't saved. Change it on surfline.com, then run this again.");
  }
  console.log("\nReady. Now run: npm start");
}

async function ask(question, { hidden = false } = {}) {
  // Node has no way to hide typing, so for a password everything the keyboard reader prints is thrown away.
  const nowhere = new Writable({ write: (_text, _encoding, done) => done() });
  const keyboard = createInterface({ input: process.stdin, output: hidden ? nowhere : process.stdout, terminal: true });
  keyboard.on("SIGINT", () => stop("\nStopped. Nothing was changed."));
  if (hidden) process.stdout.write(question);
  const answer = await keyboard.question(question);
  keyboard.close();
  if (hidden) console.log();
  return answer;
}

function run(program, ...args) {
  const { status, error } = spawnSync(program, args, { stdio: "inherit" });
  if (error?.code === "ENOENT") stop(`This needs ${program}. Install it, then run this again.`);
  if (status !== 0) stop("\nThat didn't work. The reason should be just above. Fix it, then run this again.");
}

function stop(message) {
  console.error(message);
  process.exit(1);
}
