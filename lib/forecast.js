// Collects Surfline's forecasts one spot at a time, and turns them into what the page shows.

import { setTimeout as sleep } from "node:timers/promises";
import { SurflineProblem } from "./surfline.js";

const HOUR = 3600;
export const FRESH_FOR = 8 * HOUR; // don't ask Surfline about a spot again until its forecast is this old
const RETRY_AFTER = 1 * HOUR; // after losing the connection
const PAUSE = 10_000; // milliseconds between spots
const DAYS = 7; // as far ahead as surfline-mcp can ask
const FIRST_LIGHT = 0.5 * HOUR; // offer hours from half an hour before sunrise
const LAST_START = 1 * HOUR; // to an hour before sunset
const WRONG_PLACE = 5; // km
const KMH = { KTS: 1.852, MPH: 1.609, KPH: 1 };
const COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"];

/** Keeps the forecasts up to date. `records` holds one for each Surfline link, and is what gets saved. */
export class Forecasts {
  constructor({ spots, records = {}, ask, save = () => {}, log = () => {}, pause = PAUSE, now = () => Date.now() / 1000, sample = false }) {
    Object.assign(this, { spots, records, ask, save, log, pause, now, sample, updating: null, problem: null });
  }

  /** Spots whose forecast is missing or old. */
  due() {
    return this.spots.filter(({ surfline }) => surfline && !(this.now() - this.records[surfline]?.at < FRESH_FOR));
  }

  /** Whether an automatic update may start now. After a refusal it never does: a person has to restart it. */
  ready() {
    return !this.updating && this.due().length > 0 && (!this.problem || this.now() >= this.problem.retry_at);
  }

  /** Ask Surfline about each spot that is due, with a pause in between. The first refusal ends it. */
  async update() {
    const due = this.due();
    this.problem = null;
    this.updating = { done: 0, total: due.length };
    try {
      for (const spot of due) {
        if (this.updating.done) await sleep(this.pause);
        const record = await this.#record(spot);
        this.records[spot.surfline] = { at: this.now(), ...record };
        this.save("forecasts.json", this.records);
        this.updating.done += 1;
        const lacks = !record.why && missingExtras(record);
        this.log(`${String(this.updating.done).padStart(3)} of ${due.length}  ${spot.name}${record.why ? `: ${record.why}` : ""}${lacks ? ` (no ${lacks})` : ""}`);
      }
    } catch (error) {
      if (!(error instanceof SurflineProblem)) throw error;
      const at = this.now();
      this.problem = { at, text: error.message, retry_at: error.scope === "later" ? at + RETRY_AFTER : Infinity };
      this.log(`Stopped after ${this.updating.done} of ${due.length} spots. ${error.message}`);
    } finally {
      this.updating = null;
    }
  }

  async #record(spot) {
    try {
      const spotId = spot.surfline.match(/[0-9a-f]{24}/)?.[0];
      if (!spotId) throw new SurflineProblem("its link in spots.json isn't a Surfline spot", "spot");
      const answer = await this.ask("get_spot_forecast", { spotId, days: DAYS, intervalHours: 1 });
      try {
        const record = readForecast(answer, spot);
        if (missingExtras(record)) this.save("unreadable.json", answer); // to see why, without asking again
        return record;
      } catch (error) {
        if (error instanceof SurflineProblem) throw error;
        this.save("unreadable.json", answer);
        throw new SurflineProblem(`Surfline's answer wasn't laid out as expected (${error.message}). It's saved in private/unreadable.json. Show that file to Claude to get this fixed.`);
      }
    } catch (error) {
      if (error.scope !== "spot") throw error;
      return { why: error.message };
    }
  }

  /** What the page loads. */
  page() {
    const { sample, updating, problem } = this;
    const spots = this.spots.map((spot) => ({ ...spot, ...(this.records[spot.surfline] ?? (spot.surfline ? {} : { why: "it has no link in spots.json" })) }));
    return { sample, updating, problem: problem && { at: problem.at, text: problem.text }, spots };
  }
}

/**
 * One spot's forecast, worded for the page: `days` holds the daylight hours of each Sydney date, and
 * `tides` the highs and lows. Tides and weather are extras, so anything odd in them is left out.
 * `scale` is what the surf heights are in. "HI" is the Hawaiian scale, as on surfline.com in
 * Australia, and "FT" is face height. Both are in feet.
 */
