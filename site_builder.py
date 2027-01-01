"""events -> the year page (HTML) and the calendar feed (.ics)."""
import calendar
import json
import re
from urllib.parse import urlparse
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

import recfile
from parties import DEFAULT_LEANS, LEANS, PARTIES, logo
from sources import COUNCIL_MEETINGS, ACCESS, HUMAN_PAGE, METHODS, SOURCES, STATES, ZONES, behind_wall, needs_browser, needs_local

MELBOURNE = ZoneInfo("Australia/Melbourne")
DEFAULT_STATE = "VIC"  # the state the page opens on; events.ics is this state's feed


def in_state(r, state):
    """Online events, and events whose state isn't known, belong to every state."""
    return state == "all" or r["state"] in (state, "online", "")
NAMES = {key: name for key, (name, _, _) in SOURCES.items()} | {"manual": "Added by hand"}
READ_BY = {}
for _key, (_, _party, _) in SOURCES.items():
    READ_BY.setdefault(_party, _key)  # a group read two ways shows its first source's status

# Hashtags: a tag applies when its pattern matches the event title (case ignored). Edit tags.rec.
_TAG_ROWS = recfile.read(Path(__file__).parent / "tags.rec")
TAGS = {row["tag"]: re.compile(row["pattern"], re.I) for row in _TAG_ROWS}
# How the "Only show" filter is grouped, so a person can pick what they'd do and what it's about.
TAG_GROUPS = [("Highlights", ["key"]),
              ("What you'd do", [*(r["tag"] for r in _TAG_ROWS if r["group"] == "activity"), "groundwork"]),
              ("What it's about", [r["tag"] for r in _TAG_ROWS if r["group"] == "topic"]),
              ("Kind of group", [r["tag"] for r in _TAG_ROWS if r["group"] == "kind"])]


# Importance: "key", "regular" or "groundwork". The first row of importance.rec whose
# pattern matches the title decides (case ignored); no match is "regular". A manual.rec
# row can set its own in an importance column.
IMPORTANCE = [(row["level"], re.compile(row["pattern"], re.I)) for row in recfile.read(Path(__file__).parent / "importance.rec")]
LEVELS = ("key", "regular", "groundwork")


# Key dates (dates.rec): public holidays, parliament sittings, elections and budgets, and
# commemorations events tend to cluster around. Each row has its official source.
KINDS = {"holiday": "Public holiday", "sitting": "Parliament sits", "election": "Election or budget",
         "observance": "Commemoration or awareness day"}
MARKS = {"holiday": "", "sitting": "🏛 ", "election": "🗳 ", "observance": "◆ "}


def load_dates():
    """{iso day: [row, ...]}. A sitting covers every day of its range; other ranges (festivals,
    weeks) are shown on their first day only, with "until ...", to keep busy cells readable."""
    days = {}
    for row in recfile.read(Path(__file__).parent / "dates.rec"):
        start = date.fromisoformat(row["start"])
        end = date.fromisoformat(row["end"]) if row["end"] else start
        if row["kind"] not in KINDS:
            raise ValueError(f"dates.rec: unknown kind {row['kind']!r}")
        if row.get("more") and not row["more"].startswith(("http://", "https://")):
            raise ValueError(f"dates.rec: 'more' must be a web link: {row['label']!r}")
        if row["kind"] == "sitting":
            for n in range((end - start).days + 1):
                days.setdefault((start + timedelta(days=n)).isoformat(), []).append({**row, "until": ""})
        else:
            until = f" (until {end.day} {end:%b})" if end > start else ""
            days.setdefault(start.isoformat(), []).append({**row, "until": until})
    return days


KEYDATES = load_dates()


def load_observance_days():
    """({iso day: state}, {iso last day: state}): the yellow tint on commemoration days and every day
    of a period (a festival, a week), and the last day of each commemoration (a single day is its own last day, so it stands apart from days next to it). The state is "VIC" or "all";
    "all" wins when a day has both."""
    days, ends = {}, {}
    for row in recfile.read(Path(__file__).parent / "dates.rec"):
        if row["kind"] != "observance":
            continue
        start = date.fromisoformat(row["start"])
        end = date.fromisoformat(row["end"]) if row["end"] else start
        for n in range((end - start).days + 1):
            day = (start + timedelta(days=n)).isoformat()
            days[day] = "all" if "all" in (days.get(day), row["state"] or "all") else row["state"]
        state = row["state"] or "all"  # every commemoration's last day gets a small right-hand border
        ends[end.isoformat()] = "all" if "all" in (ends.get(end.isoformat()), state) else state
    return days, ends


OBSERVANCE_DAYS, OBSERVANCE_ENDS = load_observance_days()


def observance_attrs(day):
    """Attributes for a day's table cell that tint it yellow, and mark the end of a period, or ''."""
    attrs = f' data-obs="{OBSERVANCE_DAYS[day]}"' if day in OBSERVANCE_DAYS else ""
    return attrs + (f' data-obs-end="{OBSERVANCE_ENDS[day]}"' if day in OBSERVANCE_ENDS else "")


def keydates(day, tag="div"):
    """The key-date labels for one day; the page hides Victorian ones when another state is chosen.
    A date with an `about` line shows it in the tooltip, and in the day's own listing (the "small"
    tag) beside a link to whatever explains it best (Wikipedia, the organiser, the UN...)."""
    def one(k):
        tip = KINDS[k["kind"]] + ": " + k["label"] + k["until"] + (f". {k['about']}" if k.get("about") else "")
        more = ""
        if tag == "small" and k.get("about"):
            link = f' <a href="{escape(k["more"])}">More</a>' if k.get("more") else ""
            more = f'<span class="kdabout"> {escape(k["about"])}{link}</span>'
        return (f'<{tag} class="kd" data-kind="{k["kind"]}" data-state="{k["state"] or "all"}" '
                f'title="{escape(tip)}">{MARKS[k["kind"]]}{escape(k["label"] + k["until"])}{more}</{tag}>')
    return "".join(one(k) for k in KEYDATES.get(day, []))


def importance(r):
    if r.get("importance") in LEVELS:
        return r["importance"]
    return next((level for level, pattern in IMPORTANCE if pattern.search(r["title"])), "regular")


def star(r):
    return "★ " if importance(r) == "key" else ""


def place_key(place, state):
    """'fitzroy, vic': 'ST KILDA' and 'St Kilda' are the same suburb; Richmond VIC and NSW are not."""
    place = " ".join(place.lower().split())
    return f"{place}, {state.lower()}" if place and state in STATES else ""


def localities():
    """{place key: (lat, lon)} from localities.rec, written by update.py."""
    return {r["place"]: (float(r["lat"]), float(r["lon"]))
            for r in recfile.read(Path(__file__).parent / "localities.rec") if r["lat"]}


def tags_for(r):
    """#key or #groundwork (see importance()), then tags whose pattern matches the title,
    plus the advocacy group's topic."""
    level = importance(r)
    topic = PARTIES[r["party"]]["topic"]
    found = [tag for tag, pattern in TAGS.items() if pattern.search(r["title"]) or tag == topic]
    return ([level] if level != "regular" else []) + found


