"""Hand-over reading: you visit the sites that refuse our browser window, then this reads what you have open.

    python handover.py open    starts an ordinary browser window with a list of the blocked events pages
    python handover.py read    prints the text of the listed pages that are open in that window

You open each page and answer any check yourself. `read` never opens, reloads, clicks or closes anything: it
only looks at tabs already showing one of our events pages, and reports a tab that still shows a check as not
read. Nothing disguises the browser. If a site still refuses you, leave it "check by hand".

The window has its own profile, kept outside this folder. Don't log in to anything in it, and close it when you
are done: while it is open, other programs on this computer can control it through its debugging port.
"""
import os
import re
import subprocess
import sys
from html import escape
from pathlib import Path
from urllib.parse import urlparse

import recfile
from browser import find_executable, looks_blocked
from parties import PARTIES

ROOT = Path(__file__).parent
PORT = 9222
PROFILE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "auspol-calendar-handover"
LONGEST = 4000  # characters of a page's text to print


def host(url):
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def blocked_pages(browser_rows, watched_rows, parties=PARTIES):
    """{party id: events page} for the groups whose page was last seen blocked."""
    ids = [r["party"] for r in browser_rows if r["result"] == "blocked"]
    tried = {r["party"] for r in browser_rows}
    ids += [r["party"] for r in watched_rows if r["status"] == "blocked by a bot check" and r["party"] not in tried]
    return {i: parties[i]["events_url"] for i in ids if i in parties and parties[i]["events_url"]}


def list_page(pages, parties=PARTIES):
    items = "".join(f'<li><a href="{escape(url)}" target="_blank" rel="noopener">{escape(parties[pid]["name"])}</a> '
                    f"<small>{escape(url)}</small></li>" for pid, url in pages.items())
    return (f'<!DOCTYPE html><meta charset="utf-8"><title>Events pages to open</title>'
            f'<body style="font:1.1rem/1.6 system-ui;max-width:45rem;margin:2rem auto"><h1>Events pages to open</h1>'
            f"<p>Open each one and answer its check if it shows one. Leave the tabs open, then run "
            f"<code>python handover.py read</code>. If a site won't let you through, skip it.</p><ol>{items}</ol>")


def read_tabs(tabs, pages):
    """[(party id, url, text or None)] for open tabs on a listed site; None means it still shows a check."""
    sites = {host(url): pid for pid, url in pages.items()}
    found = []
    for tab in tabs:
        pid = sites.get(host(tab.url))
        if not pid:
            continue  # not one of ours: never looked at
        try:
            text, title = tab.inner_text("body"), tab.title()
        except Exception:
            text, title = "", ""
        refused = (not text.strip() or looks_blocked(0, title, text) or "performing security verification" in text.lower()
                   or (len(text) < 600 and re.search(r"\b(403|forbidden)\b", title, re.I)))
        found.append((pid, tab.url, None if refused else text))
    return found


def load_pages():
    return blocked_pages(recfile.read(ROOT / "browser.rec"), recfile.read(ROOT / "watched.rec"))


def open_window(pages):
    program = find_executable()
    if not program:
        sys.exit("No Chromium or Chrome found. Set BROWSER_PATH to one.")
    PROFILE.mkdir(parents=True, exist_ok=True)
    start = PROFILE / "pages-to-open.html"
    start.write_text(list_page(pages), encoding="utf-8")
    subprocess.Popen([program, f"--remote-debugging-port={PORT}", f"--user-data-dir={PROFILE}", "--no-first-run",
                      start.as_uri()], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    print(f"Opened a window listing {len(pages)} pages. Open them there, then run: python handover.py read")


def read_window(pages):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        try:
            window = p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
        except Exception:
            sys.exit("Can't find the window. Start it with: python handover.py open")
        found = read_tabs([tab for context in window.contexts for tab in context.pages], pages)
    for pid, url, text in found:
        print(f"\n=== {PARTIES[pid]['name']} ({pid})\n{url}")
        print("Showing a check or a refusal, not read." if text is None else text[:LONGEST])
    missing = [PARTIES[pid]["name"] for pid in pages if pid not in {f[0] for f in found}]
    if missing:
        print(f"\nNot open: {', '.join(missing)}")
    print("\nAdd public events to manual.rec by hand, then close the window.")


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) == 2 else ""
    if command not in ("open", "read"):
        sys.exit(__doc__)
    (open_window if command == "open" else read_window)(load_pages())
