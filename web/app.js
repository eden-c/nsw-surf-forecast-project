"use strict";

const HOUR = 3600;
const OLD_AFTER = 24 * HOUR;
const RELOAD_AFTER = 0.5 * HOUR;
// Surfline's scale, worst to best. (Very good isn't on it, but surfline-mcp lists it.)
const RATINGS = ["VERY_POOR", "POOR", "POOR_TO_FAIR", "FAIR", "FAIR_TO_GOOD", "GOOD", "VERY_GOOD", "EPIC"];
const GREEN = RATINGS.indexOf("FAIR");

let forecast = null; // the contents of forecast.json
let loadedAt = 0;
let place = null; // {lat, lon}. Kept in memory only: never saved and never sent anywhere.
let day = null; // the chosen date, such as "2027-01-05"

const $ = (id) => document.getElementById(id);
const now = () => Date.now() / 1000;

// ---------- Words and numbers ----------

function sydneyFormat(options) {
  const format = new Intl.DateTimeFormat("en-AU", { timeZone: "Australia/Sydney", ...options });
  return (seconds) => format.format(new Date(seconds * 1000));
}
const clock = sydneyFormat({ hour: "numeric" }); // 7 am
const clockMinutes = sydneyFormat({ hour: "numeric", minute: "2-digit" }); // 5:12 am
const sydneyDay = sydneyFormat({ year: "numeric", month: "2-digit", day: "2-digit" }); // 05/01/2027
const sydneyDate = (seconds) => sydneyDay(seconds).split("/").reverse().join("-"); // 2027-01-05

function dateWords(date, options) {
  return new Date(`${date}T00:00:00Z`).toLocaleDateString("en-AU", { timeZone: "UTC", ...options });
}
const isToday = (date) => date === sydneyDate(now());
const dayName = (date) => (isToday(date) ? "Today" : dateWords(date, { weekday: "short" }));
const shortDate = (date) => dateWords(date, { day: "numeric", month: "short" });
const inSentence = (date) => (isToday(date) ? "today" : `on ${dateWords(date, { weekday: "short" })} ${shortDate(date)}`);
const timeAndDay = (seconds) => `${clockMinutes(seconds)} ${inSentence(sydneyDate(seconds))}`;
const span = (from, to) => `${clock(from)} to ${clock(to + HOUR)}`; // from the start of one hour to the end of another
const count = (n, thing) => `${n} ${thing}${n === 1 ? "" : "s"}`;
const ratingWords = (rating) => rating[0] + rating.slice(1).toLowerCase().replaceAll("_", " "); // Fair to good
const distanceWords = (km) => (km < 10 ? `${km.toFixed(1)} km` : `${Math.round(km).toLocaleString("en-AU")} km`);

function kmBetween(a, b) {
  const rad = Math.PI / 180;
  const h =
    Math.sin(((b.lat - a.lat) * rad) / 2) ** 2 +
    Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(((b.lon - a.lon) * rad) / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(h));
}

// ---------- Which spots are green ----------

const rank = (hour) => RATINGS.indexOf(hour.rating);
const hoursLeft = (spot, date) => (spot.days?.[date] ?? []).filter((hour) => hour.time + HOUR > now());

/** The best rating in these hours, and the longest unbroken stretch that has it. */
function bestStretch(hours) {
  const top = Math.max(...hours.map(rank));
  let longest = [];
  let run = [];
  for (const hour of hours.filter((h) => rank(h) === top)) {
    run = run.at(-1)?.time === hour.time - HOUR ? [...run, hour] : [hour];
    if (run.length > longest.length) longest = run;
  }
  return { rank: top, rating: longest[0].rating, first: longest[0], from: longest[0].time, to: longest.at(-1).time };
}

/** Every spot with its best stretch of the day, closest first. Without a place they go north to south. */
function spotsOn(date) {
  const spots = [];
  for (const spot of forecast.spots) {
    const hours = hoursLeft(spot, date);
    if (hours.length) spots.push({ ...spot, hours, best: bestStretch(hours), km: place && kmBetween(place, spot) });
  }
  return spots.sort(place ? (a, b) => a.km - b.km : (a, b) => b.lat - a.lat);
}
const greenSpots = (date) => spotsOn(date).filter((spot) => spot.best.rank >= GREEN);