# Civic buckets, by what a person would do there (EDITORIAL.md). The first row of buckets.rec whose
# pattern matches the title decides (case ignored); then the group's own usual bucket (orgs.rec);
# otherwise "unsorted", which stays on the page so a missing pattern gets noticed.
BUCKETS = [(row["bucket"], re.compile(row["pattern"], re.I)) for row in recfile.read(Path(__file__).parent / "buckets.rec")]
BUCKET_LABELS = {"tend": ("Tend", "clean-ups, planting"), "learn": ("Learn", "talks, workshops"),
                 "decide": ("Decide", "council meetings, assemblies"), "push": ("Push", "rallies, campaigning"),
                 "social": ("Meetings and socials", ""), "unsorted": ("Unsorted", "")}


def bucket(r):
    for name, pattern in BUCKETS:
        if pattern.search(r["title"]):
            return name
    return PARTIES[r["party"]]["bucket"] or "unsorted"


def bucket_filter():
    return "".join(
        f'<label><input type="checkbox" name="bucket" value="{name}" checked> {label}'
        + (f' <span class="none">({hint})</span>' if hint else "") + "</label>"
        for name, (label, hint) in BUCKET_LABELS.items())


KIND_LABELS = {"party": "Parties", "org": "Advocacy and community groups"}


def tag_filter(shown):
    """The "Only show" checkboxes in labelled groups, leaving out tags no shown event has."""
    present = {tag for r in shown for tag in tags_for(r)}
    groups = []
    for label, tags in TAG_GROUPS:
        boxes = "".join(f'<label><input type="checkbox" name="tag" value="{tag}"> #{tag}</label>'
                        for tag in tags if tag in present)
        if boxes:
            groups.append(f'<div class="taggroup"><span>{escape(label)}:</span> {boxes}</div>')
    return "".join(groups)


def is_all_day(row):
    return len(row["start"]) == 10


# ---------- calendar feed ----------

def feed(rows, now, label=""):
    name = "Australian political events" + (f" ({label})" if label else "")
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
            lines.append(f"DTSTART:{utc(local(r['start'], r['state']))}")
            if r["end"]:
                lines.append(f"DTEND:{utc(local(r['end'], r['state']))}")
        lines.append(f"SUMMARY:{star(r)}{ics_text(r['title'])} ({ics_text(who(r))})")
        if importance(r) == "key":
            lines.append("PRIORITY:1")
        if r["place"]:
            lines.append(f"LOCATION:{ics_text(where(r))}")
        if tags_for(r):
            lines.append("CATEGORIES:" + ",".join(tags_for(r)))
        said = f"\\nFound at {r['found_at']}" if r.get("found_at") else ""
        lines += [f"DESCRIPTION:{ics_text(r['url'])}{said}", f"URL:{r['url']}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(map(fold, lines)) + "\r\n"


def local(value, state="VIC"):
    """Event times are wall-clock time in the event's state."""
    return datetime.fromisoformat(value).replace(tzinfo=ZoneInfo(ZONES.get(state, ZONES["VIC"])))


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

def coverage(rows, today):
    """How many of the groups we follow have something coming up, for the note above the calendar."""
    active = {r["party"] for r in rows if (r["end"] or r["start"])[:10] >= today} & set(PARTIES)
    return f"{len(active)} of the {len(PARTIES)} parties and groups we follow have upcoming events listed."


def page(rows, status, watched, now):
    first = now.date().replace(day=1)
    months = [add_months(first, i) for i in range(12)]
    shown = [r for r in rows if months[0].isoformat() <= r["start"][:10] < add_months(first, 12).isoformat()]
    # Up to three earlier months stay on the page, greyed out, back to the first one with an event.
    earlier = [add_months(first, -i) for i in (3, 2, 1)]
    old = [r for r in rows if earlier[0].isoformat() <= r["start"][:10] < first.isoformat()]
    while earlier and not any(r["start"].startswith(f"{earlier[0]:%Y-%m}") for r in old):
        earlier.pop(0)
    by_day = {}
    for r in old + shown:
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
        "{{COVERAGE}}": coverage(rows, now.date().isoformat()),
        "{{FILTERS}}": filters(shown),
        "{{TAGS}}": tag_filter(shown),
        "{{BUCKETS}}": bucket_filter(),
        "{{KINDS}}": "".join(
            f'<label><input type="checkbox" name="kind" value="{kind}" checked> {label}</label>'
            for kind, label in KIND_LABELS.items()),
        "{{DEFAULT_LEANS}}": " ".join(sorted(DEFAULT_LEANS)),
        "{{STATES}}": "".join(
            f'<label><input type="radio" name="state" value="{code}"{" checked" if code == DEFAULT_STATE else ""}> {label}</label>'
            for code, label in [("all", "All of Australia"), *((c, c) for c in STATES)]
        ),
        "{{DEFAULT_STATE}}": DEFAULT_STATE,
        "{{YEAR}}": "\n".join(month_grid(m, by_day) for m in months),
        "{{MONTHS}}": earlier_months(earlier, by_day) + "\n".join(big_month(m, by_day) for m in months),
        "{{LIST}}": "\n".join(month_list(m, by_day) for m in earlier + months),
        "{{PINS}}": json.dumps({k: v for k, v in localities().items() if any(place_key(r["place"], r["state"]) == k for r in old + shown)}).replace("</", "<\\/"),
        "{{PARTIES}}": "\n".join(party_group(lean, status, watched, "party") for lean in LEANS),
        "{{ORGS}}": "\n".join(party_group(lean, status, watched, "org") for lean in LEANS),
        "{{UPDATED}}": long_date(collected) if collected else "never",
        "{{BUILT}}": f"{long_date(now.date().isoformat())}, {clock(now.strftime('%Y-%m-%dT%H:%M'))}",
        "{{NAV}}": site_nav("calendar"),
        "{{NAVCSS}}": SITE_NAV_CSS,
    }.items():
        template = template.replace(key, value)
    return template


def who(r):
    """Name shown for an event: the source for collected events, the party for manual ones."""
    return NAMES[r["source"]] if r["source"] != "manual" else PARTIES[r["party"]]["name"]


def filters(shown):
    """One checkbox per party, even with no events. Non-default leans sit behind a toggle."""
    def boxes(lean):
        out = []
        for pid, p in PARTIES.items():
            if p["lean"] != lean:
                continue
            count = sum(r["party"] == pid for r in shown)
            note = "" if count else ' <span class="none">(no events)</span>'
            out.append(
                f'<label data-color="{pid}" data-lean="{lean}" data-kind="{p["kind"]}"{"" if count else " class=\"empty\""}>'
                f'<input type="checkbox" name="party" value="{pid}" checked> '
                f"{badge({'party': pid}, 'flogo')}{escape(short(p['name']))}{note}</label>"
            )
        return "".join(out)

    # The per-party checkboxes and the lean toggles are folded away by default so the
    # calendar is visible straight away.
    lists = [f'<div class="sources">{"".join(boxes(lean) for lean in LEANS if lean in DEFAULT_LEANS)}</div>']
    toggles = []
    for lean in LEANS:
        if lean in DEFAULT_LEANS:
            continue
        lists.append(f'<div class="lean sources" data-lean="{lean}" hidden>{boxes(lean)}</div>')
        toggles.append(
            f'<div class="lean"><label><input type="checkbox" name="lean" value="{lean}"> '
            f"Show {LEANS[lean].lower()} groups</label> "
            f'<a href="events-{lean}.ics" data-feed>Their feed (.ics)</a></div>'
        )
    with_events = len({r["party"] for r in shown})
    # The default leans' boxes come first; each other lean's toggle sits just above its own boxes.
    return (f'<details class="partylist"><summary>Parties and groups '
            f'<span class="none">({len(PARTIES)} listed, {with_events} with events; untick to hide)</span></summary>'
            f'{lists[0]}{"".join(t + l for t, l in zip(toggles, lists[1:]))}</details>')


