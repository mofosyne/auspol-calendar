"""Co-browsing: read pages that turn plain requests away, using a real Chromium window.

Some sites answer `requests` with a 403 or a "checking your browser" page. A visible
Chromium window with a saved profile looks like an ordinary visitor, and if a site
still shows a check (a CAPTCHA, "verify you are human"), the script waits while you
click through it in that window, then carries on. Your session is remembered in
.browser-profile/ so the next run is usually quiet.

This only runs on your own computer: `python update.py --browser`. It is never used by
the weekly GitHub Actions run, which has no screen and no one to click.
Needs `pip install playwright` and a Chromium or Chrome (a system one is used if found;
otherwise run `playwright install chromium`).
"""
import os
import re
import shutil
import time
from pathlib import Path
from urllib.parse import urlparse

from bs4 import BeautifulSoup

PROFILE = Path(__file__).parent / ".browser-profile"
# Titles and short pages that mean "you are being checked", not "here is the page".
CHALLENGE = re.compile(
    r"just a moment|attention required|verify (?:you are|that you are) (?:a )?human|are you a robot|"
    r"access denied|security check|checking your browser|captcha|request blocked", re.I)
SHORT_PAGE = 300  # a page with less visible text than this, after an error status, is a refusal


def looks_blocked(status, title, body):
    """True if a page is a refusal or a bot check rather than the real page."""
    if CHALLENGE.search(title or "") and len(body or "") < 2000:
        return True
    if status and status >= 400 and len((body or "").strip()) < SHORT_PAGE:
        return True
    return False


def find_executable():
    """A Chromium or Chrome on this computer (BROWSER_PATH overrides), or None for Playwright's own."""
    for name in (os.environ.get("BROWSER_PATH"), "chromium", "chromium-browser", "google-chrome",
                 "google-chrome-stable", "chrome"):
        found = name and shutil.which(name)
        if found:
            return found
    return None


class Browser:
    """Context manager. `with Browser() as b: b.get(url)` returns a parsed page, like update.get."""

    def __init__(self, profile=PROFILE, headless=False, patience=180, delay=2, launch=None):
        self.profile, self.headless, self.patience, self.delay = Path(profile), headless, patience, delay
        self._launch = launch  # tests replace this; it returns a Playwright-like page
        self._playwright = self._context = self.page = None
        self._last = 0.0
        self.refused = {}  # {site: page} whose check did not clear: not asked again this run

    def __enter__(self):
        if self._launch:
            self.page = self._launch()
            return self
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as error:
            raise RuntimeError("--browser needs Playwright: pip install playwright") from error
        self.profile.mkdir(exist_ok=True)
        self._playwright = sync_playwright().start()
        self._context = self._playwright.chromium.launch_persistent_context(
            str(self.profile), executable_path=find_executable(), headless=self.headless,
            locale="en-AU", timezone_id="Australia/Melbourne", viewport={"width": 1280, "height": 900})
        self.page = self._context.pages[0] if self._context.pages else self._context.new_page()
        return self

    def __exit__(self, *exc):
        if self._context:
            self._context.close()
        if self._playwright:
            self._playwright.stop()

    def get(self, url):
        site = (urlparse(url).hostname or "").lower()
        if site in self.refused:
            raise RuntimeError(f"{url}: still blocked (its check did not clear earlier in this run)")
        wait = self.delay - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)  # be polite
        try:
            response = self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
        except Exception as error:
            if "interrupted by another navigation" not in str(error):
                self._fresh_page()  # a failed load can leave the tab stuck for every page after it
                raise
            response = None  # the site redirected itself (often a bot check); read where it landed
        self._settle()
        status = response.status if response else 0
        if self._blocked(status):
            if self.headless:
                raise RuntimeError(f"{url} is checking for a human; run without --headless to click through it")
            print(f"  {url} wants a human check. Please get past it in the browser window "
                  f"(waiting up to {self.patience}s)...")
            deadline = time.monotonic() + self.patience
            while self._blocked(status):
                if time.monotonic() > deadline:
                    self.refused[site] = url
                    raise RuntimeError(f"{url}: still blocked after {self.patience}s")
                time.sleep(2)
            self._settle()
        self._last = time.monotonic()
        return BeautifulSoup(self.page.content(), "html.parser")

    def _fresh_page(self):
        if not self._context:
            return
        old, self.page = self.page, self._context.new_page()
        try:
            old.close()
        except Exception:
            pass

    def _settle(self):
        try:  # let scripts that draw the event list finish
            self.page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:  # some sites never go quiet; what is drawn by now is what we read
            pass

    def _blocked(self, status):
        try:
            body = self.page.inner_text("body")
        except Exception:  # mid-navigation while the visitor clicks through a check
            return True
        return looks_blocked(status, self.page.title(), body)
