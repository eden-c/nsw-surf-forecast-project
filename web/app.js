"use strict";

const HOUR = 3600;
const OLD_AFTER = 24 * HOUR;
const RELOAD_AFTER = 0.5 * HOUR;
const WORTH_IT = 0.5 * HOUR; // an hour counts only if you'd get there with this much of it left
const PER_KM = 1.5; // minutes of driving for each straight-line km, where the route isn't known
// Surfline's scale, worst to best. (Very good isn't on it, but surfline-mcp lists it.)
const RATINGS = ["VERY_POOR", "POOR", "POOR_TO_FAIR", "FAIR", "FAIR_TO_GOOD", "GOOD", "VERY_GOOD", "EPIC"];
const GREEN = RATINGS.indexOf("FAIR");

let forecast = null; // the contents of forecast.json
let loadedAt = 0;
let place = null; // {lat, lon, near}. Kept in memory only: never saved and never sent anywhere.
let day = null; // the chosen date, such as "2027-01-05"

const $ = (id) => document.getElementById(id);
const now = () => Date.now() / 1000;

// ---------- Words and numbers ----------

function sydneyFormat(options) {
  const format = new Intl.DateTimeFormat("en-AU", { timeZone: "Australia/Sydney", ...options });
  return (seconds) => format.format(new Date(seconds * 1000));
}
const clockHour = sydneyFormat({ hour: "numeric" }); // 7 am
const clockMinutes = sydneyFormat({ hour: "numeric", minute: "2-digit" }); // 5:12 am
const clock = (seconds) => (seconds % HOUR ? clockMinutes(seconds) : clockHour(seconds)); // whichever it needs
const clock24 = sydneyFormat({ hour: "2-digit", minute: "2-digit", hourCycle: "h23" }); // 05:12
const sydneyDay = sydneyFormat({ year: "numeric", month: "2-digit", day: "2-digit" }); // 05/01/2027
const sydneyDate = (seconds) => sydneyDay(seconds).split("/").reverse().join("-"); // 2027-01-05

/** When a clock in Sydney shows this time on this date. */
function sydneyTime(date, time) {
  const utc = Date.parse(`${date}T${time}Z`) / 1000;
  const [summer, winter] = [utc - 11 * HOUR, utc - 10 * HOUR];
  return clock24(summer) === time ? summer : winter;
}

function dateWords(date, options) {
  return new Date(`${date}T00:00:00Z`).toLocaleDateString("en-AU", { timeZone: "UTC", ...options });
}
const isToday = (date) => date === sydneyDate(now());
const dayName = (date) => (isToday(date) ? "Today" : dateWords(date, { weekday: "short" }));
const shortDate = (date) => dateWords(date, { day: "numeric", month: "short" });
const inSentence = (date) => (isToday(date) ? "today" : `on ${dateWords(date, { weekday: "short" })} ${shortDate(date)}`);
const timeAndDay = (seconds) => `${clockMinutes(seconds)} ${inSentence(sydneyDate(seconds))}`;
const span = (run) => `${clock(run[0].from)} to ${clock(run.at(-1).time + HOUR)}`; // to the end of its last hour
const count = (n, thing) => `${n} ${thing}${n === 1 ? "" : "s"}`;
const ratingWords = (rating) => rating[0] + rating.slice(1).toLowerCase().replaceAll("_", " "); // Fair to good
const unbroken = (words) => words.replaceAll(" ", "\u00a0"); // kept on one line
const distanceWords = (km) => (km < 10 ? `${km.toFixed(1)} km` : `${Math.round(km).toLocaleString("en-AU")} km`);
const driveWords = (minutes) => [minutes >= 60 && `${Math.floor(minutes / 60)} h`, minutes % 60 && `${minutes % 60} min`].filter(Boolean).join(" ");

function kmBetween(a, b) {
  const rad = Math.PI / 180;
  const h =
    Math.sin(((b.lat - a.lat) * rad) / 2) ** 2 +
    Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(((b.lon - a.lon) * rad) / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(h));
}

/** An estimate in minutes, rounded up to 5. drives.json has the routes from each suburb, so this takes
 *  the nearest suburb's and allows for how much closer or further away you are. */
function driveMinutes(spot) {
  const { near } = place;
  const fromSuburb = kmBetween(near, spot);
  const route = forecast.drives?.[spot.name]?.[near.name] ?? 5 + PER_KM * fromSuburb;
  return Math.max(5, Math.ceil((route + PER_KM * (kmBetween(place, spot) - fromSuburb)) / 5) * 5);
}

// ---------- Which spots are green ----------

const rank = (hour) => RATINGS.indexOf(hour.rating);
const isGreen = (hour) => rank(hour) >= GREEN;
const hoursLeft = (spot, date) => (spot.days?.[date] ?? []).filter((hour) => hour.time + HOUR > now());
const freeFrom = () => $("free").value; // such as "05:30", or "" for any time
const startOf = (date) => (freeFrom() ? Math.max(now(), sydneyTime(date, freeFrom())) : 0);

/** The hours that pass a test, in unbroken runs. */
function runsOf(hours, test) {
  const runs = [];
  for (const hour of hours.filter(test)) {
    if (runs.at(-1)?.at(-1).time === hour.time - HOUR) runs.at(-1).push(hour);
    else runs.push([hour]);
  }
  return runs;
}

