"""Run by hand: official sources + manual.rec -> events.rec -> docs/ (page, calendar feeds, CSV and JSON)."""
import csv
import json
import re
import sys
import time
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

import recfile
import groups
import poster
import site_builder
import tables
from parties import DEFAULT_LEANS, LEANS, PARTIES
from sources import COUNCIL_MEETINGS, SOURCES, STATES, NeedsBrowser, behind_wall, needs_browser, needs_local, on_github

ROOT = Path(__file__).parent
MELBOURNE = ZoneInfo("Australia/Melbourne")
FIELDS = tables.fields("events.rec")
MANUAL_FIELDS = tables.fields("manual.rec")


def get(url, raw=False):
    time.sleep(1)  # be polite
    response = requests.get(
        url, timeout=30, headers={"User-Agent": "auspol-calendar/1.0 (personal events calendar; https://github.com/mofosyne/auspol-calendar; site admins: https://mofosyne.github.io/auspol-calendar/for-site-admins.html)"}
    )
    response.raise_for_status()
    return response.content if raw else BeautifulSoup(response.content, "html.parser")


def routed(plain, browser=None):
    """get(url) for the sources: plain requests, except sites that need a real browser window.
    Without one (the weekly GitHub run), those raise NeedsBrowser and are skipped, not failed."""
    def get(url, raw=False):
        if needs_local(url) and on_github():
            raise NeedsBrowser(url)  # these sites turn GitHub's servers away; skipped, old events kept
        if not needs_browser(url):
            return plain(url, raw=True) if raw else plain(url)
        if browser is None:
            raise NeedsBrowser(url)
        return browser.get(url)
    return get


def nominatim(place):
    """Suburb centre ('Fitzroy, Victoria') from OpenStreetMap's Nominatim, or None.
    One request a second, results cached in localities.rec."""
    time.sleep(1)
    response = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": f"{place}, Australia", "format": "jsonv2", "limit": 1, "countrycodes": "au"},
        timeout=30,
        headers={"User-Agent": "auspol-calendar (https://github.com/mofosyne/auspol-calendar)"},
    )
    response.raise_for_status()
    found = response.json()
    return (round(float(found[0]["lat"]), 4), round(float(found[0]["lon"]), 4)) if found else None


def nominatim_state(place):
    """The state code for a suburb name that a page gave without one ('Bondi' -> 'NSW'), or None.
    Only when every match in Australia agrees: 'Richmond' is in five states, so it stays blank."""
    time.sleep(1)
    response = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": f"{place}, Australia", "format": "jsonv2", "limit": 10, "countrycodes": "au", "addressdetails": 1},
        timeout=30,
        headers={"User-Agent": "auspol-calendar (https://github.com/mofosyne/auspol-calendar)"},
    )
    response.raise_for_status()
    codes = {code for hit in response.json() for code, name in STATES.items() if hit.get("address", {}).get("state") == name}
    return codes.pop() if len(codes) == 1 else None


def fill_places(rows, path):
    """Places typed into event_places.rec, for events whose listing gives no suburb but whose own page does.
    A place the listing gives always wins, so an entry is harmless once the source catches up."""
    known = {r["uid"]: r for r in read_table(path)}
    for r in rows:
        if not r["place"] and r["uid"] in known:
            r["place"], r["state"] = known[r["uid"]]["place"], known[r["uid"]]["state"]


def fill_states(rows, path, lookup):
    """Give an event whose page named a suburb but no state the suburb's state, from suburb_states.rec
    (place, state). New suburbs are looked up once and kept: a blank state means ambiguous or unknown, so
    it isn't looked up again (fix by hand). Events with a state, or no suburb, are left alone."""
    known = {r["place"]: r["state"] for r in read_table(path)}
    for place in sorted({r["place"] for r in rows if r["place"] and not r["state"]} - set(known)):
        try:
            known[place] = lookup(place) or ""
        except Exception as error:  # try again next run
            print(f"State: could not look up {place} ({error})")
            continue
        print(f"State: {place} -> {known[place] or 'not sure'}")
    for r in rows:
        if r["place"] and not r["state"] and known.get(r["place"]):
            r["state"] = known[r["place"]]
    tables.write(path, [{"place": p, "state": s} for p, s in sorted(known.items())])


