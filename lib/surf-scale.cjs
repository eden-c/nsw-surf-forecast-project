// Loaded into surfline-mcp as it starts, so that surf heights match the ones on surfline.com.
//
// In Australia surfline.com asks for the Hawaiian scale ("HI"), which is about half the height of
// the wave's face. surfline-mcp asks for feet under a name Surfline doesn't use, and gets face
// heights. This changes only that part of its request.

const { resolve } = require("node:path");
const { SurflineHttpClient } = require(resolve(process.argv[1], "../../../infrastructure/surfline_client/http_client.js"));

SurflineHttpClient.prototype.getSurf = function (spotId, days, intervalHours) {
  return this.get("/kbyg/spots/forecasts/surf", { spotId, days, intervalHours, corrected: true, "units[waveHeight]": "HI" }, "surf data");
};
