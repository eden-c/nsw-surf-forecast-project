// A small web server for the page. It gives out the files listed here and nothing else.

import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { join } from "node:path";
import { PROJECT } from "./tool.js";

const FILES = new Map([
  ["/", ["index.html", "text/html; charset=utf-8"]],
  ["/app.js", ["app.js", "text/javascript; charset=utf-8"]],
  ["/style.css", ["style.css", "text/css; charset=utf-8"]],
  ["/icon.svg", ["icon.svg", "image/svg+xml"]],
]);

/** `getPage` returns the current forecast. Everything is read-only. */
export function pageServer(getPage) {
  const [suburbs, drives] = ["suburbs.json", "drives.json"].map((name) => JSON.parse(readFileSync(join(PROJECT, name), "utf8")));
  return createServer((request, response) => {
    const answer = (status, type, body) => {
      response.writeHead(status, { "Content-Type": type, "Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer" });
      response.end(body); // Node leaves the body out of a HEAD reply by itself
    };
    const path = request.url.split("?")[0];
    const [file, type] = FILES.get(path) ?? [];
    if (request.method !== "GET" && request.method !== "HEAD") answer(405, "text/plain", "This page is read-only");
    else if (path === "/forecast.json") answer(200, "application/json", JSON.stringify({ ...getPage(), suburbs, drives }));
    else if (file) answer(200, type, readFileSync(join(PROJECT, "web", file)));
    else answer(404, "text/plain", "There is nothing here");
  });
}