/** The longest run at the best rating in these hours, and the green run around it. */
function bestStretch(hours) {
  const top = Math.max(...hours.map(rank));
  const best = runsOf(hours, (hour) => rank(hour) === top).reduce((a, b) => (b.length > a.length ? b : a));
  return { best, green: runsOf(hours, isGreen).find((run) => run.includes(best[0])) ?? best };
}

/** Every spot you can still surf that day, closest first. Without a place they go north to south.
 *  With a "free from" time, the best rating you can get there for comes first, then the shortest drive. */
function spotsOn(date) {
  const start = startOf(date);
  const spots = [];
  for (const spot of forecast.spots) {
    const drive = start && place ? driveMinutes(spot) : 0;
    const there = start + drive * 60;
    const hours = hoursLeft(spot, date)
      .map((hour) => ({ ...hour, from: Math.max(hour.time, there) }))
      .filter((hour) => hour.time + HOUR - hour.from >= WORTH_IT);
    if (hours.length) spots.push({ ...spot, drive, there, km: place && kmBetween(place, spot), ...bestStretch(hours) });
  }
  const closest = place ? (a, b) => a.km - b.km : (a, b) => b.lat - a.lat;
  return spots.sort(start ? (a, b) => rank(b.best[0]) - rank(a.best[0]) || a.drive - b.drive || closest(a, b) : closest);
}
const greenSpots = (date) => spotsOn(date).filter((spot) => isGreen(spot.best[0]));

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
const surfWords = ({ scale, best: [{ surf }] }) => (scale === "HI" ? surf : surf.replace(" ft", " ft face height"));

/** The high and low tides around a stretch: the last one before it to the first one after it, that day. */
function tideWords(tides = [], run) {
  const turns = tides.filter((tide) => sydneyDate(tide.time) === day);
  const before = turns.findLastIndex((tide) => tide.time <= run[0].from);
  const after = turns.findIndex((tide) => tide.time >= run.at(-1).time + HOUR);
  const around = turns.slice(Math.max(before, 0), after < 0 ? undefined : after + 1);
  const words = around.map(({ time, type, height }) => unbroken(`${type} ${clockMinutes(time)} (${height})`)).join(", ");
  return words && words[0].toUpperCase() + words.slice(1);
}

function card(spot) {
  const { name, region, surfline, km, drive, there, best, green, tides } = spot;
  const [{ rating, wind, weather }] = best;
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
    element("p", "best", element("span", "rating", ratingWords(rating)), " ", element("strong", "", span(best))),
    green.length > best.length ? element("p", "window", `Green from ${span(green)}`) : "",
    element(
      "dl",
      "",
      fact("Drive", drive && `About ${driveWords(drive)}, there by ${clock(there)}`),
      fact("Surf", surfWords(spot)),
      fact("Wind", wind),
      fact("Tide", tideWords(tides, best)),
      fact("Air", weather),
    ),
    forecast.sample ? "" : element("p", "more", link),
  );
  item.dataset.rating = rating;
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

  $("place").hidden = $("days").hidden = $("free-from").hidden = !days.length;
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
  const start = startOf(day);
  const when = `${inSentence(day)}${start ? ` ${unbroken(`from ${clock(start)}`)}` : ""}`;
  if (green.length) {
    say("summary", `${count(green.length, "green spot")} ${when}`);
    if (!start) say("hint", place ? "Closest first, in a straight line." : "Listed north to south. Share your location to see the closest first.");
    else say("hint", `Best rating first${place ? ", then the shortest drive. Drive times are estimates for light traffic." : ". Share your location or choose a suburb to allow for the drive."}`);
  } else {
    const all = spotsOn(day);
    const later = days.filter((date) => date > day);
    const next = later.find((date) => greenSpots(date).length);
    const hints = [];
    if (all.length) {
      const { name, best } = all.reduce((a, b) => (rank(b.best[0]) > rank(a.best[0]) ? b : a));
      hints.push(`The best is ${ratingWords(best[0].rating)} at ${name}, ${span(best)}.`);
    } else hints.push("By then it's too close to dark.");
    if (next) hints.push(`The next green day is ${dateWords(next, { weekday: "long" })} ${shortDate(next)}, with ${count(greenSpots(next).length, "spot")}.`);
    else if (later.length) hints.push("No later day has a green spot.");
    say("summary", `No green spots ${when}`);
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

const suburbList = () => Object.values(forecast.suburbs).flatMap((group) => Object.entries(group).map(([name, [lat, lon]]) => ({ name, lat, lon })));

function setPlace(coords, note) {
  place = coords && { ...coords, near: suburbList().reduce((a, b) => (kmBetween(coords, b) < kmBetween(coords, a) ? b : a)) };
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
  setPlace(suburbList().find((suburb) => suburb.name === name) ?? null, "");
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
for (let time = 4; time <= 19; time += 0.5) {
  const clockTime = `${String(Math.floor(time)).padStart(2, "0")}:${time % 1 ? "30" : "00"}`;
  $("free").append(new Option(clock(sydneyTime(sydneyDate(now()), clockTime)), clockTime));
}
$("free").addEventListener("change", draw);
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