def short(name):
    """Drop the state-branch suffix for the checkboxes: 'Australian Greens Victoria' stays readable."""
    name = {"Health Environment Accountability Rights Transparency (HEART)": "HEART Party",
            "Indigenous - Aboriginal Party of Australia": "Indigenous-Aboriginal Party"}.get(name, name)
    for cut in (" - Victorian Branch", " – Victorian Division", " - Victoria", " (Victorian Division)",
                " (formerly Liberal Democrats)", " - Violent Crime Prevention", " - Reform AU"):
        name = name.replace(cut, "")
    return name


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
                "behind a login": "Events are on a social network that needs a login: see the link",
                "blocked by a bot check": "Events page is behind a bot check, which we never get around: check by hand",
                "check by hand": "Events page not collected, check by hand"}.get(watched[pid], "Events page not collected, check by hand")
    if p["checked"] and not p["website"]:
        return f"No website found (checked {long_date(p['checked'])})"
    if p["checked"]:
        return f"No events page found (checked {long_date(p['checked'])})"
    return "Events page not looked for yet"


def party_group(lean, status, watched, kind):
    cards = []
    for pid, p in PARTIES.items():
        if p["lean"] != lean or p["kind"] != kind:
            continue
        image = logo(pid)
        img = f'<img src="{image}" alt="" loading="lazy">' if image else '<span class="nologo"></span>'
        links = [(label, p[key]) for label, key in
                 (("Website", "website"), ("Policies", "policies_url"), ("Events", "events_url"),
                  ("Wikipedia", "wikipedia")) if p[key]]
        links_html = " · ".join(f'<a href="{escape(url)}">{label}</a>' for label, url in links)
        about = f'<p class="about">{escape(p["about"])}</p>' if p["about"] else ""
        if p["topic"]:
            about = f'<small class="topic">#{escape(p["topic"])}</small>' + about
        where = {"AEC": "federal (AEC)", "VIC": "Victoria"}
        registered = ", ".join(where[x] for x in p["registered"].split() if x in where)
        if registered:
            about += f'<small class="registered">Registered: {registered}</small>'
        cards.append(
            f'<li>{img}<div><strong>{escape(p["name"])}</strong>'
            f'<small class="state">{escape(party_state(pid, status, watched))}</small>{about}'
            f'<small class="links">{links_html}</small>'
            f'<small class="basis">Placed {escape(LEANS[lean].lower())}: {escape(p["lean_basis"])}</small></div></li>'
        )
    if not cards:
        return ""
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
                f'<i data-party="{pid}" data-color="{pid}"></i>'
                for pid in PARTIES if any(r["party"] == pid for r in events)
            )
            label = f"{number} {month:%B}, events"
            inner = f'<a href="#d{day}" aria-label="{label}">{number}<span>{dots}</span></a>'
        else:
            inner = str(number)
        marks = keydates(day, "b")
        tip = "; ".join(k["label"] + k["until"] for k in KEYDATES.get(day, []))
        cells.append(f'<td data-day="{day}"{observance_attrs(day)}{f" class=\"haskd\" title=\"{escape(tip)}\"" if marks else ""}>{inner}{marks}</td>')
    cells += ["<td></td>"] * (-len(cells) % 7)
    weeks = "".join(f"<tr>{''.join(cells[i:i + 7])}</tr>" for i in range(0, len(cells), 7))
    heads = "".join(f'<th scope="col">{d}</th>' for d in "MTWTFSS")
    return f"<table><caption>{month:%B %Y}</caption><thead><tr>{heads}</tr></thead><tbody>{weeks}</tbody></table>"


def earlier_months(months, by_day):
    if not months:
        return ""
    return ('<details class="earlier"><summary>Earlier months</summary><div class="months">'
            f'{"".join(big_month(m, by_day) for m in months)}</div></details>')


