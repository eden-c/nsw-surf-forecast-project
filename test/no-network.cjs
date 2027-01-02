// Loaded into the real surfline-mcp before it starts. It swaps the tool's network calls for
// made-up answers, so the tests run the whole tool and still never contact Surfline.
//
//   REQUESTS   a file that gets one line for each request the tool tries to make
//   GOES_WRONG what should fail, and after how many spots, such as "blocked 3"
//   PROCESSES  a file that gets the process number of each copy of the tool that starts

const { appendFileSync } = require("node:fs");
const { createRequire } = require("node:module");
const { spotForecast } = require("./invented.cjs");

const { Impit } = createRequire(process.env.TOOL_SERVER)("impit");
const [problem, after = "0"] = (process.env.GOES_WRONG ?? "").split(" ");
const BLOCK_PAGE = "<html>\r\n<head><title>502 Bad Gateway</title></head>\r\n<body>nginx</body>\r\n</html>"; // what a block really looks like
const PROBLEMS = { blocked: [403, BLOCK_PAGE], busy: [429, "Too many requests"], "unknown-spot": [404, "{}"], broken: [500, "{}"] };
const seen = [];

if (process.env.PROCESSES && /mcp.server\.js$/.test(process.argv[1])) appendFileSync(process.env.PROCESSES, `${process.pid}\n`);

Impit.prototype.fetch = async function (address, request = {}) {
  const { origin, pathname, searchParams } = new URL(address);
  if (origin !== "https://services.surfline.com") throw new Error(`The tool tried to reach ${origin}`);
  const spotId = searchParams.get("spotId");
  appendFileSync(process.env.REQUESTS, `${[request.method ?? "GET", pathname, spotId].filter(Boolean).join(" ")}\n`);
  if (problem === "offline") throw new Error("Failed to connect to the server.\nReason: dns error");
  if (problem === "silent") return new Promise(() => {});

  if (pathname === "/trusted/token") {
    const typed = new URLSearchParams(request.body);
    if (problem === "blocked-login") return new Response(BLOCK_PAGE, { status: 403 });
    if (typed.get("username") !== "surfer@example.com" || typed.get("password") !== "it's \"fine\" #1")
      return Response.json({ error: "invalid_request", error_description: "Invalid email and password combination" }, { status: 400 });
    return Response.json({ access_token: "made-up-token" });
  }
  if (request.headers?.Authorization !== "Bearer made-up-token") return new Response("{}", { status: 401 });
  const kind = pathname.match(/^\/kbyg\/spots\/forecasts\/(rating|surf|wind|tides|weather|sunlight)$/)?.[1];
  if (!kind) throw new Error(`The tests have no answer for ${pathname}`);
  if (!seen.includes(spotId)) seen.push(spotId);
  const [status, body] = PROBLEMS[problem] ?? [];
  if (status && (status === 404 ? seen.indexOf(spotId) === Number(after) : seen.indexOf(spotId) >= Number(after))) return new Response(body, { status });
  // Like the real one, it gives face heights unless it's asked for another scale by this name.
  const scale = searchParams.get("units[waveHeight]") ?? "FT";
  return Response.json(spotForecast(spotId, Number(searchParams.get("days")), scale)[kind === "rating" ? "ratings" : kind]);
};
