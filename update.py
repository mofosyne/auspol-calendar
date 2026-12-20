"""Run by hand: official sources + manual.csv -> events.csv -> docs/ (page and calendar feed)."""
import csv
import re
import sys
import time
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

import site_builder
from parties import DEFAULT_LEANS, LEANS, PARTIES
from sources import SOURCES

ROOT = Path(__file__).parent
MELBOURNE = ZoneInfo("Australia/Melbourne")
FIELDS = ["uid", "source", "party", "lean", "title", "start", "end", "place", "url"]
STATUS_FIELDS = ["source", "last_ok", "error"]


def get(url):
    time.sleep(1)  # be polite
    response = requests.get(
        url, timeout=30, headers={"User-Agent": "auspol-calendar (personal events calendar)"}
    )
    response.raise_for_status()
    return BeautifulSoup(response.content, "html.parser")


def nominatim(place):
    """Suburb centre from OpenStreetMap's Nominatim, or None. One request a second, results cached."""
    time.sleep(1)
    response = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": f"{place}, Victoria, Australia", "format": "jsonv2", "limit": 1, "countrycodes": "au"},
        timeout=30,
        headers={"User-Agent": "auspol-calendar (https://github.com/mofosyne/auspol-calendar)"},
    )
    response.raise_for_status()
    found = response.json()
    return (round(float(found[0]["lat"]), 4), round(float(found[0]["lon"]), 4)) if found else None


def locate(rows, path, lookup):
    """Add any new suburbs to localities.csv (place, lat, lon). Not-found places get blank
    coordinates so they aren't looked up again; fix them by hand."""
    known = {r["place"]: r for r in read_csv(path)}
    for place in sorted({site_builder.place_key(r["place"]) for r in rows} - set(known) - {"", "online"}):
        try:
            spot = lookup(place)
        except Exception as error:  # try again next run
            print(f"Map: could not look up {place} ({error})")
            continue
        known[place] = {"place": place, "lat": spot[0] if spot else "", "lon": spot[1] if spot else ""}
        print(f"Map: {place} -> {spot}")
    write_csv(path, sorted(known.values(), key=lambda r: r["place"]), ["place", "lat", "lon"])


def read_csv(path):
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields=FIELDS):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_patterns(path):
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]
    return [re.compile(line, re.I) for line in lines if line and not line.startswith("#")]


def check(row):
    if row["party"] not in PARTIES:
        raise ValueError(f"party must be an id from parties.csv: {row}")
    if not row["title"] or not re.match(r"https?://", row["url"]):
        raise ValueError(f"needs a title and an http(s) link: {row}")
    for key in ("start", "end"):
        if row[key] or key == "start":
            datetime.fromisoformat(row[key])
            if len(row[key]) not in (10, 16):
                raise ValueError(f"use 2027-01-20 or 2027-01-20T18:30: {row}")
    return row


def manual_rows(path):
    return [
        check({**row, "source": "manual", "lean": PARTIES.get(row["party"], {}).get("lean", ""),
               "uid": f"manual-{row['start'][:10]}-{i}"})
        for i, row in enumerate(read_csv(path), 1)
    ]


def collect(get, today, previous, sources, status=()):
    """Return (rows, problems, status). A failed source keeps the events it had last time."""
    rows, problems = {}, {}
    last_ok = {s["source"]: s["last_ok"] for s in status}
    for key, (name, party, fetch) in sources.items():
        # The lean comes from parties.csv, so changing it there relabels old rows too.
        tags = {"party": party, "lean": PARTIES[party]["lean"]}
        old = {r["uid"]: {**r, **tags} for r in previous if r["source"] == key}
        past = {uid: r for uid, r in old.items() if r["start"][:10] < today.isoformat()}
        try:
            found = [check({"source": key, **tags, **e}) for e in fetch(get, today)]
            if not found and not getattr(fetch, "may_be_empty", False):
                raise ValueError("no events found: page empty, or its layout changed")
            print(f"{name}: {len(found)} events")
            rows |= past | {r["uid"]: r for r in found}
            last_ok[key] = today.isoformat()
        except Exception as error:  # one broken site must not stop the others
            print(f"{name}: FAILED, keeping old events ({error})")
            problems[key] = str(error)
            rows |= old
    status = [{"source": k, "last_ok": last_ok.get(k, ""), "error": problems.get(k, "")} for k in sources]
    return list(rows.values()), problems, status


def check_watched(get, parties, sources):
    """Return {party id: status} for events pages that have no reader yet."""
    read = {party for _, party, _ in sources.values()}
    results = {}
    for pid, p in parties.items():
        name, url, empty_text = p["name"], p["events_url"], p["empty_text"]
        if not url or pid in read:
            continue
        status = "check by hand"
        if empty_text:
            try:
                page = " ".join(get(url).get_text(" ").split())
                status = "no events listed" if empty_text in page else "page has changed, may list events"
            except Exception as error:  # reported, and the link is still shown
                print(f"{name}: could not check ({error})")
                status = "could not be checked"
        results[pid] = status
    return results


def main():
    now = datetime.now(MELBOURNE)
    rows, problems, status = collect(
        get, now.date(), read_csv(ROOT / "events.csv"), SOURCES, read_csv(ROOT / "status.csv")
    )
    write_csv(ROOT / "status.csv", status, STATUS_FIELDS)

    hide = read_patterns(ROOT / "hide.txt")
    kept = [r for r in rows if not any(p.search(r["title"]) for p in hide)]
    print(f"Hidden by hide.txt: {len(rows) - len(kept)}")

    watched = check_watched(get, PARTIES, SOURCES)
    locate(kept + manual_rows(ROOT / "manual.csv"), ROOT / "localities.csv", nominatim)
    publish(kept + manual_rows(ROOT / "manual.csv"), status, watched, now)
    print("\nOther official pages (add their events to manual.csv):")
    for pid, state in watched.items():
        mark = "" if state == "no events listed" else "  <-- look"
        print(f"  {PARTIES[pid]['name']}: {state}{mark}\n    {PARTIES[pid]['events_url']}")
    sys.exit(1 if problems else 0)


def publish(rows, status, watched, now):
    rows = sorted(rows, key=lambda r: (r["start"], r["uid"]))
    write_csv(ROOT / "events.csv", rows)
    docs = ROOT / "docs"
    docs.mkdir(exist_ok=True)
    (docs / ".nojekyll").touch()
    (docs / "index.html").write_text(site_builder.page(rows, status, watched, now), encoding="utf-8")
    for lean in LEANS:
        if lean not in DEFAULT_LEANS:
            picked = [r for r in rows if r["lean"] == lean]
            (docs / f"events-{lean}.ics").write_bytes(site_builder.feed(picked, now, LEANS[lean]).encode())
    default = [r for r in rows if r["lean"] in DEFAULT_LEANS]
    (docs / "events.ics").write_bytes(site_builder.feed(default, now).encode())
    print(f"Wrote {len(rows)} events. Open docs/index.html to look, then commit and push.")


if __name__ == "__main__":
    main()