def big_month(month, by_day):
    """A full-size month with event names in the day cells (the Month view)."""
    cells = ['<td class="blank"></td>'] * month.weekday()
    for number in range(1, calendar.monthrange(month.year, month.month)[1] + 1):
        day = month.replace(day=number).isoformat()
        chips = "".join(chip(r) for r in by_day.get(day, []))
        num = f'<a class="num" href="#d{day}">{number}</a>' if chips else f'<span class="num">{number}</span>'
        cells.append(f'<td data-day="{day}"{observance_attrs(day)}>{num}{keydates(day)}<ul>{chips}</ul></td>')
    cells += ['<td class="blank"></td>'] * (-len(cells) % 7)
    weeks = "".join(f"<tr>{''.join(cells[i:i + 7])}</tr>" for i in range(0, len(cells), 7))
    heads = "".join(f'<th scope="col">{d}</th>' for d in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"))
    return (f'<table class="big" data-month="{month:%Y-%m}"><caption>{month:%B %Y}</caption>'
            f"<thead><tr>{heads}</tr></thead><tbody>{weeks}</tbody></table>")


def chip(r):
    when = "" if is_all_day(r) else clock(r["start"]) + " "
    tags = " ".join(tags_for(r))
    last = (r["end"] or r["start"])[:10]
    label = f'{when}{r["title"]} ({who(r)})'
    return (
        f'<li data-uid="{escape(r["uid"])}" data-party="{r["party"]}" data-kind="{PARTIES[r["party"]]["kind"]}" data-lean="{r["lean"]}" data-bucket="{bucket(r)}" data-tags="{tags}" '
        f'data-color="{r["party"]}" data-last="{last}" data-state="{r["state"]}" data-importance="{importance(r)}">'
        f'<a href="{escape(r["url"])}" title="{escape(label)}">{badge(r)}{star(r)}{escape(when + r["title"])}</a></li>'
    )


def month_list(month, by_day):
    days = [d for d in sorted(by_day) if d.startswith(f"{month:%Y-%m}")]
    if not days:
        return ""
    return f'<section class="month"><h2>{month:%B %Y}</h2>{"".join(day_list(d, by_day[d]) for d in days)}</section>'


def day_list(day, events):
    when = date.fromisoformat(day)
    items = "".join(event_item(r) for r in events)
    return (f'<section class="day" id="d{day}" data-day="{day}"><h3>{when:%a} {when.day} {when:%b}'
            f'{keydates(day, "small")}</h3><ul>{items}</ul></section>')


def event_item(r):
    meta = " · ".join(filter(None, [times(r), where(r)]))
    last = (r["end"] or r["start"])[:10]
    tags = tags_for(r)
    chips = "".join(f'<span class="tag">#{t}</span>' for t in tags)
    return (
        f'<li data-uid="{escape(r["uid"])}" data-importance="{importance(r)}" data-party="{r["party"]}" data-kind="{PARTIES[r["party"]]["kind"]}" data-lean="{r["lean"]}" data-bucket="{bucket(r)}" data-tags="{" ".join(tags)}" '
        f'data-color="{r["party"]}" data-start="{r["start"][:10]}" data-last="{last}" '
        f'data-place="{escape(place_key(r["place"], r["state"]))}" data-state="{r["state"]}">'
        f'{badge(r, "ilogo")}<a href="{escape(r["url"])}">{star(r)}{escape(r["title"])}</a>'
        f'<small>{escape(meta)}</small><small class="who">{escape(who(r))} {chips}</small>{found(r)}</li>'
    )


def found(r):
    """Events typed in by hand say where they were found, so a reader can check them."""
    link = r.get("found_at", "")
    if not link:
        return ""
    return f'<small class="found">Found at <a href="{escape(link)}">{escape(urlparse(link).netloc.removeprefix("www."))}</a></small>'



def badge(r, kind="badge"):
    image = logo(r.get("party", ""))
    return f'<img src="{image}" alt="" class="{kind}">' if image else ""


def where(r):
    """'Trades Hall, Carlton': the venue (only ever a well-known one, see venues.py) and the suburb."""
    return ", ".join(filter(None, [r.get("venue", ""), r["place"]]))


def times(r):
    start, end = r["start"], r["end"]
    ends_later = end and end[:10] != start[:10]
    until = f"{date.fromisoformat(end[:10]).day} {date.fromisoformat(end[:10]):%b}" if ends_later else ""
    if is_all_day(r):
        return f"Until {until}" if until else "See page for time"
    result = clock(start)
    if end and len(end) == 16:
        result += f" to {clock(end)}"
    if r["state"] in ("QLD", "SA", "NT", "WA"):
        result += f" {r['state']} time"  # times are local to the event; these differ from Melbourne
    return f"{result}, {until}" if until else result


def clock(value):
    moment = datetime.fromisoformat(value)
    return moment.strftime("%I:%M%p").lstrip("0").lower().replace(":00", "")


def key_rows():
    rows = sorted(recfile.read(Path(__file__).parent / "dates.rec"), key=lambda r: r["start"])
    span = lambda r: long_date(r["start"]) + (f" to {long_date(r['end'])}" if r["end"] else "")
    about = lambda r: (escape(r["about"]) + (f' <a href="{escape(r["more"])}">More</a>' if r["more"] else "")) if r["about"] else ""
    return [f"<tr><td>{span(r)}</td><td>{escape(r['label'])}</td><td>{KINDS[r['kind']]}</td><td>{about(r)}</td>"
            f"<td>{'Victoria' if r['state'] == 'VIC' else 'Australia'}</td>"
            f'<td><a href="{escape(r["source"])}">{escape(r["source"].split("//")[-1].split("/")[0])}</a></td></tr>'
            for r in rows]


def score_fields(pid, status, watched, browser=None):
    """The readability score as it appears in sources.json (the site-admins page shows the same)."""
    level, why = accessibility(pid, status, watched, browser)
    return {"accessibility": level, "score": LIGHTS[level], "score_why": why,
            "real_browser": (browser or {}).get(pid, "not tried")}


def sources_data(status, watched, now, browser=None):
    """docs/sources.json: every events page this project knows, for other scrapers to reuse.
    human_url is the page a person opens; our_url is what is fetched (often the same page).
    our_access is how it is read: "iCal feed", "schema.org data", "page layout", or for a page
    with no reader "watched" / "link only". needs_browser: our_url refuses plain requests.
    local_only: it loads from the maintainer's computer but refuses GitHub's servers (read locally).
    accessibility / score / score_why: how easy the page is for a polite bot (green, yellow, red,
    grey), worked out by the same code as the table on the site-admins page."""
    status = {s["source"]: s for s in status}
    sources = []
    for key, (name, pid, _) in SOURCES.items():
        url, how = METHODS[key]
        s = status.get(key, {})
        sources.append({"id": key, "name": name, "party": pid, "party_name": PARTIES[pid]["name"],
                        "lean": PARTIES[pid]["lean"], "human_url": HUMAN_PAGE.get(key, url),
                        "our_url": url, "our_access": ACCESS[key],
                        "needs_browser": needs_browser(url), "local_only": needs_local(url), "method": how,
                        "last_ok": s.get("last_ok", ""), "error": s.get("error", ""),
                        **score_fields(pid, status, watched, browser)})
    read = {pid for _, pid, _ in SOURCES.values()}
    for pid, p in PARTIES.items():
        if p["events_url"] and pid not in read:
            sources.append({"id": pid, "name": p["name"], "party": pid, "party_name": p["name"],
                            "lean": p["lean"], "human_url": p["events_url"], "our_url": p["events_url"],
                            "our_access": ("behind a login" if behind_wall(p["events_url"]) else
                                           "watched" if p["empty_text"] else "link only"),
                            "needs_browser": needs_browser(p["events_url"]), "local_only": needs_local(p["events_url"]),
                            "method": f"Page text {p['empty_text']!r} means no events." if p["empty_text"] else "",
                            "last_ok": "", "error": "", "status": watched.get(pid, ""),
                            **score_fields(pid, status, watched, browser)})
    return json.dumps({"generated": now.isoformat(timespec="minutes"), "sources": sources},
                      indent=2, ensure_ascii=False) + "\n"


SITE_URL = "https://mofosyne.github.io/auspol-calendar/"
SITE_NAME = "Political events, Australia"


def feeds_list(status, watched, now):
    """The pointer list published as docs/feeds.json and docs/feeds.opml: this site's own feeds, and
    the events pages (and iCal feeds, where there is one) of the groups it follows. Meant to be
    copied: a group can publish the same shape next to its own events, so a crawler can start at any
    one and walk to the others."""
    ours = [{"title": f"{SITE_NAME}: {label}", "url": f"{SITE_URL}events-{state.lower()}.ics", "type": "text/calendar"}
            for state, label in [("all", "all of Australia"), *STATES.items()]]
    ours += [{"title": f"{SITE_NAME}: right-leaning groups", "url": f"{SITE_URL}events-right.ics", "type": "text/calendar"},
             {"title": f"{SITE_NAME}: every event as JSON", "url": f"{SITE_URL}events.json", "type": "application/json"}]
    follows = []
    for src in json.loads(sources_data(status, watched, now))["sources"]:
        if not src["human_url"] or src["our_access"] == "behind a login":
            continue  # a social page is linked on the calendar, but isn't a feed to pass on
        feed = src["our_url"] if src["our_access"] == "iCal feed" else ""
        follows.append({"name": src["party_name"], "url": src["human_url"], **({"feed": feed} if feed else {})})
    follows = list({f["url"]: f for f in follows}.values())
    return {"name": SITE_NAME, "url": SITE_URL, "generated": now.isoformat(timespec="minutes"),
            "feeds": ours, "follows": follows}


def feeds_json(status, watched, now):
    return json.dumps(feeds_list(status, watched, now), indent=2, ensure_ascii=False) + "\n"


def feeds_opml(status, watched, now):
    """The same list as OPML 2.0, the outline format podcast apps already read and write. Feeds are
    type="text/calendar" outlines (OPML leaves the type open); a group with no feed is a plain link."""
    data = feeds_list(status, watched, now)
    q = lambda text: escape(text, quote=True)
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<opml version="2.0">', "<head>",
             f"<title>{q(data['name'])}</title>", f"<dateModified>{now:%a, %d %b %Y %H:%M:%S %z}</dateModified>",
             "</head>", "<body>", '<outline text="Our feeds">']
    lines += [f'<outline type="{f["type"]}" text="{q(f["title"])}" url="{q(f["url"])}"/>' for f in data["feeds"]]
    lines += ["</outline>", '<outline text="Groups we follow">']
    for f in data["follows"]:
        if f.get("feed"):
            lines.append(f'<outline type="text/calendar" text="{q(f["name"])}" url="{q(f["feed"])}" htmlUrl="{q(f["url"])}"/>')
        else:
            lines.append(f'<outline type="link" text="{q(f["name"])}" url="{q(f["url"])}"/>')
    lines += ["</outline>", "</body>", "</opml>"]
    return "\n".join(lines) + "\n"


