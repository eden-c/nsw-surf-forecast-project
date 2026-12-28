"""Opens Surfline pages in a visible browser window, using your own saved login.

It behaves like the plain automated browser it is: nothing is disguised, and no CAPTCHA is
ever answered. At the first sign of a block it raises Blocked, and the run ends there.
"""

from playwright.sync_api import BrowserContext, Error, Page, Playwright, Response

from collector.store import PRIVATE

PROFILE = PRIVATE / "browser-profile"
SETTLE = 10  # seconds for a page to fill itself in
STEP = 0.5  # seconds between scrolls, so that parts further down load too

BLOCK_WORDS = (
    "access denied",
    "are you a robot",
    "checking your browser",
    "pardon our interruption",
    "request blocked",
    "too many requests",
    "unusual traffic",
    "verify you are human",
)
CHALLENGES = (
    'iframe[src*="hcaptcha.com"], iframe[src*="challenges.cloudflare.com"], iframe[src*="captcha-delivery.com"], '
    'iframe[src*="recaptcha"][src*="bframe"], #px-captcha'
)


class Blocked(RuntimeError):
    """Surfline doesn't want this browser there, or the page can't be used. Never retried."""


def visible_browser(playwright: Playwright) -> BrowserContext:
    """A normal window whose cookies are kept in the private folder between runs."""
    return playwright.chromium.launch_persistent_context(PROFILE, headless=False, no_viewport=True)


def visit(page: Page, url: str) -> bytes:
    """Open one page, let it load, and return a copy of it as a single .mhtml file."""
    try:
        response = page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        _stop_if_blocked(page, response, url)
        page.wait_for_timeout(SETTLE * 1000)
        for _ in range(60):
            at_the_end = page.evaluate(
                "() => { scrollBy(0, innerHeight); return scrollY + innerHeight + 2 >= document.body.scrollHeight }"
            )
            page.wait_for_timeout(STEP * 1000)
            if at_the_end:
                break
        _stop_if_blocked(page, response, url)
        session = page.context.new_cdp_session(page)
        return session.send("Page.captureSnapshot", {"format": "mhtml"})["data"].encode()
    except Error as error:
        raise Blocked(f"The page did not open: {error.message.splitlines()[0]}") from error


def _stop_if_blocked(page: Page, response: Response | None, url: str) -> None:
    if response and response.status >= 400:
        raise Blocked(f"Surfline answered with HTTP {response.status}.")
    if url.rsplit("/", 1)[-1] not in page.url:
        raise Blocked(f"Surfline sent the browser to {page.url} instead. You may need to log in again.")
    if any(challenge.is_visible() for challenge in page.locator(CHALLENGES).all()):
        raise Blocked("Surfline is showing a CAPTCHA.")
    text = page.locator("body").inner_text().lower()
    for words in BLOCK_WORDS:
        if words in text:
            raise Blocked(f'The page says "{words}".')