export function readForecast({ ratings, surf, wind, sunlight, tides, weather }, spot) {
  const hours = ratings.data.rating ?? []; // it's null for a spot Surfline doesn't rate
  if (hours.length && hours[1]?.timestamp - hours[0].timestamp !== HOUR) throw new Error("it isn't hour by hour");
  const { location } = ratings.associated;
  const away = location ? kmBetween(location, spot) : 0;
  if (away > WRONG_PLACE) throw new SurflineProblem(`its link is for a place ${Math.round(away)} km away`, "spot");

  const daylight = sunlight.data.sunlight;
  const mornings = daylight.map(({ sunrise }) => sydney(sunrise).hour);
  if (!mornings.length || mornings.some((hour) => hour < 4 || hour > 8)) throw new Error("sunrise isn't in the morning");

  const surfAt = new Map(surf.data.surf.map((hour) => [hour.timestamp, hour.surf]));
  const windAt = new Map(wind.data.wind.map((hour) => [hour.timestamp, hour]));
  const weatherAt = new Map(list(weather?.data?.weather).map((hour) => [hour?.timestamp, hour]));
  const scale = surf.associated?.units?.waveHeight ?? "FT"; // what was asked for may not be what came,
  const speedUnit = wind.associated?.units?.windSpeed ?? "KTS"; // so go by what the answer says
  const days = {};
  for (const { timestamp: time, rating } of hours) {
    const label = rating && rating.key;
    if (label === undefined) throw new Error("an hour has no rating");
    if (label === null) continue; // Surfline didn't rate this hour
    if (!daylight.some(({ sunrise, sunset }) => time >= sunrise - FIRST_LIGHT && time <= sunset - LAST_START)) continue;
    (days[sydney(time).date] ??= []).push({
      time,
      rating: label,
      surf: surfWords(surfAt.get(time), scale),
      wind: windWords(windAt.get(time), speedUnit),
      weather: weatherWords(weatherAt.get(time), weather?.associated?.units?.temperature ?? "C"),
    });
  }
  if (!Object.keys(days).length) throw new SurflineProblem("Surfline doesn't rate it", "spot");
  return { days, tides: highsAndLows(tides), scale };
}

/** Which extras a forecast came without, such as "tides or weather". */
function missingExtras({ days, tides }) {
  const weather = Object.values(days).flat().some((hour) => hour.weather);
  return [!tides.length && "tides", !weather && "weather"].filter(Boolean).join(" or ");
}

const list = (value) => (Array.isArray(value) ? value : []);

/** Such as { time: 1799090000, type: "high", height: "1.6 m" }. */
function highsAndLows(tides) {
  const unit = String(tides?.associated?.units?.tideHeight ?? "M").toLowerCase();
  return list(tides?.data?.tides)
    .filter((tide) => (tide?.type === "HIGH" || tide?.type === "LOW") && Number.isFinite(tide.timestamp) && Number.isFinite(tide.height))
    .map(({ timestamp, type, height }) => ({ time: timestamp, type: type.toLowerCase(), height: `${(Math.round(height * 10) / 10).toFixed(1)} ${unit}` }));
}

/** Such as "22°C, mostly clear". */
function weatherWords(weather, unit) {
  const degrees = Number.isFinite(weather?.temperature) && `${Math.round(weather.temperature)}°${unit}`;
  const sky = typeof weather?.condition === "string" && weather.condition.replace(/^NIGHT_/, "").replaceAll("_", " ").toLowerCase();
  return [degrees, sky].filter(Boolean).join(", ");
}

/** Such as "1–3 ft, waist to chest". */
function surfWords(surf, scale) {
  if (typeof surf?.max !== "number") return ""; // missing isn't the same as flat
  const { min, max, plus, humanRelation } = surf;
  if (max === 0) return "flat";
  const size = `${min === max ? max : `${min}–${max}`}${plus ? "+" : ""} ${scale === "HI" ? "ft" : scale.toLowerCase()}`;
  return humanRelation ? `${size}, ${humanRelation[0].toLowerCase()}${humanRelation.slice(1)}` : size;
}

/** Such as "12 km/h WNW, offshore, gusts 18". */
function windWords(wind, unit) {
  if (typeof wind?.speed !== "number") return ""; // missing isn't the same as calm
  if (!KMH[unit]) throw new Error(`wind is in ${unit}`);
  const kmh = (speed) => Math.round(speed * KMH[unit]);
  const from = COMPASS[Math.round(wind.direction / 22.5) % 16];
  const type = wind.directionType?.toLowerCase().replace("_", "-");
  return [`${kmh(wind.speed)} km/h ${from}`, type, wind.gust && `gusts ${kmh(wind.gust)}`].filter(Boolean).join(", ");
}

const sydneyParts = new Intl.DateTimeFormat("en-AU", {
  timeZone: "Australia/Sydney",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  hourCycle: "h23",
});
function sydney(seconds) {
  const part = Object.fromEntries(sydneyParts.formatToParts(new Date(seconds * 1000)).map(({ type, value }) => [type, value]));
  return { date: `${part.year}-${part.month}-${part.day}`, hour: Number(part.hour) };
}

function kmBetween(a, b) {
  const rad = Math.PI / 180;
  const h =
    Math.sin(((b.lat - a.lat) * rad) / 2) ** 2 +
    Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(((b.lon - a.lon) * rad) / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(h));
}