SEARCH_ORDER = ["Collecting events", "Read, nothing upcoming", "Not read yet", "Read failed", "Page lists no events",
                "Page may list events", "Check by hand", "Behind a login", "No events page found", "Not looked at yet"]


# The top bar shared by the calendar, "How events are collected" and "For site admins".
SITE_PAGES = [("calendar", "./", "Calendar"), ("groups", "groups.html", "Groups"), ("poster", "poster.html", "Local poster"), ("sources", "sources.html", "How events are collected"),
              ("admins", "for-site-admins.html", "For site admins")]
SITE_NAV_CSS = """nav.site { display: flex; flex-wrap: wrap; gap: .25rem 1rem; align-items: baseline; margin: 0 0 1rem;
  padding: .4rem 0; border-bottom: 1px solid var(--line, #ddd); font-size: .95rem; }
nav.site a { color: inherit; text-decoration: none; padding: .1rem 0; border-bottom: 2px solid transparent; }
nav.site a:hover { border-bottom-color: var(--muted, #888); }
nav.site a[aria-current] { font-weight: 700; border-bottom-color: currentColor; }
nav.site .gh { margin-left: auto; color: var(--muted, #595959); }
.light { font-weight: 600; white-space: nowrap; }
.light.green { color: light-dark(#1b7f3b, #5fd07f); }
.light.yellow { color: light-dark(#8a6500, #f2c230); }
.light.red { color: light-dark(#c62828, #ef7070); }
.light.grey { color: var(--muted, #595959); }
td img.logo { height: 1.4rem; width: 1.4rem; object-fit: contain; vertical-align: middle; border-radius: 3px; }"""


def site_nav(current):
    """The top bar: every page of the site, with the current one marked."""
    links = "".join(f'<a href="{href}"{" aria-current=\"page\"" if key == current else ""}>{label}</a>'
                    for key, href, label in SITE_PAGES)
    return (f'<nav class="site" aria-label="Site">{links}'
            '<a class="gh" href="https://github.com/mofosyne/auspol-calendar">Source on GitHub</a></nav>')


def named(pid):
    """A party or group's name, with its logo beside it if there is one (the sources page)."""
    image = logo(pid)
    img = f'<img class="logo" src="{image}" alt="" loading="lazy"> ' if image else ""
    return f"{img}{escape(PARTIES[pid]['name'])}"


def search_status(pid, status, watched, upcoming):
    """(category, detail) saying how the search for one group's events is going."""
    detail = party_state(pid, status, watched)
    key = READ_BY.get(pid)
    if key:
        failed = status.get(key, {}).get("error")
        if not failed and not status.get(key, {}).get("last_ok"):  # a reader that has never run here
            browser = " (needs a browser window)" if needs_browser(METHODS[key][0]) else ""
            return "Not read yet", "Reader written, not run yet" + browser
        return ("Read failed" if failed else "Collecting events" if upcoming else "Read, nothing upcoming"), detail
    p = PARTIES[pid]
    if pid in watched:
        state = watched[pid]
        category = {"no events listed": "Page lists no events", "page has changed, may list events": "Page may list events",
                    "behind a login": "Behind a login"}.get(state, "Check by hand")
        if category == "Check by hand" and needs_browser(p["events_url"]):
            detail += " (needs a browser window)"
        return category, detail
    return ("No events page found" if p["checked"] else "Not looked at yet"), detail


# Examples shown on the site-admins page. Tests read them back with the same code that reads real
# feeds and pages, so what admins copy is known to work.
EXAMPLE_ICAL = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Example Group//Events//EN
X-WR-CALNAME:Example Group events
BEGIN:VEVENT
UID:renters-forum-2027-03-01@example.org
DTSTAMP:20261201T000000Z
DTSTART:20270301T073000Z
DTEND:20270301T093000Z
SUMMARY:Renters' rights forum
LOCATION:Fitzroy VIC
URL:https://example.org/events/renters-forum
END:VEVENT
END:VCALENDAR"""

EXAMPLE_JSONLD = """<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "Event",
  "name": "Renters' rights forum",
  "startDate": "2027-03-01T18:30:00+11:00",
  "endDate": "2027-03-01T20:30:00+11:00",
  "eventStatus": "https://schema.org/EventScheduled",
  "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
  "location": {
    "@type": "Place",
    "name": "Fitzroy Town Hall",
    "address": {
      "@type": "PostalAddress",
      "addressLocality": "Fitzroy",
      "addressRegion": "VIC",
      "addressCountry": "AU"
    }
  },
  "url": "https://example.org/events/renters-forum"
}
</script>"""

EXAMPLE_LINK = """<link rel="alternate" type="text/calendar" title="Our events" href="https://example.org/events.ics">"""
EXAMPLE_FEEDS_JSON = """{
  "name": "Example Renters' Union",
  "url": "https://example.org/",
  "feeds": [
    {"title": "Our events", "url": "https://example.org/events.ics", "type": "text/calendar"}
  ],
  "follows": [
    {"name": "Another group we work with", "url": "https://example.net/events", "feed": "https://example.net/events.ics"},
    {"name": "A group with no feed", "url": "https://example.com/whats-on"}
  ]
}"""
EXAMPLE_OPML = """<?xml version="1.0" encoding="UTF-8"?>
<opml version="2.0">
<head><title>Example Renters' Union</title></head>
<body>
<outline text="Our feeds">
<outline type="text/calendar" text="Our events" url="https://example.org/events.ics"/>
</outline>
<outline text="Groups we follow">
<outline type="text/calendar" text="Another group we work with" url="https://example.net/events.ics" htmlUrl="https://example.net/events"/>
<outline type="link" text="A group with no feed" url="https://example.com/whats-on"/>
<outline type="include" text="A friendly group's own list" url="https://example.net/feeds.opml"/>
</outline>
</body>
</opml>"""
EXAMPLE_HTML = """<article>
  <h3><a href="/events/renters-forum">Renters' rights forum</a></h3>
  <p>
    <time datetime="2027-03-01T18:30+11:00">Monday 1 March 2027, 6:30pm</time>
    to <time datetime="2027-03-01T20:30+11:00">8:30pm</time>
  </p>
  <p>Fitzroy, VIC</p>
