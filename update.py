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
from sources import SOURCES, WATCH

ROOT = Path(__file__).parent
MELBOURNE = ZoneInfo("Australia/Melbourne")
FIELDS = ["uid", "source", "title", "start", "end", "place", "url"]


def get(url):
    time.sleep(1)  # be polite
    response = requests.get(
        url, timeout=30, headers={"User-Agent": "auspol-calendar (personal events calendar)"}
    )
    response.raise_for_status()
    return BeautifulSoup(response.content, "html.parser")


def read_csv(path):
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_patterns(path):
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]
    return [re.compile(line, re.I) for line in lines if line and not line.startswith("#")]


def check(row):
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
        check({**row, "source": "manual", "uid": f"manual-{row['start'][:10]}-{i}"})
        for i, row in enumerate(read_csv(path), 1)
    ]


def collect(get, today, previous, sources):
    """Return (rows, problems). A failed source keeps the events it had last time."""
    rows, problems = {}, {}
    for key, (name, fetch) in sources.items():
        old = {r["uid"]: r for r in previous if r["source"] == key}
        past = {uid: r for uid, r in old.items() if r["start"][:10] < today.isoformat()}
        try:
            found = [check({"source": key, **e}) for e in fetch(get, today)]
            if not found:
                raise ValueError("no events found: page empty, or its layout changed")
            print(f"{name}: {len(found)} events")
            rows |= past | {r["uid"]: r for r in found}
        except Exception as error:  # one broken site must not stop the others
            print(f"{name}: FAILED, keeping old events ({error})")
            problems[key] = str(error)
            rows |= old
    return list(rows.values()), problems


def check_watched(get, watch):
    """Return (name, url, status) for official pages that have no reader yet."""
    results = []
    for name, (url, empty_text) in watch.items():
        status = "check by hand"
        if empty_text:
            try:
                page = " ".join(get(url).get_text(" ").split())
                status = "no events listed" if empty_text in page else "page has changed, may list events"
            except Exception as error:  # reported, and the link is still shown
                print(f"{name}: could not check ({error})")
                status = "could not be checked"
        results.append((name, url, status))
    return results


def main():
    now = datetime.now(MELBOURNE)
    rows, problems = collect(get, now.date(), read_csv(ROOT / "events.csv"), SOURCES)

    hide = read_patterns(ROOT / "hide.txt")
    kept = [r for r in rows if not any(p.search(r["title"]) for p in hide)]
    print(f"Hidden by hide.txt: {len(rows) - len(kept)}")

    watched = check_watched(get, WATCH)
    publish(kept + manual_rows(ROOT / "manual.csv"), problems, watched, now)
    print("\nOther official pages (add their events to manual.csv):")
    for name, url, status in watched:
        mark = "" if status == "no events listed" else "  <-- look"
        print(f"  {name}: {status}{mark}\n    {url}")
    sys.exit(1 if problems else 0)


def publish(rows, problems, watched, now):
    rows = sorted(rows, key=lambda r: (r["start"], r["uid"]))
    write_csv(ROOT / "events.csv", rows)
    docs = ROOT / "docs"
    docs.mkdir(exist_ok=True)
    (docs / ".nojekyll").touch()
    (docs / "index.html").write_text(site_builder.page(rows, problems, watched, now), encoding="utf-8")
    (docs / "events.ics").write_bytes(site_builder.feed(rows, now).encode())
    print(f"Wrote {len(rows)} events. Open docs/index.html to look, then commit and push.")


if __name__ == "__main__":
    main()