def locate(rows, path, lookup):
    """Add any new suburbs to localities.rec (place, lat, lon). Not-found places get blank
    coordinates so they aren't looked up again; fix them by hand."""
    known = {r["place"]: r for r in read_table(path)}
    wanted = {site_builder.place_key(r["place"], r["state"]) for r in rows if r["state"] in STATES}
    for place in sorted(wanted - set(known) - {""}):
        name, _, state = place.rpartition(", ")
        name = name.split("/")[-1].strip()  # "Naarm / Melbourne": look up the English name
        try:
            spot = lookup(f"{name}, {STATES[state.upper()]}")
        except Exception as error:  # try again next run
            print(f"Map: could not look up {place} ({error})")
            continue
        known[place] = {"place": place, "lat": spot[0] if spot else "", "lon": spot[1] if spot else ""}
        print(f"Map: {place} -> {spot}")
    tables.write(path, sorted(known.values(), key=lambda r: r["place"]))


def read_table(path):
    """Records of a recfile as dicts with every field of its header ("" when left out); [] if no file."""
    return recfile.read(path)


def write_csv(path, rows, fields=FIELDS):
    """Only for the downloadable export, docs/events.csv: the project keeps its data in recfiles."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fields, lineterminator="\n", restval="")
        writer.writeheader()
        writer.writerows(rows)


def read_patterns(path):
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]
    return [re.compile(line, re.I) for line in lines if line and not line.startswith("#")]


def check(row):
    if row["party"] not in PARTIES:
        raise ValueError(f"party must be an id from parties.rec: {row}")
    if row.get("importance", "") not in {"key", "regular", "groundwork", ""}:
        raise ValueError(f"importance must be key, regular, groundwork or blank: {row}")
    if row.get("state", "") not in {*STATES, "online", ""}:
        raise ValueError(f"state must be one of {', '.join(STATES)}, online, or blank: {row}")
    if not row["title"] or not re.match(r"https?://", row["url"]):
        raise ValueError(f"needs a title and an http(s) link: {row}")
    for key in ("start", "end"):
        if row[key] or key == "start":
            datetime.fromisoformat(row[key])
            if len(row[key]) not in (10, 16):
                raise ValueError(f"use 2027-01-20 or 2027-01-20T18:30: {row}")
    return row


def read_events(path):
    return recfile.read(path)


def manual_rows(path, previous=(), today=None):
    """Rows typed into manual.rec. first_seen/last_seen carry over from `previous` (events.rec);
    with `today` they are stamped, without it (a build-only run) they are left as they were."""
    before = {r["uid"]: r for r in previous}
    rows = []
    for i, row in enumerate(recfile.read(path), 1):
        uid = f"manual-{row['start'][:10]}-{i}"
        seen = before.get(uid, {})
        rows.append(check({
            **row, "state": row.get("state") or "VIC", "source": "manual",
            "lean": PARTIES.get(row["party"], {}).get("lean", ""), "uid": uid,
            "first_seen": seen.get("first_seen") or today or "",
            "last_seen": today or seen.get("last_seen", ""),
        }))
    return rows


def last_seen_after(before, today):
    """When we last saw an event. Moved on at most once a week, so a daily run doesn't rewrite
    every event in events.rec each time (the git history stays readable)."""
    if before and (today - date.fromisoformat(before)).days < 7:
        return before
    return today.isoformat()


def collect(get, today, previous, sources, status=()):
    """Return (rows, problems, status). A failed source keeps the events it had last time."""
    rows, problems = {}, {}
    last_ok = {s["source"]: s["last_ok"] for s in status}
    for key, (name, party, fetch) in sources.items():
        # The lean comes from parties.rec, so changing it there relabels old rows too.
        tags = {"party": party, "lean": PARTIES[party]["lean"]}
        # Rows from before the calendar went Australia-wide have no state; they were all Victorian.
        old = {r["uid"]: {"state": "VIC", **{k: v for k, v in r.items() if v or k != "state"}, **tags}
               for r in previous if r["source"] == key}
        past = {uid: r for uid, r in old.items() if r["start"][:10] < today.isoformat()}
        try:
            found = [check({"source": key, **tags, **e}) for e in fetch(get, today)]
            for r in found:  # when we first saw each event, and that we saw it again this run
                r["first_seen"] = old.get(r["uid"], {}).get("first_seen") or today.isoformat()
                r["last_seen"] = last_seen_after(old.get(r["uid"], {}).get("last_seen", ""), today)
            if not found and not getattr(fetch, "may_be_empty", False):
                raise ValueError("no events found: page empty, or its layout changed")
            print(f"{name}: {len(found)} events")
            rows |= past | {r["uid"]: r for r in found}
            last_ok[key] = today.isoformat()
        except NeedsBrowser:
            print(f"{name}: skipped, needs --browser (keeping old events)")
            rows |= old
        except Exception as error:  # one broken site must not stop the others
            print(f"{name}: FAILED, keeping old events ({error})")
            problems[key] = str(error)
            rows |= old
    status = [{"source": k, "last_ok": last_ok.get(k, ""), "error": problems.get(k, "")} for k in sources]
    return list(rows.values()), problems, status


def drop_repeats(rows):
    """Two groups often list the same event. Rows with the same title, day and state from different
    sources become one: the one with a start time, else the first."""
    kept = {}
    for r in rows:
        key = (" ".join(re.findall(r"\w+", r["title"].lower())), r["start"][:10], r["state"],
               r["source"] if r["source"] in COUNCIL_MEETINGS else "")
        same = kept.setdefault(key, [r])
        if same[0] is r:
            continue
        if any(o["source"] == r["source"] for o in same):
            same.append(r)
        elif len(same) == 1 and len(r["start"]) > len(same[0]["start"]):
            same[0] = r
    return [r for same in kept.values() for r in same]


BLOCKED = "blocked by a bot check"


def browser_check(browser, url):
    """Does a real browser window get this page? "works", "blocked" (a bot check or block that did
    not clear: a person might pass it, we never try to) or "error" (certificate, timeout, ...).
    The window is a normal visible one: nothing here hides that it is automated."""
    try:
        browser.get(url)
        return "works"
    except RuntimeError as error:
        return "blocked" if "blocked" in str(error) or "checking for a human" in str(error) else "error"
    except Exception:
        return "error"


def check_in_browser(browser, parties, watched, today, previous):
    """{party: {result, date}}: tries the pages plain requests could not get (blocked, or listed as
    browser-only). Results of pages not tried this time are kept."""
    results = {pid: dict(r) for pid, r in previous.items()}
    for pid, p in parties.items():
        url = p["events_url"]
        if url and not behind_wall(url) and (watched.get(pid) in (BLOCKED, "could not be checked") or needs_browser(url)):
            results[pid] = {"result": browser_check(browser, url), "date": today.isoformat()}
    return results


def check_watched(get, parties, sources, previous=None):
    """Return {party id: status} for events pages that have no reader yet.
    A page that needs --browser keeps its status from the last run that had one."""
    read = {party for _, party, _ in sources.values()}
    results = {}
    for pid, p in parties.items():
        name, url, empty_text = p["name"], p["events_url"], p["empty_text"]
        if not url or pid in read:
            continue
        status = "check by hand"
        if behind_wall(url):
            results[pid] = "behind a login"  # linked, never requested
            continue
        try:
            page = " ".join(get(url).get_text(" ").split())  # also tells us whether the page loads at all
            if empty_text:
                status = "no events listed" if empty_text in page else "page has changed, may list events"
        except NeedsBrowser:
            status = (previous or {}).get(pid, "check by hand")
        except requests.HTTPError as error:
            code = error.response.status_code if error.response is not None else 0
            print(f"{name}: could not check ({error})")
            if code in (401, 403, 429, 503):
                # A bot check or block. We note it and leave it alone: we never get around one. But GitHub's
                # servers are turned away by sites that load fine from the maintainer's computer, so a block
                # seen only there must not overwrite what a local run found.
                status = (previous or {}).get(pid, BLOCKED) if on_github() else BLOCKED
            else:
                status = "could not be checked" if empty_text else status
        except Exception as error:  # reported, and the link is still shown
            print(f"{name}: could not check ({error})")
            status = "could not be checked" if empty_text else status
        results[pid] = status
    return results


def main():
    now = datetime.now(MELBOURNE)
    # (Until the first full run has saved watched.rec, a build-only run collects instead.)
    if "--build-only" in sys.argv and (ROOT / "watched.rec").exists():
        # Rebuild the page from the events already collected, with no requests to any
        # site: for changes to the page's code or data between the weekly collections.
        rows = [{"state": "VIC", **r, "lean": PARTIES[r["party"]]["lean"]}
                for r in read_events(ROOT / "events.rec") if r["source"] != "manual"]
        watched = {r["party"]: r["status"] for r in read_table(ROOT / "watched.rec")}
        previous = read_events(ROOT / "events.rec")
        fill_places(rows, ROOT / "event_places.rec")
        publish(rows + manual_rows(ROOT / "manual.rec", previous), read_table(ROOT / "status.rec"), watched, now)
        return
    # --browser: read the sites that refuse plain requests through a real Chromium window.
    # It opens a window you can click in if a site shows a "verify you are human" check.
    browser = None
    if "--browser" in sys.argv:
        from browser import Browser
        browser = Browser(headless="--headless" in sys.argv).__enter__()
    try:
        fetch = routed(get, browser)
        rows, problems, status = collect(
            fetch, now.date(), read_events(ROOT / "events.rec"), SOURCES, read_table(ROOT / "status.rec")
        )
        tables.write(ROOT / "status.rec", status)

        hide = read_patterns(ROOT / "hide.txt")
        kept = [r for r in rows if not any(p.search(r["title"]) for p in hide)]
        print(f"Hidden by hide.txt: {len(rows) - len(kept)}")

        before = {r["party"]: r["status"] for r in read_table(ROOT / "watched.rec")}
        # --events-only (the daily run): read the sources that have readers, and leave the pages that
        # are only watched for changes to the weekly run, keeping the status they had.
        watched = before if "--events-only" in sys.argv else check_watched(fetch, PARTIES, SOURCES, before)
        if browser and "--events-only" not in sys.argv:
            seen = {r["party"]: r for r in read_table(ROOT / "browser.rec")} if (ROOT / "browser.rec").exists() else {}
            tried = check_in_browser(browser, PARTIES, watched, now.date(), seen)
            tables.write(ROOT / "browser.rec", [{"party": k, **v} for k, v in tried.items()])
    finally:
        if browser:
            browser.__exit__(None, None, None)
            if browser.refused:
                print(f"Checks that did not clear: {', '.join(browser.refused)}. To visit them yourself: python handover.py open")
    tables.write(ROOT / "watched.rec", [{"party": k, "status": v} for k, v in watched.items()])
    fill_places(kept, ROOT / "event_places.rec")
    fill_states(kept, ROOT / "suburb_states.rec", nominatim_state)
    manual = manual_rows(ROOT / "manual.rec", read_events(ROOT / "events.rec"), now.date().isoformat())
    locate(kept + manual, ROOT / "localities.rec", nominatim)
    publish(drop_repeats(kept + manual), status, watched, now)
    print("\nOther official pages (add their events to manual.rec):")
    for pid, state in watched.items():
        mark = "" if state == "no events listed" else "  <-- look"
        print(f"  {PARTIES[pid]['name']}: {state}{mark}\n    {PARTIES[pid]['events_url']}")
    sys.exit(1 if problems else 0)


def browser_results():
    """{party: "works" | "blocked" | "error"} from the last --browser run (browser.rec)."""
    path = ROOT / "browser.rec"
    return {r["party"]: r["result"] for r in read_table(path)} if path.exists() else {}


def publish(rows, status, watched, now):
    rows = sorted(rows, key=lambda r: (r["start"], r["uid"]))
    tables.write(ROOT / "events.rec", rows)
    docs = ROOT / "docs"
    docs.mkdir(exist_ok=True)
    # The same events in formats that spreadsheets and other programs read.
    write_csv(docs / "events.csv", rows)
    (docs / "events.json").write_text(
        json.dumps({"generated": now.isoformat(timespec="minutes"), "events": rows}, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8")
    (docs / ".nojekyll").touch()
    (docs / "index.html").write_text(site_builder.page(rows, status, watched, now), encoding="utf-8")
    manual = sum(r["source"] == "manual" for r in rows)
    (docs / "poster.html").write_text(poster.poster_page(rows, now), encoding="utf-8")
    (docs / "groups.html").write_text(groups.groups_page(rows, now), encoding="utf-8")
    (docs / "groups").mkdir(exist_ok=True)
    for old in (docs / "groups").glob("*.ics"):  # a group with no upcoming events has no feed any more
        old.unlink()
    for pid, data in groups.group_feeds(rows, now):
        (docs / "groups" / f"{pid}.ics").write_bytes(data)
    (docs / "for-site-admins.html").write_text(site_builder.admin_page(now, status, watched, rows, browser_results()), encoding="utf-8")
    (docs / "sources.html").write_text(site_builder.sources_page(status, watched, now, manual, rows), encoding="utf-8")
    (docs / "sources.json").write_text(site_builder.sources_data(status, watched, now, browser_results()), encoding="utf-8")
    (docs / "feeds.json").write_text(site_builder.feeds_json(status, watched, now), encoding="utf-8")
    (docs / "feeds.opml").write_text(site_builder.feeds_opml(status, watched, now), encoding="utf-8")
    for lean in LEANS:
        if lean not in DEFAULT_LEANS:
            picked = [r for r in rows if r["lean"] == lean]
            (docs / f"events-{lean}.ics").write_bytes(site_builder.feed(picked, now, LEANS[lean]).encode())
    # One feed per state (and all of Australia), of the leans shown by default.
    default = [r for r in rows if r["lean"] in DEFAULT_LEANS]
    for state in ["all", *STATES]:
        picked = [r for r in default if site_builder.in_state(r, state)]
        label = "Australia" if state == "all" else STATES[state]
        feed = site_builder.feed(picked, now, label).encode()
        (docs / f"events-{state.lower()}.ics").write_bytes(feed)
        if state == site_builder.DEFAULT_STATE:
            (docs / "events.ics").write_bytes(feed)  # the original feed address keeps working
    print(f"Wrote {len(rows)} events. Open docs/index.html to look, then commit and push.")


if __name__ == "__main__":
    main()
