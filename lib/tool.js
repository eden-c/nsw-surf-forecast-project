// Where surfline-mcp lives on this laptop, and exactly which version of it to use.

import { join } from "node:path";
import { fileURLToPath } from "node:url";

export const PROJECT = fileURLToPath(new URL("..", import.meta.url));
export const TOOL = join(PROJECT, "surfline-mcp");
export const TOOL_SERVER = join(TOOL, "dist", "presentation", "mcp", "server.js");
export const TOOL_LOGIN = join(TOOL, ".env");
export const TOOL_COMMAND = [process.execPath, "--require", join(PROJECT, "lib", "surf-scale.cjs"), TOOL_SERVER];

export const TOOL_SOURCE = "https://github.com/bengro/surfline-mcp";
// 20 September 2026. Its code was read before it was trusted with a password,
// so read what changed before moving to a newer version.
export const TOOL_VERSION = "a54554772c6c86758e3748cdb9709773cadbd914";

/** The .env file surfline-mcp reads your login from. */
export function loginFile(email, password) {
  return `SURFLINE_EMAIL=${quoted(email)}\nSURFLINE_PASSWORD=${quoted(password)}\n`;
}

function quoted(value) {
  const mark = ["'", "`", '"'].find((quote) => !value.includes(quote)) ?? "'";
  return mark + value + mark;
}
