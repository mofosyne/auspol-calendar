"""events -> the year page (HTML) and the calendar feed (.ics)."""
import calendar
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

from sources import SOURCES

MELBOURNE = ZoneInfo("Australia/Melbourne")
NAMES = {key: name for key, (name, _) in SOURCES.items()} | {"manual": "Added by hand"}


def is_all_day(row):
    return len(row["start"]) == 10


# ---------- calendar feed ----------

def feed(rows, now):
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//auspol-calendar//EN",
        "X-WR-CALNAME:Political events Victoria", "X-WR-TIMEZONE:Australia/Melbourne",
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

def page(rows, problems, watched, now):
    first = now.date().replace(day=1)
    months = [add_months(first, i) for i in range(12)]
    shown = [r for r in rows if months[0].isoformat() <= r["start"][:10] < add_months(first, 12).isoformat()]
    by_day = {}
    for r in shown:
        by_day.setdefault(r["start"][:10], []).append(r)

    used = [key for key in NAMES if any(r["source"] == key for r in shown)]
    warning = ""
    if problems:
        names = ", ".join(NAMES[key] for key in problems)
        warning = f'<p class="warn">Not refreshed in the last update: {escape(names)}. Showing older data.</p>'

    template = (Path(__file__).parent / "template.html").read_text(encoding="utf-8")
    for key, value in {
        "{{RANGE}}": f"{months[0]:%B %Y} to {months[-1]:%B %Y}",
        "{{WARNING}}": warning,
        "{{FILTERS}}": "\n".join(
            f'<label data-color="{key}"><input type="checkbox" value="{key}" checked> {escape(NAMES[key])}</label>'
            for key in used
        ),
        "{{YEAR}}": "\n".join(month_grid(m, by_day) for m in months),
        "{{LIST}}": "\n".join(month_list(m, by_day) for m in months),
        "{{CHECK}}": "\n".join(
            f'<li><a href="{escape(url)}">{escape(name)}</a>: {status}</li>' for name, url, status in watched
        ),
        "{{UPDATED}}": f"{now.day} {now:%B %Y}",
    }.items():
        template = template.replace(key, value)
    return template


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
                f'<i data-source="{key}" data-color="{key}"></i>'
                for key in NAMES if any(r["source"] == key for r in events)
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
    return (
        f'<li data-source="{r["source"]}" data-color="{r["source"]}" data-last="{last}">'
        f'<a href="{escape(r["url"])}">{escape(r["title"])}</a>'
        f'<small>{escape(meta)}</small><small class="who">{escape(NAMES[r["source"]])}</small></li>'
    )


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
