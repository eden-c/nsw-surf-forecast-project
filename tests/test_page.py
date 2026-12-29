"""Drives the real page in Chrome at phone width, with sample data and a fixed clock.

Set SAVE_SCREENSHOTS=1 to refresh the pictures in docs/screenshots while the tests run.
"""

import json
import os
import re
import threading
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest
from playwright.sync_api import expect

from surf.build import build
from surf.openmeteo import SYDNEY
from surf.spots import ROOT

NOW = datetime(2026, 12, 29, 5, 0, tzinfo=SYDNEY)
NEAR_CURL_CURL = {"latitude": -33.7700, "longitude": 151.2880}  # 650 m from the beach
SCREENSHOTS = ROOT / "docs" / "screenshots"


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    folder = tmp_path_factory.mktemp("page")
    build(folder / "surf-forecast", "sample", NOW.timestamp())  # GitHub Pages also uses a subfolder

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/surf-forecast/"
    server.shutdown()


@pytest.fixture
def open_page(chrome, site):
    """Open the page on a phone. Every request it makes is recorded, and none may leave this machine."""
    contexts = []

    def go(location=None, now=NOW, change=None, width=390, wait=True, **options):
        context = chrome.new_context(
            viewport={"width": width, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
            locale="en-AU", timezone_id=options.pop("timezone_id", "Australia/Sydney"),
            geolocation=location, permissions=["geolocation"] if location else [], **options,
        )
        contexts.append(context)
        context.clock.set_fixed_time(now)
        page = context.new_page()
        page.requests, page.errors = [], []
        page.on("request", lambda r: page.requests.append(r.url))
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.on("console", lambda m: page.errors.append(m.text) if m.type == "error" else None)
        context.route(lambda url: not url.startswith(site), lambda route: route.abort())
        if change:
            data = json.loads(context.request.get(site + "data/forecast.json").body())
            change(data)
            context.route("**/data/forecast.json", lambda route: route.fulfill(json=data))
        page.goto(site)
        if wait:
            expect(page.locator("#days button").first).to_be_visible()
        return page

    yield go
    for context in contexts:
        context.close()


def names(page):
    return page.locator(".spot h3").all_text_contents()


def distances(page):
    return [float(re.sub(r"[^\d.]", "", text)) for text in page.locator(".distance").all_text_contents()]


def shoot(page, name, **options):
    if os.environ.get("SAVE_SCREENSHOTS"):
        SCREENSHOTS.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=SCREENSHOTS / f"{name}.png", **options)


def test_sharing_your_location_puts_the_closest_green_spot_first(open_page):
    page = open_page()
    shoot(page, "1-first-visit")
    before = names(page)
    page.context.grant_permissions(["geolocation"])
    page.context.set_geolocation(NEAR_CURL_CURL)
    page.get_by_role("button", name="Use my location").tap()
    expect(page.locator("#hint")).to_have_text("Closest first, in a straight line.")
    assert names(page)[:2] == ["Curl Curl", "Freshwater"]
    assert distances(page)[0] == 0.6
    assert distances(page) == sorted(distances(page))
    assert sorted(names(page)) == sorted(before), "sorting must not change which spots are green"
    card = page.locator(".spot").first
    expect(card).to_contain_text(re.compile(r"Best around \d+ [ap]m"))
    expect(card).to_contain_text(re.compile(r"\d\.\d m at \d+ s from the [NESW]+"))
    expect(card).to_contain_text(re.compile(r"\d+ km/h [NESW]+, (offshore|cross-shore|onshore)"))
    shoot(page, "2-closest-first")
    assert page.errors == []


def test_refusing_location_brings_up_the_suburb_picker(open_page):
    page = open_page()
    page.get_by_role("button", name="Use my location").tap()
    expect(page.locator("#place-note")).to_have_text("Location is turned off for this page. Choose a suburb instead.")
    expect(page.get_by_label("Closest to")).to_be_focused()
    page.get_by_label("Closest to").select_option("Wollongong")
    expect(page.locator("#hint")).to_have_text("Closest first, in a straight line.")
    assert distances(page) == sorted(distances(page))
    shoot(page, "3-suburb-picker")
    first = names(page)[0]
    page.reload()
    expect(page.get_by_label("Closest to")).to_have_value("Wollongong")
    assert names(page)[0] == first, "the suburb should be remembered"
    page.context.grant_permissions(["geolocation"])
    page.context.set_geolocation(NEAR_CURL_CURL)
    page.get_by_role("button", name="Use my location").tap()
    expect(page.get_by_label("Closest to")).to_be_hidden()
    assert names(page)[0] == "Curl Curl"
    assert page.evaluate("localStorage.getItem('suburb')") == "", "the last choice wins next time"


