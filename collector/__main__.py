import argparse
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from collector import reader, saved
from collector.browser import Blocked, visible_browser, visit
from collector.store import NEAR, Store
from surf.openmeteo import WAVES, WIND, ForecastUnavailable, download, sydney, tidy
from surf.spots import Spot, load_spots

PAUSE = 30  # seconds between pages


def save_forecast(store: Store, spots: list[Spot]) -> int:
    """Fetch the Open-Meteo forecast for these spots and store it. Returns its id."""
    hours = tidy(spots, download(WAVES, spots), download(WIND, spots))
    print(f"Saved the Open-Meteo forecast for {', '.join(s.name for s in spots)}.")
    return store.add_forecast(time.time(), hours)


def collect(store: Store, spots: list[Spot], forecast_id: int, open_page, read, sleep=time.sleep) -> None:
    """Open, save and read one page at a time. Any problem ends the run there and then."""
    for number, spot in enumerate(spots):
        if number:
            print(f"Waiting {PAUSE} seconds.")
            sleep(PAUSE)
        print(f"Opening {spot.name}.")
        seen_at = time.time()
        copy = open_page(spot.surfline_url)
        file = page_folder(store, spot, seen_at) / "page.mhtml"
        file.parent.mkdir(parents=True)
        file.write_bytes(copy)
        page_id = store.add_page("browser", spot.id, seen_at, file, forecast_id)
        if not read_into(store, page_id, file, seen_at, read):
            raise Blocked(
                "The page may be asking for something, such as a login or a CAPTCHA, or the page reader needs fixing."
            )


def import_pages(store: Store, files: list[Path], spots: list[Spot], read, spot=None, saved_at=None) -> None:
    """Read pages saved by hand. Each is paired with a forecast from about the time it was saved."""
    for file in files:
        if not file.is_file() or file.suffix.lower() not in saved.KINDS:
            raise saved.NotUsable(f"{file} is not a saved page. Its name should end in {', '.join(saved.KINDS)}.")
        page_spot = spot or saved.which_spot(file, spots)
        seen_at = saved_at or saved.when_saved(file)
        print(f"{file.name}: {page_spot.name}, saved {sydney(seen_at):%a %d %b %Y at %H:%M} Sydney time.")
        if store.has_page(page_spot.id, seen_at):
            print("  Already imported.")
            continue
        forecast_id = store.forecast_near(page_spot.id, seen_at)
        if forecast_id is None and abs(time.time() - seen_at) <= NEAR:
            forecast_id = save_forecast(store, [page_spot])
        if forecast_id is None:
            print("  There is no forecast from that time, so training can't use this page.")
            print(f"  Import pages within {NEAR // 3600} hours of saving them.")
        copy = saved.keep_copy(file, page_folder(store, page_spot, seen_at))
        page_id = store.add_page("import", page_spot.id, seen_at, copy, forecast_id)
        read_into(store, page_id, copy, seen_at, read)


def reread(store: Store, read) -> None:
    """Read every saved page again. Where nothing can be read now, the earlier ratings stay."""
    for page in store.pages():
        if page["file"]:
            print(page["file"])
            read_into(store, page["id"], store.folder / page["file"], page["seen_at"], read)


def read_into(store: Store, page_id: int, file: Path, seen_at: float, read) -> bool:
    """Read one saved page into the database and say what was found."""
    slots, unplaced = read(file, seen_at)
    if unplaced:
        print(f"  Left out {unplaced} ratings that had no clear date and time.")
    if not slots:
        print(f"  No ratings could be read. The page is kept in {file}, ready for `reread` once the reader is fixed.")
        return False
    store.set_ratings(page_id, slots, reader.VERIFIED)
    print(f"  Read {len(slots)} ratings over {len({sydney(s.time).date() for s in slots})} days.")
    if not reader.VERIFIED:
        print("  THE PAGE READER IS UNTESTED. Compare this with the page:")
        for s in slots:
            when = f"{sydney(s.time):%a %d %b %H:%M}"
            print(f"    {when}  {s.label:<13} {s.colour or '-':<8} {s.height or '-':<10} {s.wind or '-'}")
    return True


def page_folder(store: Store, spot: Spot, seen_at: float) -> Path:
    return store.folder / "pages" / f"{sydney(seen_at):%Y-%m-%d-%H%M%S}-{spot.id}"


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m collector",
        description="Collect Surfline ratings on your own laptop.",
        epilog="Surfline's terms are reported to ban automated access. Read them before you use collect. "
        "Saving pages by hand and using import needs no automation.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("login", help="open the browser so you can log in to Surfline yourself")
    commands.add_parser("collect", help="save the forecast, then open and save each spot's page, one at a time")
    importer = commands.add_parser("import", help="read pages you saved by hand")
    importer.add_argument("files", nargs="+", type=lambda name: Path(name).expanduser())
    importer.add_argument("--spot", help="the spot's id in spots.yaml, if the page doesn't say which it is")
    importer.add_argument("--saved-at", type=saved.sydney_time, help='Sydney time, such as "2026-12-30 07:15"')
    commands.add_parser("reread", help="read every saved page again, after fixing the reader")
    args = parser.parse_args()

    spots = load_spots()
    chosen = next((s for s in spots if s.id == getattr(args, "spot", None)), None)
    if getattr(args, "spot", None) and not chosen:
        parser.error(f"no spot in spots.yaml has the id {args.spot}")

    with sync_playwright() as playwright:
        if args.command == "login":
            with visible_browser(playwright) as window:
                window.pages[0].goto("https://www.surfline.com/")
                input("Log in to Surfline in the browser window. When you're done, come back here and press Enter. ")
            return

        store = Store()
        offline = playwright.chromium.launch()

        def read(file, seen_at):
            return saved.read_file(offline, file, seen_at)

        try:
            if args.command == "collect":
                listed = [s for s in spots if s.surfline_url]
                forecast_id = save_forecast(store, listed)
                with visible_browser(playwright) as window:
                    collect(store, listed, forecast_id, lambda url: visit(window.pages[0], url), read)
            elif args.command == "import":
                import_pages(store, args.files, spots, read, chosen, args.saved_at)
            else:
                reread(store, read)
        except Blocked as problem:
            raise SystemExit(
                f"STOPPED, and no more pages were opened. {problem}\n"
                "Look at the page yourself before running this again. If Surfline is blocking it, don't keep "
                "trying: save pages by hand and use `python -m collector import`."
            ) from problem
        except (ForecastUnavailable, saved.NotUsable) as problem:
            raise SystemExit(f"STOPPED. {problem}") from problem
        print(f"Ratings collected on {len(store.collection_dates())} dates so far.")


if __name__ == "__main__":
    main()