function openDays() {
  const dates = new Set(forecast.spots.flatMap((spot) => Object.keys(spot.days ?? {})));
  return [...dates].filter((date) => forecast.spots.some((spot) => hoursLeft(spot, date).length)).sort();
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

/** Forecasts saved before this page asked for surfline.com's scale have face heights, so say so. */
const surfWords = ({ scale, best }) => (scale === "HI" ? best.first.surf : best.first.surf.replace(" ft", " ft face height"));

function card(spot) {
  const { name, region, surfline, km, hours, best } = spot;
  const green = new Set(hours.filter((hour) => rank(hour) >= GREEN).map((hour) => hour.time));
  let { from, to } = best;
  while (green.has(from - HOUR)) from -= HOUR;
  while (green.has(to + HOUR)) to += HOUR;
  const wider = from < best.from || to > best.to;
  const fact = (label, value) => (value ? element("div", "", element("dt", "", label), element("dd", "", value)) : "");
  const link = element("a", "", "See it on Surfline");
  link.href = surfline;
  link.target = "_blank";
  link.rel = "noreferrer";
  const item = element(
    "li",
    "spot",
    element("h3", "", name),
    km === null ? "" : element("p", "distance", distanceWords(km)),
    element("p", "region", region),
    element("p", "best", element("span", "rating", ratingWords(best.rating)), " ", element("strong", "", span(best.from, best.to))),
    wider ? element("p", "window", `Green from ${span(from, to)}`) : "",
    element("dl", "", fact("Surf", surfWords(spot)), fact("Wind", best.first.wind)),
    forecast.sample ? "" : element("p", "more", link),
  );
  item.dataset.rating = best.rating;
  return item;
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

/** What a person needs to know before trusting the list. */
function alertWords(oldest) {
  const { updating, problem } = forecast;
  if (updating) return "";
  if (problem) return `The update stopped at ${timeAndDay(problem.at)}. ${problem.text}${oldest ? ` This forecast is from ${timeAndDay(oldest)}.` : ""}`;
  if (now() - oldest > OLD_AFTER) return `This forecast is from ${timeAndDay(oldest)}. Start this page on your laptop again to update it.`;
  return "";
}

function draw() {
  if (!forecast) return;
  const { sample, updating, problem, spots } = forecast;
  const times = spots.filter((spot) => spot.days).map((spot) => spot.at);
  const oldest = times.length ? Math.min(...times) : null;
  const days = openDays();

  $("sample").hidden = !sample;
  $("source").hidden = sample;
  say("meaning", `Newcastle to Wollongong. ${sample ? "Made-up ratings, for testing only." : "Green means Surfline rates it Fair or better."}`);
  say("alert", oldest || problem ? alertWords(oldest) : "");
  say("progress", updating && days.length ? `Updating from Surfline: ${updating.done} of ${count(updating.total, "spot")} done.` : "");
  say("made", oldest ? `Updated at ${timeAndDay(oldest)}, Sydney time.` : "");
  const missing = spots.filter((spot) => spot.why).map((spot) => `${spot.name} (${spot.why})`);
  const gaps = missing.length ? [`No forecast for ${missing.join(", ")}.`] : [];

  $("place").hidden = $("days").hidden = !days.length;
  $("locate").classList.toggle("link", Boolean(place)); // the big button has done its job
  $("locate").textContent = place && !$("suburb").value ? "Update my location" : "Use my location";
  if (!days.length) {
    $("spots").replaceChildren();
    say("scale", "");
    say("gaps", gaps.join(" "));
    if (updating) {
      say("summary", "Getting your first forecast");
      say("hint", `${updating.done} of ${count(updating.total, "spot")} done. This page fills in by itself.`);
    } else {
      say("summary", times.length ? "This forecast has run out" : "No forecast yet");
      say("hint", $("alert").hidden ? "Start this page on your laptop again to get a new one." : ""); // an alert says what to do
    }
    return;
  }
  if (!days.includes(day)) day = days[0];

  const scrolled = $("days").scrollLeft;
  const hadFocus = $("days").contains(document.activeElement);
  $("days").replaceChildren(...days.map(dayButton));
  $("days").scrollLeft = scrolled;
  if (hadFocus) $("days").querySelector("[aria-pressed=true]").focus({ preventScroll: true });

  const green = greenSpots(day);
  if (green.length) {
    say("summary", `${count(green.length, "green spot")} ${inSentence(day)}`);
    say("hint", place ? "Closest first, in a straight line." : "Listed north to south. Share your location to see the closest first.");
  } else {
    const { name, best } = spotsOn(day).reduce((a, b) => (b.best.rank > a.best.rank ? b : a));
    const later = days.filter((date) => date > day);
    const next = later.find((date) => greenSpots(date).length);
    const hints = [`The best is ${ratingWords(best.rating)} at ${name}, ${span(best.from, best.to)}.`];
    if (next) hints.push(`The next green day is ${dateWords(next, { weekday: "long" })} ${shortDate(next)}, with ${count(greenSpots(next).length, "spot")}.`);
    else if (later.length) hints.push("No later day has a green spot.");
    say("summary", `No green spots ${inSentence(day)}`);
    say("hint", hints.join(" "));
  }
  const older = green.some((spot) => surfWords(spot).includes("face height"));
  say("scale", older ? "Surf marked “face height” is from an older forecast, on a scale about double surfline.com's. The next update replaces it." : "");
  $("spots").replaceChildren(...green.map(card));

  const without = spots.filter((spot) => spot.days && !spot.days[day]).map((spot) => spot.name);
  if (without.length) gaps.push(`Nothing for this day at ${without.join(", ")}.`);
  const odd = new Set(spots.flatMap((spot) => hoursLeft(spot, day)).filter((hour) => rank(hour) < 0).map((hour) => ratingWords(hour.rating)));
  if (odd.size) gaps.push(`Surfline used ratings this page doesn't know, so it didn't count them as green: ${[...odd].join(", ")}.`);
  say("gaps", gaps.join(" "));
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
  const canLocate = window.isSecureContext && navigator.geolocation;
  $("locate").hidden = !canLocate;
  $("suburb").value = remembered();
  if ($("suburb").value) {
    showPicker(true);
    chooseSuburb();
  } else if (!canLocate) {
    showPicker(true);
    say("place-note", "Browsers only share your location with secure (https) pages, so choose a suburb.");
  } else {
    // If you have already said yes to this page, there is no need to ask for a tap.
    const permission = await navigator.permissions?.query({ name: "geolocation" }).catch(() => null);
    if (permission?.state === "granted") locate();
  }
}

// ---------- Loading ----------

async function load() {
  $("retry").hidden = true;
  try {
    const reply = await fetch("forecast.json");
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
    say("hint", "Check that the page is still running on your laptop, then try again.");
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
setInterval(() => {
  if (!document.hidden && forecast && (forecast.updating || now() - loadedAt > RELOAD_AFTER)) load();
}, 10_000);
load();