</article>"""


ACCESS_ORDER = ["Open: iCal feed", "Open: schema.org data", "Open: page layout", "Open: page loads",
                "Needs a browser window", "Needs a local run", "Blocks bots", "Couldn't read it", "Behind a login", "No events page found", "Not looked at yet"]


LIGHTS = {"Open: iCal feed": "green", "Open: schema.org data": "green", "Open: page layout": "green",
          "Open: page loads": "yellow", "Needs a browser window": "yellow", "Needs a local run": "yellow", "Blocks bots": "red", "Couldn't read it": "red",
          "Behind a login": "red", "No events page found": "red", "Not looked at yet": "grey"}
LIGHT_WORDS = {"green": "Green", "yellow": "Yellow", "red": "Red", "grey": "Not scored"}


def light(level):
    """Traffic-light score for an accessibility level, as a coloured dot plus its word."""
    colour = LIGHTS[level]
    return f'<span class="light {colour}"><span aria-hidden="true">\u25cf</span> {LIGHT_WORDS[colour]}</span>'


def accessibility(pid, status, watched, browser=None):
    """(level, note): how easy it is for a polite bot to read this group's events page."""
    level, why = _accessibility(pid, status, watched)
    tried = (browser or {}).get(pid)
    if tried == "blocked" and level == "No events page found":  # the site's own bot check hides whatever is there
        return "Blocks bots", "The website puts up a bot check, even in a real browser window, so we can't see whether it has events."
    if tried and level in ("Blocks bots", "Couldn't read it", "Needs a browser window"):
        if tried == "works":
            return "Needs a browser window", why.rstrip(".") + ". A real browser window gets in."
        if tried == "blocked":
            return "Blocks bots", why.rstrip(".") + ". Still blocked in a real browser window."
    return level, why


def _accessibility(pid, status, watched):
    p = PARTIES[pid]
    key = READ_BY.get(pid)
    if key:
        url = METHODS[key][0]
        if needs_browser(url):
            return "Needs a browser window", f"Refuses plain requests. Read as {ACCESS[key]} once a browser is open."
        if needs_local(url):
            return "Needs a local run", "Loads from the maintainer's computer but not from GitHub's servers, so it is read when the maintainer runs the update locally."
        if status.get(key, {}).get("error"):
            return "Couldn't read it", "Last read failed."
        return f"Open: {ACCESS[key]}", "Read every day."
    if p["events_url"]:
        if behind_wall(p["events_url"]):
            return "Behind a login", "On a social network. Linked, never requested."
        if needs_browser(p["events_url"]):
            return "Needs a browser window", "Refuses plain requests."
        state = watched.get(pid, "")
        if state == "blocked by a bot check":
            return "Blocks bots", "A bot check or block that we never try to get around. Check it by hand."
        if state == "check by hand":
            return "Couldn't read it", "Blocks bots, or draws the list with JavaScript."
        if state:
            return "Open: page loads", "We can fetch it, but it has no readable list of events (or none right now)."
        return "Not looked at yet", "Not fetched yet."
    return ("No events page found", "Nothing public to link to.") if p["checked"] else ("Not looked at yet", "")


