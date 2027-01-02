// Runs surfline-mcp as a separate program and asks it questions.
// The two talk in MCP: one line of JSON for each message.

import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { setTimeout as sleep } from "node:timers/promises";

/**
 * Surfline or surfline-mcp said no, broke, or made no sense.
 *
 * scope "spot":  only this spot is affected, so carry on with the others.
 * scope "later": nothing got through, so trying again later is fine.
 * scope "stop":  ask nothing more until a person has looked at it.
 */
export class SurflineProblem extends Error {
  constructor(message, scope = "stop") {
    super(message);
    this.scope = scope;
  }
}

export class Surfline {
  #command;
  #patience;
  #program = null;
  #waiting = new Map(); // message id -> what to do with the answer
  #lastId = 0;
  #printed = []; // what surfline-mcp printed during this question: the real reason when one fails

  constructor(command, { patience = 90_000 } = {}) {
    this.#command = command;
    this.#patience = patience;
  }

  /** Use one of surfline-mcp's tools. It logs in to Surfline the first time. */
  async ask(tool, details) {
    if (!this.#program) await this.#open();
    this.#printed = [];
    const answer = await this.#request("tools/call", { name: tool, arguments: details });
    const text = answer.content?.[0]?.text ?? "";
    if (answer.isError) {
      await sleep(250); // the printed reason can arrive just after the answer
      throw explain(this.#printed, text);
    }
    return JSON.parse(text);
  }

  close() {
    this.#program?.kill();
    this.#program = null;
  }

  async #open() {
    const [file, ...args] = this.#command;
    const program = spawn(file, args, { stdio: "pipe", windowsHide: true });
    this.#program = program;
    createInterface({ input: program.stdout }).on("line", (line) => this.#receive(line));
    createInterface({ input: program.stderr }).on("line", (line) => this.#printed.push(line));
    program.stdin.on("error", () => {}); // it has stopped, which "close" reports
    program.on("error", (error) => this.#stopped(program, error.message));
    program.on("close", () => this.#stopped(program, this.#printed.at(-1) ?? "no reason given"));
    await this.#request("initialize", {
      protocolVersion: "2025-06-18",
      capabilities: {},
      clientInfo: { name: "nsw-surf", version: "1" },
    });
    this.#send({ method: "notifications/initialized" });
  }

  #stopped(program, reason) {
    if (this.#program !== program) return; // it was closed on purpose
    this.#program = null;
    for (const { reject } of this.#waiting.values()) reject(new SurflineProblem(`surfline-mcp stopped running (${reason}).`));
  }

  #send(message) {
    this.#program.stdin.write(JSON.stringify({ jsonrpc: "2.0", ...message }) + "\n");
  }

  #request(method, params) {
    const id = ++this.#lastId;
    const { promise, resolve, reject } = Promise.withResolvers();
    const timer = setTimeout(() => {
      reject(new SurflineProblem("Surfline took too long to answer.", "later"));
      this.close();
    }, this.#patience);
    this.#waiting.set(id, { resolve, reject });
    this.#send({ id, method, params });
    return promise.finally(() => {
      clearTimeout(timer);
      this.#waiting.delete(id);
    });
  }

  #receive(line) {
    let message;
    try {
      message = JSON.parse(line);
    } catch {
      return; // not a message
    }
    const request = this.#waiting.get(message.id);
    if (message.error) request?.reject(explain([], message.error.message));
    else request?.resolve(message.result);
  }
}

/** The reason in plain words. surfline-mcp's answer leaves it out, but it prints one, such as
 *  "Error fetching ratings: 403 <html>..." */
function explain(printed, answer) {
  if (answer.includes("SURFLINE_EMAIL")) return new SurflineProblem("Your Surfline login isn't saved yet. Run: npm run setup");
  const reason = printed.find((line) => line.startsWith("Error ")) ?? answer;
  const status = reason.match(/^Error [^:]+: (\d{3}) /)?.[1];
  const loggingIn = reason.startsWith("Error logging in");
  if (status === "403") return new SurflineProblem("Surfline blocked the request (error 403). Leave it for a day before you start it again.");
  if (status === "429") return new SurflineProblem("Surfline says it was asked too often (error 429). Leave it for a day before you start it again.");
  if (loggingIn && (status === "400" || status === "401"))
    return new SurflineProblem("Surfline didn't accept your email and password. To type them again, run: npm run setup");
  if (!loggingIn && (status === "400" || status === "404")) return new SurflineProblem("Surfline doesn't know its link", "spot");
  if (status) return new SurflineProblem(`Surfline answered with error ${status}.`);
  if (/connect|timed out|timeout/i.test(reason)) return new SurflineProblem("Surfline couldn't be reached. Check this laptop's internet connection.", "later");
  return new SurflineProblem(`surfline-mcp reported a problem: ${reason.slice(0, 200)}`);
}
