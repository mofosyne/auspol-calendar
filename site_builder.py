"""events -> the year page (HTML) and the calendar feed (.ics)."""
import calendar
import csv
import re
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

from parties import DEFAULT_LEANS, LEANS, PARTIES, logo
from sources import SOURCES

MELBOURNE = ZoneInfo("Australia/Melbourne")
NAMES = {key: name for key, (name, _, _) in SOURCES.items()} | {"manual": "Added by hand"}
READ_BY = {party: key for key, (_, party, _) in SOURCES.items()}

# Hashtags: a tag applies when its pattern matches the event title (case ignored). Edit tags.csv.
with open(Path(__file__).parent / "tags.csv", newline="", encoding="utf-8") as _f:
    TAGS = {row["tag"]: re.compile(row["pattern"], re.I) for row in csv.DictReader(_f)}


def tags_for(title):
    return [tag for tag, pattern in TAGS.items() if pattern.search(title)]


def is_all_day(row):
    return len(row["start"]) == 10


# ---------- calendar feed ----------

def feed(rows, now, label=""):
    name = "Political events Victoria" + (f" ({label})" if label else "")
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//auspol-calendar//EN",
        f"X-WR-CALNAME:{name}", "X-WR-TIMEZONE:Australia/Melbourne",
    ]
    for r in rows:
        lines += ["BEGIN:VEVENT", f"UID:{r['uid']}@auspol-calendar", f"DTSTAMP:{utc(now)}"]
        if is_all_day(r):
            # All-day end dates are exclusive in iCalendar.
            last = date.fromisoformat((r["end"] or r["start"])[:10])
            lines.append(f"DTSTART;VALUE=DATE:{r['start'].replace('-', '')}")
            lines.append(f"DTEND;VALUE=DATE:{last + timedelta(days=1):%Y%m%d}")
        else:
            lines.append(f"DTSTART:{utc(local(r['start']))}")
            if r["end"]:
                lines.append(f"DTEND:{utc(local(r['end']))}")
        lines.append(f"SUMMARY:{ics_text(r['title'])} ({ics_text(NAMES[r['source']])})")
        if r["place"]:
            lines.append(f"LOCATION:{ics_text(r['place'])}")
        if tags_for(r["title"]):
            lines.append("CATEGORIES:" + ",".join(tags_for(r["title"])))
        lines += [f"DESCRIPTION:{ics_text(r['url'])}", f"URL:{r['url']}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(map(fold, lines)) + "\r\n"


def local(value):
    return datetime.fromisoformat(value).replace(tzinfo=MELBOURNE)


def utc(moment):
    return moment.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def ics_text(value):
    for char in "\\;,":
        value = value.replace(char, "\\" + char)
    return value


def fold(line):
    """iCalendar lines are at most 75 bytes; continuations start with a space."""
    parts, current = [], ""
    for char in line:
        if len((current + char).encode()) > 75:
            parts.append(current)
            current = " "
        current += char
    return "\r\n".join(parts + [current])


# ---------- page ----------

def page(rows, status, watched, now):
    first = now.date().replace(day=1)
    months = [add_months(first, i) for i in range(12)]
    shown = [r for r in rows if months[0].isoformat() <= r["start"][:10] < add_months(first, 12).isoformat()]
    by_day = {}
    for r in shown:
        by_day.setdefault(r["start"][:10], []).append(r)

    status = {s["source"]: s for s in status}
    broken = [NAMES[k] for k, s in status.items() if s["error"]]
    warning = ""
    if broken:
        warning = f'<p class="warn">Not refreshed in the last update: {escape(", ".join(broken))}. Showing older data.</p>'
    collected = max((s["last_ok"] for s in status.values() if s["last_ok"]), default="")

    template = (Path(__file__).parent / "template.html").read_text(encoding="utf-8")
    for key, value in {
        "{{RANGE}}": f"{months[0]:%B %Y} to {months[-1]:%B %Y}",
        "{{WARNING}}": warning,
        "{{FILTERS}}": filters(shown),
        "{{TAGS}}": "".join(
            f'<label><input type="checkbox" name="tag" value="{tag}"> #{tag}</label>'
            for tag in TAGS if any(tag in tags_for(r["title"]) for r in shown)
        ),
        "{{DEFAULT_LEANS}}": " ".join(sorted(DEFAULT_LEANS)),
        "{{YEAR}}": "\n".join(month_grid(m, by_day) for m in months),
        "{{MONTHS}}": "\n".join(big_month(m, by_day) for m in months),
        "{{LIST}}": "\n".join(month_list(m, by_day) for m in months),
        "{{PARTIES}}": "\n".join(party_group(lean, status, watched) for lean in LEANS),
        "{{UPDATED}}": long_date(collected) if collected else "never",
        "{{BUILT}}": f"{long_date(now.date().isoformat())}, {clock(now.strftime('%Y-%m-%dT%H:%M'))}",
    }.items():
        template = template.replace(key, value)
    return template


def filters(shown):
    """One checkbox per source with events. Non-default leans sit behind a toggle."""
    def boxes(lean):
        keys = [k for k in NAMES if any(r["source"] == k and r["lean"] == lean for r in shown)]
        return "".join(
            f'<label data-color="{k}" data-lean="{lean}"><input type="checkbox" name="source" value="{k}" checked> '
            f"{badge({'party': SOURCES[k][1] if k in SOURCES else ''}, 'flogo')}{escape(NAMES[k])}</label>"
            for k in keys
        )

    parts = [f'<div class="sources">{"".join(boxes(lean) for lean in LEANS if lean in DEFAULT_LEANS)}</div>']
    for lean in LEANS:
        if lean in DEFAULT_LEANS:
            continue
        found = boxes(lean) or "<span>No events collected yet.</span>"
        parts.append(
            f'<div class="lean"><label><input type="checkbox" name="lean" value="{lean}"> '
            f"Show {LEANS[lean].lower()} groups</label> "
            f'<a href="events-{lean}.ics" data-feed>Their feed (.ics)</a>'
            f'<div class="sources" data-lean="{lean}" hidden>{found}</div></div>'
        )
    return "\n".join(parts)


def long_date(value):
    day = date.fromisoformat(value)
    return f"{day.day} {day:%B %Y}"


def party_state(pid, status, watched):
    """Plain-language events status for one party."""
    p = PARTIES[pid]
    key = READ_BY.get(pid)
    if key:
        s = status.get(key, {})
        state = "Events collected automatically"
        if s.get("last_ok"):
            state += f", last {long_date(s['last_ok'])}"
        return state + (" (latest update failed)" if s.get("error") else "")
    if pid in watched:
        return {"no events listed": "Events page has no events listed",
                "page has changed, may list events": "Events page may list events, not collected yet",
                "could not be checked": "Events page could not be checked",
                "check by hand": "Events page not collected, check by hand"}[watched[pid]]
    if p["checked"]:
        return f"No events page found (checked {long_date(p['checked'])})"
    return "Events page not looked for yet"


def party_group(lean, status, watched):
    cards = []
    for pid, p in PARTIES.items():
        if p["lean"] != lean:
            continue
        image = logo(pid)
        img = f'<img src="{image}" alt="" loading="lazy">' if image else '<span class="nologo"></span>'
        name = escape(p["name"])
        if p["website"]:
            name = f'<a href="{escape(p["website"])}">{name}</a>'
        events = escape(party_state(pid, status, watched))
        if p["events_url"]:
            events = f'<a href="{escape(p["events_url"])}">{events}</a>'
        cards.append(
            f'<li>{img}<div><strong>{name}</strong><small>{events}</small>'
            f'<small class="basis">Placed {escape(LEANS[lean].lower())}: {escape(p["lean_basis"])}</small></div></li>'
        )
    return f'<section class="party-group" data-lean="{lean}"><h3>{LEANS[lean]}</h3><ul class="parties">{"".join(cards)}</ul></section>'


def add_months(day, count):
    index = day.year * 12 + day.month - 1 + count
    return date(index // 12, index % 12 + 1, 1)


def month_grid(month, by_day):
    cells = ["<td></td>"] * month.weekday()
    for number in range(1, calendar.monthrange(month.year, month.month)[1] + 1):
        day = month.replace(day=number).isoformat()
        events = by_day.get(day)
        if events:
            dots = "".join(
                f'<i data-source="{key}" data-lean="{lean}" data-color="{key}"></i>'
                for lean in LEANS for key in NAMES
                if any(r["source"] == key and r["lean"] == lean for r in events)
            )
            label = f"{number} {month:%B}, events"
            inner = f'<a href="#d{day}" aria-label="{label}">{number}<span>{dots}</span></a>'
        else:
            inner = str(number)
        cells.append(f'<td data-day="{day}">{inner}</td>')
    cells += ["<td></td>"] * (-len(cells) % 7)
    weeks = "".join(f"<tr>{''.join(cells[i:i + 7])}</tr>" for i in range(0, len(cells), 7))
    heads = "".join(f'<th scope="col">{d}</th>' for d in "MTWTFSS")
    return f"<table><caption>{month:%B %Y}</caption><thead><tr>{heads}</tr></thead><tbody>{weeks}</tbody></table>"


def big_month(month, by_day):
    """A full-size month with event names in the day cells (the Month view)."""
    cells = ['<td class="blank"></td>'] * month.weekday()
    for number in range(1, calendar.monthrange(month.year, month.month)[1] + 1):
        day = month.replace(day=number).isoformat()
        chips = "".join(chip(r) for r in by_day.get(day, []))
        num = f'<a class="num" href="#d{day}">{number}</a>' if chips else f'<span class="num">{number}</span>'
        cells.append(f'<td data-day="{day}">{num}<ul>{chips}</ul></td>')
    cells += ['<td class="blank"></td>'] * (-len(cells) % 7)
    weeks = "".join(f"<tr>{''.join(cells[i:i + 7])}</tr>" for i in range(0, len(cells), 7))
    heads = "".join(f'<th scope="col">{d}</th>' for d in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"))
    return (f'<table class="big" data-month="{month:%Y-%m}"><caption>{month:%B %Y}</caption>'
            f"<thead><tr>{heads}</tr></thead><tbody>{weeks}</tbody></table>")


def chip(r):
    when = "" if is_all_day(r) else clock(r["start"]) + " "
    tags = " ".join(tags_for(r["title"]))
    last = (r["end"] or r["start"])[:10]
    label = f'{when}{r["title"]} ({NAMES[r["source"]]})'
    return (
        f'<li data-source="{r["source"]}" data-lean="{r["lean"]}" data-tags="{tags}" '
        f'data-color="{r["source"]}" data-last="{last}">'
        f'<a href="{escape(r["url"])}" title="{escape(label)}">{badge(r)}{escape(when + r["title"])}</a></li>'
    )


def month_list(month, by_day):
    days = [d for d in sorted(by_day) if d.startswith(f"{month:%Y-%m}")]
    if not days:
        return ""
    return f'<section class="month"><h2>{month:%B %Y}</h2>{"".join(day_list(d, by_day[d]) for d in days)}</section>'


def day_list(day, events):
    when = date.fromisoformat(day)
    items = "".join(event_item(r) for r in events)
    return f'<section class="day" id="d{day}" data-day="{day}"><h3>{when:%a} {when.day} {when:%b}</h3><ul>{items}</ul></section>'


def event_item(r):
    meta = " · ".join(filter(None, [times(r), r["place"]]))
    last = (r["end"] or r["start"])[:10]
    tags = tags_for(r["title"])
    chips = "".join(f'<span class="tag">#{t}</span>' for t in tags)
    return (
        f'<li data-source="{r["source"]}" data-lean="{r["lean"]}" data-tags="{" ".join(tags)}" '
        f'data-color="{r["source"]}" data-last="{last}">'
        f'{badge(r, "ilogo")}<a href="{escape(r["url"])}">{escape(r["title"])}</a>'
        f'<small>{escape(meta)}</small><small class="who">{escape(NAMES[r["source"]])} {chips}</small></li>'
    )


def badge(r, kind="badge"):
    image = logo(r.get("party", ""))
    return f'<img src="{image}" alt="" class="{kind}">' if image else ""


def times(r):
    start, end = r["start"], r["end"]
    ends_later = end and end[:10] != start[:10]
    until = f"{date.fromisoformat(end[:10]).day} {date.fromisoformat(end[:10]):%b}" if ends_later else ""
    if is_all_day(r):
        return f"Until {until}" if until else "See page for time"
    result = clock(start)
    if end and len(end) == 16:
        result += f" to {clock(end)}"
    return f"{result}, {until}" if until else result


def clock(value):
    moment = datetime.fromisoformat(value)
    return moment.strftime("%I:%M%p").lstrip("0").lower().replace(":00", "")