def admin_page(now, status=(), watched=None, rows=(), browser=None):
    """docs/for-site-admins.html: how a party or group can make its events easy for us to read."""
    status = {s["source"]: s for s in status}
    watched = watched or {}
    graded = {pid: accessibility(pid, status, watched, browser) for pid in PARTIES}
    tally = " · ".join(f"{lvl}: {n}" for lvl in ACCESS_ORDER if (n := sum(1 for l, _ in graded.values() if l == lvl)))
    table = "".join(
        f"<tr><td>{named(pid)}</td><td>{light(lvl)}</td><td>{escape(lvl)}</td><td>{escape(note)}</td></tr>"
        for pid, (lvl, note) in sorted(graded.items(), key=lambda kv: (ACCESS_ORDER.index(kv[1][0]), PARTIES[kv[0]]["name"])))
    return f"""<!DOCTYPE html>
<html lang="en-AU">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>For site admins | Political events, Australia</title>
<link rel="icon" href="logo.svg" type="image/svg+xml">
<style>
:root {{ color-scheme: light dark; --muted: light-dark(#595959, #a8a8a8); --line: light-dark(#ddd, #3c3c3c); }}
body {{ font: 1rem/1.5 system-ui, sans-serif; max-width: 46rem; margin: 0 auto; padding: 1rem; }}
.muted {{ color: var(--muted); }}
code {{ background: light-dark(#f0f0f0, #2a2a2a); padding: 0 .25em; border-radius: 3px; }}
li {{ margin-bottom: .4rem; }}
h3 {{ margin: 1.4rem 0 .2rem; font-size: 1.05rem; }}
.learn {{ font-size: .9rem; color: var(--muted); margin: .2rem 0 .6rem; }}
details {{ margin: .4rem 0 1rem; border: 1px solid var(--line); border-radius: 6px; padding: .3rem .8rem; }}
summary {{ cursor: pointer; font-weight: 600; padding: .2rem 0; }}
pre {{ overflow-x: auto; background: light-dark(#f6f6f6, #222); padding: .6rem .8rem; border-radius: 4px; font-size: .82rem; line-height: 1.4; }}
pre code {{ background: none; padding: 0; }}
table {{ border-collapse: collapse; width: 100%; font-size: .88rem; }}
th, td {{ text-align: left; vertical-align: top; padding: .35rem .5rem; border-bottom: 1px solid var(--line); }}
th {{ color: var(--muted); font-weight: 600; }}
{SITE_NAV_CSS}
</style>
</head>
<body>
{site_nav("admins")}
<h1>For site admins</h1>
<p class="muted">Page built {now:%-d %B %Y}. If you run a party's or group's website and saw <code>auspol-calendar</code> in your logs, this is who we are and how you can make this easier for both of us.</p>

<h2>Who we are</h2>
<p>A free, non-commercial calendar of political events across Australia, so people can see what is on near them in one place. It is made with AI help and is not affiliated with any party or group. Each event links back to your own page, which stays the canonical one.</p>
<p>We read your events page once a day if we have a reader for it, or about once a week if we only check it for changes, one request a second, with the user agent <code>auspol-calendar/1.0</code> and a link to this project. We keep only the title, time, suburb, state and link of each event. We leave out street addresses, contact details and meeting links.</p>

<h2>What makes your events easy to share</h2>
<p>Pick whichever is easiest for you. From lightest for you and us, to heaviest:</p>

<h3>1. A public iCal feed</h3>
<p>An <code>.ics</code> address, linked from your events page, that anyone can subscribe to. It is the best option: we read it with one request, and so can every calendar app. A public Google Calendar already has one.</p>
<p class="learn">Learn more: <a href="https://en.wikipedia.org/wiki/ICalendar">iCalendar on Wikipedia</a> · <a href="https://datatracker.ietf.org/doc/html/rfc5545">the spec (RFC 5545)</a> · <a href="https://support.google.com/calendar/answer/37083">make a Google Calendar public</a> · <a href="https://icalendar.org/validator.html">check your feed</a></p>
<details><summary>Example feed</summary>
<pre><code>{escape(EXAMPLE_ICAL)}</code></pre>
<p class="muted">Times in UTC (the trailing <code>Z</code>) are the simplest to get right. 07:30 UTC is 6:30pm in Melbourne during daylight saving. Keep <code>UID</code> the same for an event for good, so calendars update it instead of duplicating it. Suburb and state are enough for <code>LOCATION</code>.</p></details>

<h3>2. schema.org <code>Event</code> data on your events page</h3>
<p>A small block of JSON in the page that tells search engines, and us, exactly what each event is. Humanitix, Eventbrite and many event plugins already add it. If you build your own page, add one block per event.</p>
<p class="learn">Learn more: <a href="https://schema.org/Event">schema.org/Event</a> · <a href="https://developers.google.com/search/docs/appearance/structured-data/event">Google's guide to event data</a> · <a href="https://en.wikipedia.org/wiki/JSON-LD">JSON-LD on Wikipedia</a> · <a href="https://validator.schema.org/">check your page</a></p>
<details><summary>Example event</summary>
<pre><code>{escape(EXAMPLE_JSONLD)}</code></pre>
<p class="muted"><code>startDate</code> and <code>endDate</code> carry the time zone offset, so there is no doubt about the time. The suburb and state are all we need from <code>address</code>: leave out the street. Use <code>"eventStatus": "https://schema.org/EventCancelled"</code> for a cancelled event instead of deleting it.</p></details>

<h3>3. A plain events page</h3>
<p>If neither is possible, a page where each event's title, date, time and suburb are written in the page itself (not drawn only by JavaScript or an embedded widget) is still readable. Marking the date up with a <code>&lt;time&gt;</code> element helps a lot.</p>
<p class="learn">Learn more: <a href="https://developer.mozilla.org/en-US/docs/Web/HTML/Element/time">the <code>&lt;time&gt;</code> element on MDN</a> · <a href="https://en.wikipedia.org/wiki/Structured_data">structured data on Wikipedia</a></p>
<details><summary>Example event</summary>
<pre><code>{escape(EXAMPLE_HTML)}</code></pre></details>

<h3>4. Help other tools find your events, and each other</h3>
<p>This one is in addition to 1 to 3, not instead of them. Calendar apps and personal crawlers can already read a feed, but they have to be told where it is, and nothing yet tells them about the other groups nearby. Podcasts solved this with a feed link on every show page and lists of feeds that apps swap. Two small habits give events the same thing. This is a proposal, in use on this site only so far: if it helps you, copy it, and tell us what to change.</p>
<p><strong>Link your feed from every page.</strong> One line in the <code>&lt;head&gt;</code>, so a tool that finds any page of yours can find your feed.</p>
<details><summary>Example link</summary>
<pre><code>{escape(EXAMPLE_LINK)}</code></pre></details>
<p><strong>Publish a list of feeds next to it</strong> at <code>/feeds.json</code> (or <code>/feeds.opml</code>). It has your own feeds, and the feeds or events pages of other groups you would point people to: partners, allies, the local branch. A tool that reads yours can follow those, and theirs in turn. We publish ours at <a href="feeds.json">feeds.json</a> and <a href="feeds.opml">feeds.opml</a>, built from the same list as <a href="sources.html">the sources page</a>.</p>
<p class="learn">Learn more: <a href="https://en.wikipedia.org/wiki/OPML">OPML on Wikipedia</a> · <a href="http://opml.org/spec2.opml">the OPML 2.0 spec</a> (its <code>include</code> type is what lets one list pull in another) · <a href="https://en.wikipedia.org/wiki/Web_feed">web feeds on Wikipedia</a></p>
<details><summary>Example feeds.json</summary>
<pre><code>{escape(EXAMPLE_FEEDS_JSON)}</code></pre>
<p class="muted"><code>follows</code> is optional, and so is <code>feed</code> inside it: a group with no feed is just a link. Only list groups you would be happy to send your own members to.</p></details>
<details><summary>The same list as OPML</summary>
<pre><code>{escape(EXAMPLE_OPML)}</code></pre>
<p class="muted">OPML is the format podcast apps already import and export. The <code>type</code> of an outline is open in the spec, so feeds use <code>text/calendar</code>; a <code>type="include"</code> outline points at another list.</p></details>

<h3>A few other things that help</h3>
<ul>
<li><strong>Don't put a bot wall in front of the events page.</strong> A "checking your browser" page or a hard block (some Cloudflare settings) locks us out, and we never try to get around one. See the next section for protecting your site without that.</li>
<li><strong>Give an end time and a suburb and state</strong>, not just a start time. We don't want street addresses.</li>
<li><strong>Say when there is nothing on</strong> ("No upcoming events"), so we can tell a quiet month from a broken page.</li>
<li><strong>Say which events are open to the public.</strong> We list what a member of the public would want to know and could attend, and skip events described as members only.</li>
<li><strong>Keep event addresses stable</strong>, so a link in someone's calendar keeps working.</li>
</ul>

<h2 id="accessibility">How readable is each party's and group's events page?</h2>
<p class="lights"><span class="light green">\u25cf Green</span> a bot can read the events with no fuss. <span class="light yellow">\u25cf Yellow</span> the page loads but has no list we can read, or it needs a real browser window. <span class="light red">\u25cf Red</span> the site blocks bots (we never get around that), we can't read it, it is behind a login, or we found no events page. Groups we haven't looked at yet aren't scored.</p>
<p>Where each group stands today, best first. This is the page a polite bot sees, not how good your site is for people. If your group is in the lower rows, the sections above are the quickest fixes. {escape(tally)}.</p>
<table>
<tr><th>Party or group</th><th>Score</th><th>Level of access</th><th>Why</th></tr>
{table}
</table>

<h2>Keeping abusive bots out without locking out polite ones</h2>
<p>Bot floods are a real problem, and protecting your site is reasonable. These keep the damage down while still letting a once-a-week reader through:</p>
<ul>
<li><strong>Limit by request rate, not by who is asking</strong> (<a href="https://en.wikipedia.org/wiki/Rate_limiting">rate limiting</a>). A rule like "no more than N requests a minute from one address" stops a flood and doesn't touch a visitor that makes a handful of requests a week. Blocking whole categories of "bots" catches the polite ones too.</li>
<li><strong>Protect the expensive parts and leave the events page open.</strong> Challenges and blocks belong on logins, search, forms and anything that writes data. If your firewall allows it, add an exception (a "skip" rule) for the events page and the feed.</li>
<li><strong>Serve the events page and feed from a cache</strong> (a <a href="https://en.wikipedia.org/wiki/Content_delivery_network">CDN</a> does this for you). A public events page or <code>.ics</code> file that a CDN or static file serves costs your site almost nothing per request, so even a flood can't hurt it. Generating the feed as a static file is the cheapest option.</li>
<li><strong>Name the good bots you allow.</strong> A user agent that carries a link to a page like this one (ours does) lets you see who is polite and allow them, and ignore the rest.</li>
<li><strong>Ask for what you can't give.</strong> If you must keep a challenge on the events page, tell us (see below) and we'll link to your page and leave it to a person.</li>
</ul>

<h2>What we won't do</h2>
<ul>
<li>Get past a block, a login or a "prove you're human" check. If we can't read your page we link to it and say so.</li>
<li>Read events that sit behind a login, such as most Facebook event pages. We link to them and say they are behind a login.</li>
<li>Republish personal details, or send more than a request a second.</li>
</ul>

<h2>Tell us</h2>
<p>To share a feed, fix a wrong or missing event, or ask us to stop listing your group, <a href="https://github.com/mofosyne/auspol-calendar/issues">open an issue on GitHub</a>. We'll remove a group on request. What we read for each group, and how, is on the <a href="sources.html">collection page</a> and in <a href="sources.json">sources.json</a>.</p>
</body>
</html>
"""


