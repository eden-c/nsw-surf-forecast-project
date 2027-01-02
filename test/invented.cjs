// Made-up answers laid out like Surfline's, for testing. None of this is a real forecast.
// The layout follows real answers saved in two public projects, TGOlson/surfline and
// mhelmetag/surflinef, and the types in surfline-mcp.

const spots = require("../spots.json");

const HOUR = 3600;
const LABELS = ["VERY_POOR", "POOR", "POOR_TO_FAIR", "FAIR", "FAIR_TO_GOOD", "GOOD", "EPIC"];
const START = Date.UTC(2027, 0, 4, 13) / 1000; // midnight on Tuesday 5 January 2027 in Sydney
const SUNRISE = 5 * HOUR + 52 * 60;
const SUNSET = 20 * HOUR + 9 * 60;

const DAYS = [1.9, 1.5, -1, 2.3, 3.2, 1.1, 0.4]; // how good each day is: the third has nothing green
// Each size on the Hawaiian scale, then as the height of the wave's face
const SIZES = [
  { HI: [0, 1], FT: [0, 1], plus: false, humanRelation: "Shin to knee" },
  { HI: [0, 1], FT: [1, 2], plus: false, humanRelation: "Ankle to knee" },
  { HI: [1, 2], FT: [2, 3], plus: false, humanRelation: "Thigh to waist" },
  { HI: [1, 3], FT: [3, 4], plus: false, humanRelation: "Waist to chest" },
  { HI: [2, 3], FT: [4, 6], plus: false, humanRelation: "Chest to overhead" },
  { HI: [2, 3], FT: [4, 6], plus: true, humanRelation: "Chest to 1ft overhead" },
  { HI: [3, 4], FT: [6, 8], plus: false, humanRelation: "Overhead to well overhead" },
];
const SKIES = ["CLEAR", "MOSTLY_CLEAR", "LIGHT_SHOWERS", "MOSTLY_CLOUDY", "CLEAR", "CLOUDY", "HEAVY_RAIN"]; // one for each day
const FIRST_HIGH = 5 * HOUR + 12 * 60; // high tide at 5:12 am on the first day,
const TIDE_TURNS = 6 * HOUR + 12.5 * 60; // then low and high by turns, this far apart
const UNITS = { temperature: "C", tideHeight: "M", swellHeight: "FT", waveHeight: "FT", windSpeed: "KTS", pressure: "MB" };

const idOf = (spot) => spot.surfline.match(/[0-9a-f]{24}/)[0];

/** What surfline-mcp's get_spot_forecast gives for one spot, with surf heights on either scale. */
function spotForecast(spotId, days = 7, scale = "HI") {
  const index = spots.findIndex((spot) => idOf(spot) === spotId);
  const { lat, lon } = spots[index];
  const luck = ((index * 7) % 11) / 5 - 1; // from -1 to 1, different for each beach
  const hours = Array.from({ length: days * 24 }, (_, i) => {
    const hour = i % 24;
    const timeOfDay = hour < 6 ? 0 : hour < 10 ? 1 : hour < 12 ? 0.4 : -0.6;
    const score = Math.max(0, Math.min(6, Math.round(DAYS[Math.floor(i / 24)] + luck + timeOfDay)));
    return { timestamp: START + i * HOUR, utcOffset: 11, hour, score };
  });
  const associated = { units: UNITS, utcOffset: 11, location: { lat: lat + 0.002, lon: lon + 0.003 }, runInitializationTimestamp: START - 6 * HOUR };
  const at = ({ timestamp, utcOffset }, values) => ({ timestamp, utcOffset, ...values });
  const light = Array.from({ length: days }, (_, d) => {
    const midnight = START + d * 24 * HOUR;
    const times = { midnight, dawn: midnight + SUNRISE - 1700, sunrise: midnight + SUNRISE, sunset: midnight + SUNSET, dusk: midnight + SUNSET + 1700 };
    return { ...times, ...Object.fromEntries(Object.keys(times).map((name) => [`${name}UTCOffset`, 11])) };
  });
  const turns = Array.from({ length: days * 4 }, (_, i) => ({ timestamp: START + FIRST_HIGH + i * TIDE_TURNS, utcOffset: 11, type: i % 2 ? "LOW" : "HIGH", height: [1.62, 0.41, 1.38, 0.56][i % 4] }));
  const tides = [...hours.map((h) => at(h, { type: "NORMAL", height: 1 })), ...turns.filter(({ timestamp }) => timestamp < START + days * 24 * HOUR)].sort((a, b) => a.timestamp - b.timestamp);
  const weather = hours.map((h, i) => at(h, { temperature: 18.4 + Math.min(h.hour, 14) / 2, condition: `${h.hour < 6 || h.hour > 19 ? "NIGHT_" : ""}${SKIES[Math.floor(i / 24)]}`, pressure: 1015 }));
  return {
    spotId,
    days,
    intervalHours: 1,
    ratings: {
      associated: { location: associated.location, runInitializationTimestamp: associated.runInitializationTimestamp },
      data: { rating: hours.map((h) => at(h, { rating: { key: LABELS[h.score], value: h.score } })) },
    },
    surf: {
      associated: { ...associated, units: { ...UNITS, waveHeight: scale } },
      data: {
        surf: hours.map((h) => {
          const { [scale]: [min, max], plus, humanRelation } = SIZES[h.score];
          return at(h, { surf: { min, max, optimalScore: 1, plus, humanRelation, raw: { min: min - 0.2, max: max - 0.1 } } });
        }),
      },
    },
    wind: {
      associated,
      data: {
        wind: hours.map((h) =>
          at(h, h.hour < 11 ? { speed: 5.4, direction: 292.5, directionType: "Offshore", gust: 8.1, optimalScore: 2 } : { speed: 12.3, direction: 45, directionType: "Onshore", gust: 16.9, optimalScore: 0 }),
        ),
      },
    },
    tides: { associated: { utcOffset: 11, units: UNITS, tideLocation: { name: "Made up", min: 0, max: 2, lat, lon, mean: 1 } }, data: { tides } },
    weather: { associated: { ...associated, weatherIconPath: "" }, data: { sunlightTimes: light, weather }, permissions: { data: [], violations: [] } },
    sunlight: { associated: { location: associated.location }, data: { sunlight: light } },
  };
}

module.exports = { HOUR, START, idOf, spotForecast };
