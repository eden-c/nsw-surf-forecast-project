"""The collector, tested without Surfline.

The page these tests read is made up, so they show that saving, storing and re-reading work.
They say nothing about whether the reader understands Surfline's real page.
"""

import contextlib
import shutil
import subprocess
import threading
import time
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

import collector.__main__ as cli
from collector import browser, reader, saved
from collector.browser import Blocked, visible_browser, visit
from collector.store import NEAR, Store
from surf.openmeteo import SYDNEY, WAVES, ForecastUnavailable, sydney
from surf.sample import sample_waves, sample_wind
from surf.spots import ROOT, load_spots

ALL = load_spots()
LISTED = [s for s in ALL if s.surfline_url]
NARRABEEN = next(s for s in ALL if s.id == "narrabeen")
PAGE_ID = NARRABEEN.surfline_url.rsplit("/", 1)[-1]
MADE_UP = Path(__file__).parent / "made_up_page"
SEEN = datetime(2026, 12, 29, 7, 0, tzinfo=SYDNEY).timestamp()
SLOT = reader.Slot(int(SEEN), "FAIR", "#00a03c", "2-3ft", "12kts S")


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "private")


@pytest.fixture
def forecasts(monkeypatch):
    """Stands in for Open-Meteo and records which spots were asked for."""
    asked = []

    def download(source, spots):
        make = sample_waves if source is WAVES else sample_wind
        asked.append([s.id for s in spots])
        return make(spots, date.today())

    monkeypatch.setattr(cli, "download", download)
    return asked


@pytest.fixture
def site(monkeypatch):
    """A made-up site on this machine. The first part of the address picks how it behaves."""
    monkeypatch.setattr(browser, "SETTLE", 0)
    monkeypatch.setattr(browser, "STEP", 0)
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append((self.path, dict(self.headers)))
            kind = self.path.split("/")[1]
            if kind.isdigit():
                self.send_response(int(kind))
            elif kind == "moved":
                self.send_response(302)
                self.send_header("Location", "/sign-in")
            else:
                self.send_response(200)
            self.end_headers()
            if self.path.endswith("style.css"):
                self.wfile.write((MADE_UP / "page_files" / "style.css").read_bytes())
            elif kind == "captcha":
                self.wfile.write(b"<div id='px-captcha' style='width:300px;height:80px'></div>")
            elif kind == "robot":
                self.wfile.write(b"<h1>Please verify you are human</h1>")
            elif kind == "surf-report":
                self.wfile.write((MADE_UP / "page.html").read_bytes())

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    server.requests = requests
    server.address = f"http://127.0.0.1:{server.server_port}"
    yield server
    server.shutdown()


@pytest.fixture
def tab(chrome):
    page = chrome.new_page()
    yield page
    page.close()


@pytest.fixture
def single_file(site, tab, tmp_path):
    """The made-up page, saved the way Chrome saves a "Webpage, Single File"."""
    file = tmp_path / "Narrabeen.mhtml"
    file.write_bytes(visit(tab, f"{site.address}/surf-report/{PAGE_ID}"))
    return file


@pytest.fixture
def read(chrome):
    return lambda file, seen_at: saved.read_file(chrome, file, seen_at)


def rows(store, columns="label"):
    return [tuple(row) for row in store.db.execute(f"SELECT {columns} FROM ratings ORDER BY page_id, time")]


# --- Reading a saved page ---------------------------------------------------------------


@pytest.mark.parametrize("kind", ["single file", "complete"])
def test_the_reader_reads_a_made_up_page(kind, single_file, read):
    slots, unplaced = read(single_file if kind == "single file" else MADE_UP / "page.html", SEEN)
    assert [(f"{sydney(s.time):%d %b %H:%M}", s.label, s.colour, s.height, s.wind) for s in slots] == [
        ("29 Dec 06:00", "POOR", "#c85000", "1-2ft", "14kts NE"),
        ("29 Dec 12:00", "POOR TO FAIR", "#dcc800", "2ft", "9 kts"),
        ("30 Dec 06:00", "FAIR", "#00a03c", "0.6-0.9m", "W 12kph"),
        ("30 Dec 12:00", "FAIR TO GOOD", "#006e5a", "3-4ft+", None),
        ("01 Jan 18:00", "FAIR", None, None, None),
    ]
    assert unplaced == 2  # "Best of the week" has no time, and the flat slot shows two times


def test_reading_a_saved_page_contacts_nobody(single_file, site, read):
    assert any(path == "/tracker.png" for path, _ in site.requests)  # the live page did load it
    site.requests.clear()
    assert read(single_file, SEEN)[0]
    assert site.requests == []


