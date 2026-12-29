"use strict";

const HOUR = 3600;
const STALE_AFTER = 36 * HOUR;
const RELOAD_AFTER = 0.5 * HOUR;
const COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"];

let forecast = null; // the contents of data/forecast.json
let loadedAt = 0;
let place = null; // {lat, lon}. Kept in memory only: never saved and never sent anywhere.
let day = null; // the chosen date, such as "2026-12-29"

const $ = (id) => document.getElementById(id);
const now = () => Date.now() / 1000;

// ---------- Words and numbers ----------

function sydneyFormat(options) {
  const format = new Intl.DateTimeFormat("en-AU", { timeZone: "Australia/Sydney", ...options });
  return (seconds) => format.format(new Date(seconds * 1000));
}
const clock = sydneyFormat({ hour: "numeric" }); // 7 am
const clockMinutes = sydneyFormat({ hour: "numeric", minute: "2-digit" }); // 3:43 am
const sydneyDate = (seconds) => new Date(seconds * 1000).toLocaleDateString("en-CA", { timeZone: "Australia/Sydney" }); // 2026-12-29

function dateWords(date, options) {
  return new Date(`${date}T00:00:00Z`).toLocaleDateString("en-AU", { timeZone: "UTC", ...options });
}
const dayName = (date) => (date === sydneyDate(now()) ? "Today" : dateWords(date, { weekday: "short" }));
const shortDate = (date) => dateWords(date, { day: "numeric", month: "short" });
const inSentence = (date) => (date === sydneyDate(now()) ? "today" : `on ${dateWords(date, { weekday: "short" })} ${shortDate(date)}`);
const count = (n, thing) => `${n} ${thing}${n === 1 ? "" : "s"}`;
const compass = (degrees) => COMPASS[Math.round(degrees / 22.5) % 16];
const outOf100 = (score) => `${score} out of 100${forecast.sample ? " (sample)" : ""}`;
const distanceWords = (km) => (km < 10 ? `${km.toFixed(1)} km` : `${Math.round(km).toLocaleString("en-AU")} km`);

function kmBetween(a, b) {
  const rad = Math.PI / 180;
  const h =
    Math.sin(((b.lat - a.lat) * rad) / 2) ** 2 +
    Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(((b.lon - a.lon) * rad) / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(h));
}

// ---------- Which spots are green ----------

const openDays = () => forecast.days.filter((d) => d.last_start + HOUR > now()).map((d) => d.date);

function greenSpots(date) {
  const spots = [];
  for (const spot of forecast.spots) {
    const hours = (spot.green[date] || []).filter((h) => h.time + HOUR > now()); // hours still to come
    if (!hours.length) continue;
    const best = hours.reduce((a, b) => (b.score > a.score ? b : a));
    const times = new Set(hours.map((h) => h.time));
    let from = best.time;
    let to = best.time;
    while (times.has(from - HOUR)) from -= HOUR;
    while (times.has(to + HOUR)) to += HOUR;
    spots.push({ ...spot, best, from, to, km: place && kmBetween(place, spot) });
  }
  return place ? spots.sort((a, b) => a.km - b.km) : spots; // the file lists them north to south
}

// ---------- Drawing the page ----------

function element(tag, className, ...content) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.append(...content);
  return node;
}

function say(id, text) {
  $(id).textContent = text;
  $(id).hidden = !text;
}

function card(spot) {
  const { best } = spot;
  const [height, period, swellFrom] = best.swell;
  const [speed, windFrom, effect] = best.wind;
  const fact = (name, value) => element("div", "", element("dt", "", name), element("dd", "", value));
  return element(
    "li",
    "spot",
    element("h3", "", spot.name),
    spot.km === null ? "" : element("p", "distance", distanceWords(spot.km)),
    element("p", "region", spot.region),
    element("p", "best", "Best around ", element("strong", "", clock(best.time))),
    spot.from === spot.to ? "" : element("p", "window", `Green from ${clock(spot.from)} to ${clock(spot.to)}`),
    element(
      "dl",
      "",
      fact("Swell", `${height.toFixed(1)} m at ${period} s from the ${compass(swellFrom)}`),
      fact("Wind", `${speed} km/h ${compass(windFrom)}, ${effect}` + (best.gusts === null ? "" : `, gusts\u00a0${best.gusts}`)),
    ),
    element("p", "estimate", `Rough estimate: ${outOf100(best.score)}`),
  );
}

function dayButton(date) {
  const button = element("button", "", element("strong", "", dayName(date)), element("span", "", shortDate(date)), element("span", "count", `${greenSpots(date).length} green`));
  button.type = "button";
  button.setAttribute("aria-pressed", String(date === day));
  button.addEventListener("click", () => {
    day = date;
    draw();
  });
  return button;
}