def test_your_location_never_leaves_the_browser(open_page, site):
    page = open_page(location=NEAR_CURL_CURL)  # permission already given, so it is used without a tap
    expect(page.locator("#hint")).to_have_text("Closest first, in a straight line.")
    for button in page.locator("#days button").all():
        button.tap()
    assert {url.removeprefix(site) for url in page.requests} <= {"", "style.css", "app.js", "icon.svg", "data/forecast.json"}
    saved = page.evaluate("JSON.stringify([{...localStorage}, {...sessionStorage}, document.cookie, location.href])")
    assert "33.7" not in saved and "151.2" not in saved, "only a chosen suburb may be saved"
    # Even a mistake in the script could not send it: the page's own policy refuses.
    sent = page.evaluate("fetch('https://example.com/?lat=-33.75').then(() => 'sent', () => 'refused')")
    assert sent == "refused"
    assert any("Content Security Policy" in text for text in page.errors)


def test_picking_a_day_changes_the_list_and_matches_its_count(open_page):
    page = open_page(location=NEAR_CURL_CURL)
    assert page.locator("#days button").count() == 10
    expect(page.locator("#days [aria-pressed=true]")).to_contain_text("Today")
    for i in range(10):
        button = page.locator("#days button").nth(i)
        button.tap()
        expect(button).to_have_attribute("aria-pressed", "true")
        assert page.locator("#days [aria-pressed=true]").count() == 1
        assert page.locator(".spot").count() == int(button.locator(".count").text_content().split()[0])
    page.locator("#days button", has_text="2 Jan").tap()
    expect(page.locator("#summary")).to_have_text("5 green spots on Sat 2 Jan")
    shoot(page, "4-another-day")


def test_a_day_with_no_green_spots_points_to_the_next_one(open_page):
    page = open_page(location=NEAR_CURL_CURL)
    page.locator("#days button", has_text="31 Dec").tap()
    expect(page.locator("#summary")).to_have_text("No green spots on Thu 31 Dec")
    expect(page.locator("#hint")).to_have_text(re.compile(r"^The best hour is \d+ [ap]m at [A-Z].+, scoring [1-5]?\d out of 100 \(sample\)\. The next green day is Saturday 2 Jan, with 5 spots\.$"))
    assert page.locator(".spot").count() == 0
    shoot(page, "5-no-green-spots")


def test_a_flat_forecast_still_names_the_best_hour_of_each_day(open_page):
    def flatten(data):
        for spot in data["spots"]:
            spot["green"] = dict.fromkeys(spot["green"], [])
        for day in data["days"]:
            day["best"].update(name="Bondi", score=57)

    page = open_page(change=flatten)
    expect(page.locator("#summary")).to_have_text("No green spots today")
    expect(page.locator("#hint")).to_have_text(re.compile(r"^The best hour is \d+ am at Bondi, scoring 57 out of 100 \(sample\)\. No later day has a green spot\.$"))
    page.locator("#days button").last.tap()
    expect(page.locator("#hint")).to_have_text(re.compile(r"^The best hour is \d+ [ap]m at Bondi, scoring 57 out of 100 \(sample\)\.$"))
    evening = open_page(change=flatten, now=NOW.replace(hour=17))
    expect(evening.locator("#summary")).to_have_text("No green spots today")
    expect(evening.locator("#hint")).to_have_text("No later day has a green spot.")


def test_hours_that_have_passed_are_not_offered(open_page):
    page = open_page(now=NOW.replace(hour=11, minute=30))
    times = page.locator(".best strong").all_text_contents()
    assert times and set(times) <= {"11 am", "12 pm", "1 pm", "2 pm", "3 pm", "4 pm", "5 pm", "6 pm", "7 pm"}
    late = open_page(now=NOW.replace(hour=21))
    expect(late.locator("#days button").first).to_contain_text("30 Dec")
    expect(late.locator("#days")).not_to_contain_text("Today")