def test_ratings_stay_marked_unverified_until_a_real_page_is_checked(store, monkeypatch):
    assert reader.VERIFIED is False
    page = store.add_page("browser", "manly", SEEN, None, None)
    assert cli.read_into(store, page, Path("page"), SEEN, lambda file, t: ([SLOT], 0))
    assert [p["reader_verified"] for p in store.pages()] == [0]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Today 12/29", date(2026, 12, 29)),
        ("tomorrow", date(2026, 12, 30)),
        ("Thu 12/31", date(2026, 12, 31)),
        ("Thu 31/12", date(2026, 12, 31)),
        ("Thursday 31 December", date(2026, 12, 31)),
        ("Fri, Jan 8, 2027", date(2027, 1, 8)),
        ("Friday", date(2027, 1, 8)),  # the first Friday on or after the day before it on the page
        ("Today 12/1", None),  # the page was seen on the 29th, so its save time must be wrong
        ("Mon 12/31", None),  # 31 December is a Thursday
        ("Thu 31 January", None),
        ("Fri 12/2", None),  # too far away
    ],
)
def test_dates_on_the_page(text, expected):
    assert reader.which_date(text, seen=date(2026, 12, 29), earliest=date(2027, 1, 2)) == expected


@pytest.mark.parametrize(
    "text, expected",
    [("12am", "00:00"), ("6 AM", "06:00"), ("Noon", "12:00"), ("12:30pm", "12:30"), ("11pm", "23:00"), ("18:00", "18:00")],
)
def test_times_on_the_page(text, expected):
    assert f"{reader.which_time(text):%H:%M}" == expected


# --- Opening pages ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "kind, reason",
    [
        ("403", "HTTP 403"),
        ("429", "HTTP 429"),
        ("503", "HTTP 503"),
        ("moved", "sign-in instead"),
        ("captcha", "CAPTCHA"),
        ("robot", "verify you are human"),
    ],
)
def test_any_block_is_noticed_and_not_retried(kind, reason, site, tab):
    with pytest.raises(Blocked, match=reason):
        visit(tab, f"{site.address}/{kind}/{PAGE_ID}")
    assert len([path for path, _ in site.requests if path.endswith(PAGE_ID)]) == 1


def test_a_page_that_never_opens_counts_as_a_block(tab):
    with pytest.raises(Blocked, match="did not open"):
        visit(tab, "http://127.0.0.1:9/nothing-here")


def test_requests_look_exactly_like_the_browsers_own(site, tab):
    address = f"{site.address}/surf-report/{PAGE_ID}"
    tab.goto(address)
    visit(tab, address)
    plain, ours = [headers for path, headers in site.requests if path.endswith(PAGE_ID)]
    assert ours == plain


def test_the_browser_is_visible_and_has_nothing_disguised():
    options = {}

    class Chromium:
        def launch_persistent_context(self, profile, **given):
            options.update(given, profile=profile)

    visible_browser(type("Playwright", (), {"chromium": Chromium()}))
    assert options == {"profile": ROOT / "private" / "browser-profile", "headless": False, "no_viewport": True}


# --- The collecting run -----------------------------------------------------------------


def test_pages_are_opened_one_at_a_time_with_pauses(store):
    log = []
    cli.collect(store, LISTED, None, lambda url: log.append(url) or b"", lambda file, t: ([SLOT], 0), sleep=log.append)
    first, second, third = [s.surfline_url for s in LISTED]
    assert log == [first, 30, second, 30, third]
    assert len(rows(store)) == 3


def test_a_block_ends_the_run_and_keeps_what_was_read(store):
    opened = []

    def open_page(url):
        opened.append(url)
        if len(opened) == 2:
            raise Blocked("HTTP 429")
        return b""

    with pytest.raises(Blocked):
        cli.collect(store, LISTED, None, open_page, lambda file, t: ([SLOT], 0), sleep=lambda s: None)
    assert len(opened) == 2
    assert rows(store) == [("FAIR",)]


def test_an_unreadable_page_ends_the_run_but_is_kept_for_later(store):
    opened = []
    with pytest.raises(Blocked):
        cli.collect(store, LISTED, None, lambda url: opened.append(url) or b"a page", lambda file, t: ([], 0))
    assert len(opened) == 1
    [page] = store.pages()
    assert (store.folder / page["file"]).read_bytes() == b"a page"


@pytest.fixture
def run(monkeypatch, playwright, store):
    """Run a command as you would type it, with its data in a temporary folder."""
    monkeypatch.setattr(cli, "sync_playwright", lambda: contextlib.nullcontext(playwright))
    monkeypatch.setattr(cli, "Store", lambda: store)
    monkeypatch.setattr(cli, "PAUSE", 0)

    def go(*words):
        monkeypatch.setattr("sys.argv", ["collector", *map(str, words)])
        cli.main()

    return go


def test_collect_saves_ratings_and_forecast_together(run, store, forecasts, site, tab, monkeypatch, capsys):
    window = contextlib.nullcontext(type("Window", (), {"pages": [tab]}))
    monkeypatch.setattr(cli, "visible_browser", lambda playwright: window)
    monkeypatch.setattr(cli, "visit", lambda page, url: visit(page, url.replace("https://www.surfline.com", site.address)))
    run("collect")
    assert [p["spot_id"] for p in store.pages()] == [s.id for s in LISTED]
    matched = store.db.execute(
        """SELECT COUNT(*) FROM ratings JOIN pages ON pages.id = page_id
           JOIN forecast_hours USING (forecast_id, spot_id, time) WHERE swell_wave_height IS NOT NULL"""
    )
    assert matched.fetchone()[0] > 0
    assert forecasts == [[s.id for s in LISTED]] * 2  # waves, then wind
    assert "THE PAGE READER IS UNTESTED" in capsys.readouterr().out