def sources_page(status, watched, now, manual_count, rows=()):
    """docs/sources.html: what is read, from where, how, and how it went last time.
    rows are the events, used to count each group's upcoming ones."""
    status = {s["source"]: s for s in status}
    today = now.date().isoformat()
    upcoming = {}
    for r in rows:
        if r["start"][:10] >= today:
            upcoming[r["party"]] = upcoming.get(r["party"], 0) + 1
    found = {pid: search_status(pid, status, watched, upcoming.get(pid, 0)) for pid in PARTIES}
    tally = {c: sum(1 for cat, _ in found.values() if cat == c) for c in SEARCH_ORDER}
    summary = " · ".join(f"{c}: {n}" for c, n in tally.items() if n)
    overview = [
        f"<tr><td>{named(pid)}</td><td>{PARTIES[pid]['kind'].title()}</td>"
        f"<td>{escape(LEANS[PARTIES[pid]['lean']])}</td><td>{escape(cat)}</td>"
        f"<td>{upcoming.get(pid, 0) or ''}</td><td>{escape(detail)}</td></tr>"
        for pid, (cat, detail) in sorted(found.items(), key=lambda kv: (SEARCH_ORDER.index(kv[1][0]),
                                                                       -upcoming.get(kv[0], 0), PARTIES[kv[0]]["name"]))
    ]
    link = lambda url: f'<a href="{escape(url)}">{escape(url.split("//")[-1].rstrip("/"))}</a>'

    read = []
    for key, (name, pid, _) in SOURCES.items():
        url, how = METHODS[key]
        s = status.get(key, {})
        result = (f'<span class="bad">Failed: {escape(s["error"])}</span>' if s.get("error")
                  else f"OK, {long_date(s['last_ok'])}" if s.get("last_ok") else "Not read yet")
        read.append(f"<tr><td>{escape(name)}</td><td>{named(pid)}</td><td>{link(HUMAN_PAGE.get(key, url))}</td><td>{link(url)}</td>"
                    f"<td>{escape(ACCESS[key])}</td><td>{escape(how)}</td><td>{result}</td></tr>")

    watch, missing = [], []
    for pid, p in PARTIES.items():
        if pid in READ_BY:
            continue
        if p["events_url"]:
            how = ("On a social network that needs a login. Linked, never requested. Check it by hand." if behind_wall(p["events_url"]) else
                   f"Checked weekly for the words \u201c{escape(p['empty_text'])}\u201d; if they go, the page "
                   "is flagged as maybe listing events." if p["empty_text"] else "Linked only. Check it by hand.")
            if needs_browser(p["events_url"]):
                how += " Refuses plain requests: read only when the maintainer runs it with a browser window."
            watch.append(f"<tr><td>{named(pid)}</td><td>{link(p['events_url'])}</td><td>{how}</td>"
                         f"<td>{escape(party_state(pid, status, watched))}</td></tr>")
        else:
            missing.append(f"<li>{escape(p['name'])}: {escape(party_state(pid, status, watched))}</li>")

    return f"""<!DOCTYPE html>
<html lang="en-AU">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>How events are collected | Political events, Australia</title>
<link rel="icon" href="logo.svg" type="image/svg+xml">
<style>
:root {{ color-scheme: light dark; --muted: light-dark(#595959, #a8a8a8); --line: light-dark(#ddd, #3c3c3c); }}
body {{ font: 1rem/1.45 system-ui, sans-serif; max-width: 70rem; margin: 0 auto; padding: 1rem; }}
table {{ border-collapse: collapse; width: 100%; font-size: .9rem; }}
th, td {{ text-align: left; vertical-align: top; padding: .4rem .5rem; border-bottom: 1px solid var(--line); }}
th {{ color: var(--muted); font-weight: 600; }}
td a {{ overflow-wrap: anywhere; }}
.bad {{ color: light-dark(#c62828, #ef7070); font-weight: 600; }}
.muted {{ color: var(--muted); }}
{SITE_NAV_CSS}
</style>
</head>
<body>
{site_nav("sources")}
<h1>How events are collected</h1>
<p class="muted">Page built {now:%-d %B %Y, %-I:%M%p}, Melbourne time. Generated from the same code that collects the events
(<a href="https://github.com/mofosyne/auspol-calendar">source on GitHub</a>).</p>

<h2 id="status">Search status</h2>
<p>How the search for each party's and group's events is going. {escape(summary)}. Many are quiet at this time of year, so "nothing upcoming" doesn't mean a reader is broken.</p>
<table><thead><tr><th>Party or group</th><th>Kind</th><th>Lean</th><th>Search status</th><th>Upcoming events</th><th>Details</th></tr></thead>
<tbody>{"".join(overview)}</tbody></table>

<h2>Read automatically</h2>
<p>These official pages are read once a day, or once a week where we only watch them for changes (and when the maintainer runs it by hand). Only the title, time, suburb, state and link of each event are kept: no street addresses or contact details.</p>
<p>Each source has two addresses. The <strong>human page</strong> is the events page the group built for people, and it is the canonical one: it is what the calendar links to, and where to go to check or correct anything. <strong>What we fetch</strong> is whatever is lightest and steadiest to read, often the same page, but sometimes a feed or structured data behind it (an iCal calendar, a page's schema.org data). Both are listed for other tools in <a href="sources.json">sources.json</a> as <code>human_url</code> and <code>our_url</code>.</p>
<table><thead><tr><th>Source</th><th>Party or group</th><th>Human page (canonical)</th><th>What we fetch</th><th>How</th><th>Method</th><th>Last read</th></tr></thead>
<tbody>{"".join(read)}</tbody></table>

<h2>Watched, not read</h2>
<p>Events pages with no reader yet. Their events aren't on the calendar.</p>
<table><thead><tr><th>Party or group</th><th>Page</th><th>Method</th><th>Last result</th></tr></thead>
<tbody>{"".join(watch)}</tbody></table>

<h2>No events page</h2>
<ul>{"".join(missing)}</ul>

<h2 id="dates">Key dates</h2>
<p>Shown on the calendar to help see which days events may be aimed at. Each comes from the source linked; dates not yet published (Victorian sitting days for the new Parliament, the Victorian Budget, council by-elections) are added when they are.</p>
<table><thead><tr><th>Date</th><th>What</th><th>Kind</th><th>About</th><th>Where</th><th>Source</th></tr></thead>
<tbody>{"".join(key_rows())}</tbody></table>

<h2>Added by hand</h2>
<p>{manual_count} event{"" if manual_count == 1 else "s"} added by hand from official pages (<code>manual.rec</code>).</p>

<h2>Download the events</h2>
<p>Every event in the calendar, including past ones: <a href="events.csv">events.csv</a> (opens in a spreadsheet) and <a href="events.json">events.json</a>. <code>first_seen</code> and <code>last_seen</code> are the dates a weekly collection first and last found the event. Organisers can change or cancel an event after we collect it, so check the original link before you go.</p>

<h2>Map locations</h2>
<p>Each suburb is looked up once with <a href="https://nominatim.openstreetmap.org/">OpenStreetMap Nominatim</a> and saved. Pins mark the suburb, not the venue.</p>

<h2>Being polite to these sites</h2>
<p>Run a party's or group's site? <a href="for-site-admins.html">This page is for you</a>: how to make your events easy to share, and how to ask us to stop.</p>
<ul>
<li>One collection a week, plus manual runs. Changes to the calendar's own code rebuild the page without contacting any site.</li>
<li>One request a second, with a user agent that names this calendar and links to its source.</li>
<li>Event pages are opened only where the listing lacks something the calendar needs, as described above.</li>
</ul>
</body>
</html>
"""