def test_times_are_sydney_times_wherever_the_phone_thinks_it_is(open_page):
    here = open_page().locator("main").inner_text()
    abroad = open_page(timezone_id="Europe/London").locator("main").inner_text()
    assert here == abroad


def test_waking_the_phone_the_next_day_moves_on_from_yesterday(open_page):
    page = open_page()
    expect(page.locator("#days button").first).to_contain_text("29 Dec")
    page.context.clock.set_fixed_time(NOW.replace(day=30, hour=6))
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(page.locator("#days button").first).to_contain_text("30 Dec")
    expect(page.locator("#days button").first).to_contain_text("Today")
    assert page.requests.count(page.url + "data/forecast.json") == 2, "it should also look for a newer forecast"


def test_labels_make_clear_what_the_numbers_are(open_page):
    page = open_page()
    expect(page.locator("#sample")).to_be_visible()
    expect(page.locator("header")).to_contain_text("Green is a rough estimate, not Surfline's rating.")
    for card in page.locator(".spot").all():
        expect(card).to_contain_text(re.compile(r"Rough estimate: \d+ out of 100 \(sample\)"))
    assert page.get_by_text("Surfline").count() == 1, "Surfline is only named to say this is not its rating"
    real = open_page(change=lambda data: data.update(sample=False))
    expect(real.locator("#sample")).to_be_hidden()
    expect(real.locator(".estimate").first).to_have_text(re.compile(r"^Rough estimate: \d+ out of 100$"))


def test_open_meteo_and_its_data_providers_are_credited(open_page):
    page = open_page()
    expect(page.get_by_role("link", name="Weather data by Open-Meteo.com")).to_have_attribute("href", "https://open-meteo.com/")
    expect(page.get_by_role("link", name="CC BY 4.0")).to_be_visible()
    expect(page.locator("#made")).to_have_text("Updated at 5:00 am on Tue 29 Dec, Sydney time. It covers 10 days.")
    page.get_by_text("Where the data comes from").tap()
    for provider in ("Copernicus Marine Service", "Météo-France", "ECMWF", "NOAA NCEP", "Deutscher Wetterdienst"):
        expect(page.locator("footer")).to_contain_text(provider)
    page.get_by_text("How the rough estimate works").tap()
    page.locator("footer").scroll_into_view_if_needed()
    shoot(page, "6-credits", full_page=False)


def test_an_old_forecast_says_so_and_a_finished_one_shows_nothing(open_page):
    old = open_page(now=NOW.replace(day=31))
    expect(old.locator("#stale")).to_have_text("This forecast is 2 days old. The daily update may have stopped.")
    finished = open_page(now=NOW.replace(year=2027, month=2, day=1), wait=False)
    expect(finished.locator("#summary")).to_have_text("This forecast has run out")
    assert finished.locator(".spot").count() == 0


def test_a_spot_without_a_forecast_is_named(open_page):
    def lose_newport(data):
        next(s for s in data["spots"] if s["name"] == "Newport")["green"] = {}

    page = open_page(change=lose_newport)
    expect(page.locator("#gaps")).to_have_text("No forecast for this day at: Newport.")


def test_a_failed_load_can_be_retried(open_page):
    page = open_page(wait=False)
    page.context.route("**/data/forecast.json", lambda route: route.abort())
    page.reload()
    expect(page.locator("#summary")).to_have_text("The forecast didn't load")
    page.context.unroute("**/data/forecast.json")
    page.get_by_role("button", name="Try again").tap()
    expect(page.locator(".spot").first).to_be_visible()
    expect(page.get_by_role("button", name="Try again")).to_be_hidden()


@pytest.mark.parametrize("width", [320, 390, 430, 820])
def test_nothing_spills_off_the_side(open_page, width):
    page = open_page(location=NEAR_CURL_CURL, width=width)
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    small = page.evaluate("[...document.querySelectorAll('button, select')].filter(e => e.offsetParent && e.offsetHeight < 44).map(e => e.id || e.textContent)")
    assert small == [], "buttons should be big enough for a thumb"


def test_dark_mode(open_page):
    page = open_page(location=NEAR_CURL_CURL, color_scheme="dark")
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(14, 24, 29)"
    shoot(page, "7-dark-mode")