def test_without_a_forecast_no_browser_is_opened(run, monkeypatch):
    def no_forecast(source, spots):
        raise ForecastUnavailable("waves: HTTP 429")

    monkeypatch.setattr(cli, "download", no_forecast)
    monkeypatch.setattr(cli, "visible_browser", lambda playwright: pytest.fail("a browser was opened"))
    with pytest.raises(SystemExit, match="STOPPED. waves: HTTP 429"):
        run("collect")


def test_a_block_is_explained(run, forecasts, monkeypatch):
    def refuse(page, url):
        raise Blocked("Surfline answered with HTTP 403.")

    window = contextlib.nullcontext(type("Window", (), {"pages": [None]}))
    monkeypatch.setattr(cli, "visible_browser", lambda playwright: window)
    monkeypatch.setattr(cli, "visit", refuse)
    with pytest.raises(SystemExit, match=r"STOPPED, and no more pages were opened\. Surfline answered with HTTP 403"):
        run("collect")


# --- Pages saved by hand ----------------------------------------------------------------


def test_import_works_out_the_spot_and_time_and_adds_a_forecast(run, store, forecasts, single_file):
    run("import", single_file)
    [page] = store.pages()
    assert page["spot_id"] == "narrabeen"
    assert abs(page["seen_at"] - time.time()) < 60
    assert page["forecast_id"]
    assert len(rows(store)) == 5


def test_importing_twice_changes_nothing(run, store, forecasts, single_file, capsys):
    run("import", single_file)
    run("import", single_file)
    assert len(store.pages()) == 1
    assert "Already imported" in capsys.readouterr().out


def test_a_forecast_from_the_same_day_is_reused(store, forecasts, read):
    now = time.time()
    for saved_at in (now - 3600, now):
        cli.import_pages(store, [MADE_UP / "page.html"], ALL, read, saved_at=saved_at)
    assert len(store.pages()) == 2
    assert len({p["forecast_id"] for p in store.pages()}) == 1
    assert len(forecasts) == 2  # one lot of waves and wind


def test_an_old_page_gets_no_forecast_because_todays_would_be_wrong(run, store, forecasts, capsys):
    run("import", MADE_UP / "page.html", "--saved-at", "2026-12-01 07:15")
    [page] = store.pages()
    assert (page["forecast_id"], forecasts) == (None, [])
    assert f"{sydney(page['seen_at']):%Y-%m-%d %H:%M}" == "2026-12-01 07:15"
    assert "training can't use this page" in capsys.readouterr().out


def test_a_complete_save_keeps_its_colours_in_the_copy(run, store, forecasts, tmp_path, read):
    shutil.copytree(MADE_UP, tmp_path / "downloads")
    run("import", tmp_path / "downloads" / "page.html")
    shutil.rmtree(tmp_path / "downloads")
    [page] = store.pages()
    slots, _ = read(store.folder / page["file"], SEEN)
    assert slots[0].colour == "#c85000"


def test_a_page_for_an_unknown_spot_needs_naming(run, store, forecasts, tmp_path):
    file = tmp_path / "mystery.html"
    file.write_text((MADE_UP / "page.html").read_text().replace(PAGE_ID, "0123456789abcdef01234567"))
    with pytest.raises(SystemExit, match="can't tell which spot"):
        run("import", file)
    run("import", file, "--spot", "bondi")
    assert [p["spot_id"] for p in store.pages()] == ["bondi"]


def test_other_files_are_refused(run, tmp_path):
    (tmp_path / "page.webarchive").write_text("Safari's own format")
    with pytest.raises(SystemExit, match="not a saved page"):
        run("import", tmp_path / "page.webarchive")


def test_reread_replaces_ratings_but_never_loses_them(run, store, forecasts, single_file, monkeypatch):
    run("import", single_file)
    before = rows(store)

    monkeypatch.setattr(saved, "read_file", lambda *_: ([], 0))
    run("reread")
    assert rows(store) == before

    monkeypatch.setattr(saved, "read_file", lambda *_: ([SLOT], 0))
    monkeypatch.setattr(reader, "VERIFIED", True)
    run("reread")
    assert rows(store) == [("FAIR",)]
    assert [p["reader_verified"] for p in store.pages()] == [1]


# --- Storage ----------------------------------------------------------------------------


def test_only_a_forecast_from_about_the_same_time_is_paired(store, forecasts):
    forecast = cli.save_forecast(store, [NARRABEEN])
    now = time.time()
    assert store.forecast_near("narrabeen", now - NEAR + 60) == forecast
    assert store.forecast_near("narrabeen", now - NEAR - 60) is None
    assert store.forecast_near("bondi", now) is None


@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="not a git checkout")
def test_git_ignores_everything_private():
    for path in ("private/surf.db", "private/browser-profile/Default/Cookies", "private/pages/x/page.mhtml"):
        assert subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT).returncode == 0, path