function draw() {
  if (!forecast) return;
  const days = openDays();
  const age = now() - forecast.made_at;
  $("sample").hidden = !forecast.sample;
  say("stale", age > STALE_AFTER ? `This forecast is ${Math.round(age / (24 * HOUR))} days old. The daily update may have stopped.` : "");
  $("place").hidden = $("days").hidden = !days.length;
  $("locate").classList.toggle("link", Boolean(place)); // the big button has done its job
  $("locate").textContent = place && !$("suburb").value ? "Update my location" : "Use my location";
  if (!days.length) {
    say("summary", "This forecast has run out");
    say("hint", "There are no days left in it. The daily update has probably stopped.");
    $("spots").replaceChildren();
    say("gaps", "");
    return;
  }
  if (!days.includes(day)) day = days[0];

  const scrolled = $("days").scrollLeft;
  const hadFocus = $("days").contains(document.activeElement);
  $("days").replaceChildren(...days.map(dayButton));
  $("days").scrollLeft = scrolled;
  if (hadFocus) $("days").querySelector("[aria-pressed=true]").focus({ preventScroll: true });

  const spots = greenSpots(day);
  if (spots.length) {
    say("summary", `${count(spots.length, "green spot")} ${inSentence(day)}`);
    say("hint", place ? "Closest first, in a straight line." : "Listed north to south. Share your location to see the closest first.");
  } else {
    const { best } = forecast.days.find((d) => d.date === day);
    const later = days.filter((d) => d > day);
    const next = later.find((d) => greenSpots(d).length);
    const hints = [];
    if (best.time + HOUR > now()) hints.push(`The best hour is ${clock(best.time)} at ${best.name}, scoring ${outOf100(best.score)}.`);
    if (next) hints.push(`The next green day is ${dateWords(next, { weekday: "long" })} ${shortDate(next)}, with ${count(greenSpots(next).length, "spot")}.`);
    else if (later.length) hints.push("No later day has a green spot.");
    say("summary", `No green spots ${inSentence(day)}`);
    say("hint", hints.join(" "));
  }
  $("spots").replaceChildren(...spots.map(card));
  const gaps = forecast.spots.filter((s) => !(day in s.green)).map((s) => s.name);
  say("gaps", gaps.length ? `No forecast for this day at: ${gaps.join(", ")}.` : "");
  const made = sydneyDate(forecast.made_at);
  say("made", `Updated at ${clockMinutes(forecast.made_at)} on ${dateWords(made, { weekday: "short" })} ${shortDate(made)}, Sydney time. It covers ${count(forecast.days.length, "day")}.`);
}

// ---------- Where you are ----------

function setPlace(coords, note) {
  place = coords;
  say("place-note", note);
  draw();
}

function showPicker(open) {
  $("picker").hidden = !open;
  $("choose").hidden = open;
}

function locate() {
  const refuse = (note) => {
    showPicker(true);
    say("place-note", note);
    $("suburb").focus();
  };
  if (!navigator.geolocation) {
    refuse("This browser can't share your location. Choose a suburb instead.");
    return;
  }
  $("locate").disabled = true;
  navigator.geolocation.getCurrentPosition(
    ({ coords }) => {
      $("locate").disabled = false;
      $("suburb").value = "";
      remember("");
      showPicker(false);
      setPlace({ lat: coords.latitude, lon: coords.longitude }, "Measured from your location, which stays on this device.");
    },
    (error) => {
      $("locate").disabled = false;
      refuse(error.code === 1 ? "Location is turned off for this page. Choose a suburb instead." : "Your location couldn't be found. Choose a suburb instead.");
    },
    { timeout: 10000, maximumAge: 10 * 60 * 1000 },
  );
}

function chooseSuburb() {
  const name = $("suburb").value;
  remember(name);
  const group = Object.values(forecast.suburbs).find((suburbs) => name in suburbs);
  setPlace(group ? { lat: group[name][0], lon: group[name][1] } : null, "");
}

// Only the suburb you choose is remembered for next time, never your location.
function remember(suburb) {
  try {
    localStorage.setItem("suburb", suburb);
  } catch {
    // Private browsing can refuse this. Choosing again next time is fine.
  }
}
function remembered() {
  try {
    return localStorage.getItem("suburb") || "";
  } catch {
    return "";
  }
}

async function startingPlace() {
  for (const [region, suburbs] of Object.entries(forecast.suburbs)) {
    const group = element("optgroup", "");
    group.label = region;
    group.append(...Object.keys(suburbs).map((name) => new Option(name, name)));
    $("suburb").append(group);
  }
  $("suburb").value = remembered();
  if ($("suburb").value) {
    showPicker(true);
    chooseSuburb();
    return;
  }
  // If you have already said yes to this page, there is no need to ask for a tap.
  const permission = await navigator.permissions?.query({ name: "geolocation" }).catch(() => null);
  if (permission?.state === "granted") locate();
}

// ---------- Loading ----------

async function load() {
  $("retry").hidden = true;
  try {
    const reply = await fetch("data/forecast.json", { cache: "no-cache" });
    if (!reply.ok) throw new Error(`HTTP ${reply.status}`);
    const fresh = await reply.json();
    const first = !forecast;
    forecast = fresh;
    loadedAt = now();
    draw();
    if (first) await startingPlace();
  } catch (error) {
    console.error(error);
    if (forecast) return; // keep showing what we have
    say("summary", "The forecast didn't load");
    say("hint", "Check your connection, then try again.");
    $("retry").hidden = false;
  }
}

$("locate").addEventListener("click", locate);
$("choose").addEventListener("click", () => {
  showPicker(true);
  $("suburb").focus();
});
$("suburb").addEventListener("change", chooseSuburb);
$("retry").addEventListener("click", load);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) return;
  draw(); // hours may have passed while the phone was in your pocket
  if (now() - loadedAt > RELOAD_AFTER) load();
});
load();
