"""One function per official source: fetch(get, today) -> list of event dicts.

get(url) returns a parsed page. Event dates are Melbourne local time:
"2027-01-20T18:30" for a timed event, "2027-01-20" for an all-day one.
Only title, time, suburb, state and link are kept. No street addresses or contacts.
state is a code from STATES, "online", or "" if the page doesn't say.
"""
import copy
import html
import json
import os
import re
from datetime import date, datetime, timedelta
from urllib.parse import parse_qs, urljoin, urlparse
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

import venues

CLOCK = r"\d{1,2}:\d{2} ?[apAP][mM]"

# Sites that turn plain requests away. `python update.py --browser` reads them through a real
# browser window (see browser.py). Without --browser they are skipped and their last result kept.
BROWSER_HOSTS = ("citizensparty.org.au", "eventbrite.com.au", "trybooking.com", "melbournefoe.org.au")


# Social networks keep events behind a login. We link to them but never request them: the card
# says "behind a login" so such a group doesn't look like one with nothing on.
WALL_HOSTS = ("facebook.com", "fb.com", "instagram.com", "x.com", "twitter.com", "linkedin.com", "tiktok.com")


def behind_wall(url):
    host = (urlparse(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in WALL_HOSTS)


# NationBuilder sites that turn away GitHub's servers (HTTP 403) but load from the maintainer's own
# computer with the same plain request. Nothing is hidden or worked around: the weekly GitHub run
# just doesn't ask, keeps what it had, and `python update.py` run locally reads them.
LOCAL_ONLY_HOSTS = ("animaljusticeparty.org", "legalisecannabis.org.au", "familyfirstparty.org.au",
                    "davidpocock.com.au")


def needs_local(url):
    host = (urlparse(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in LOCAL_ONLY_HOSTS)


def on_github():
    """True in the weekly GitHub Actions run."""
    return os.environ.get("GITHUB_ACTIONS") == "true"


class NeedsBrowser(Exception):
    """A page that can only be read with `python update.py --browser`, or (needs_local) from the
    maintainer's computer. The run skips it and keeps what it had, and is not counted as failed."""


def needs_browser(url):
    host = (urlparse(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in BROWSER_HOSTS)


def text(node):
    """Visible text on one line, without icon-font characters."""
    return " ".join(re.sub(r"[\ue000-\uf8ff]", "", node.get_text(" ")).split())


def slug(value):
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def stamp(day, clock=None):
    if not clock:
        return day.isoformat()
    time = datetime.strptime(clock.replace(" ", "").upper(), "%I:%M%p").time()
    return datetime.combine(day, time).strftime("%Y-%m-%dT%H:%M")


def parse_date(value):
    """'18 December 2026' or '31 Dec 2026'"""
    day, month, year = value.split()
    return datetime.strptime(f"{day} {month[:3]} {year}", "%d %b %Y").date()


STATES = {"ACT": "Australian Capital Territory", "NSW": "New South Wales", "NT": "Northern Territory",
          "QLD": "Queensland", "SA": "South Australia", "TAS": "Tasmania", "VIC": "Victoria",
          "WA": "Western Australia"}
# Times are kept as local wall-clock time in the event's state ("online" and unknown: Melbourne).
ZONES = {"ACT": "Australia/Sydney", "NSW": "Australia/Sydney", "NT": "Australia/Darwin",
         "QLD": "Australia/Brisbane", "SA": "Australia/Adelaide", "TAS": "Australia/Hobart",
         "VIC": "Australia/Melbourne", "WA": "Australia/Perth"}
STATE_CODE = r"\b(ACT|NSW|NT|QLD|SA|TAS|VIC|WA)\b"
CITIES = {"Melbourne": "VIC", "Geelong": "VIC", "Ballarat": "VIC", "Bendigo": "VIC", "Sydney": "NSW",
          "Newcastle": "NSW", "Wollongong": "NSW", "Brisbane": "QLD", "Perth": "WA", "Adelaide": "SA",
          "Hobart": "TAS", "Canberra": "ACT", "Darwin": "NT"}


def state_of(*texts):
    """A state code from text like 'Fitzroy, VIC 3065', 'Victoria' or 'Sydney', or ''.
    Every text is searched for the strongest clue first: a state code (as written in an
    address, upper case) beats a state's name, which beats a city. So 'Victoria Square'
    in one line doesn't outrank 'Adelaide SA 5000' in the next."""
    texts = [value or "" for value in texts]
    if any(re.search(r"\bonline\b", value, re.I) for value in texts):
        return "online"
    for value in texts:
        code = re.search(STATE_CODE, value)
        if code:
            return code[1]
    for clues in (((name, state) for state, name in STATES.items()), CITIES.items()):
        for clue, state in clues:
            if any(re.search(rf"\b{clue}\b(?! Square| Street| St\b| Park| Market)", value, re.I) for value in texts):
                return state
    return ""


def address_place(lines):
    """('Hamilton', 'NSW') from address lines like 'Hamilton NSW 2303' or 'Level 1/280 Sydney Rd,
    Brunswick VIC 3056': the suburb just before the state code. A line with a postcode wins."""
    for pattern in (rf"(?:^|,)\s*([^,]+?),?\s+{STATE_CODE}\s+\d{{4}}", rf"(?:^|,)\s*([^,]+?),?\s+{STATE_CODE}\b"):
        for line in lines:
            found = re.search(pattern, line)
            if found:
                return found[1].strip(), found[2]
    return "", ""


def suburb(value):
    """'STANWELL PARK' -> 'Stanwell Park'; other case left alone."""
    value = value.strip()
    return value.title() if value.isupper() else value


def event(uid, title, start, url, end="", place="", state="", venue=""):
    """`venue` is only ever a well-known public venue or a name from a group's own public feed: see venues.py."""
    if not place and not state and re.match(r"webinar\b", title, re.I):
        place, state = "Online", "online"
    return dict(uid=uid, title=title, start=start, end=end, place=place, venue=venue, state=state, url=url)


# ---------- Australian Greens (one events listing per state) ----------

GREENS = (
    "https://greens.org.au/events/{}/all"
    "?field_fed-elec=All&field_state-elec=All&field_lga=All&page={}"
)
GREENS_WHEN = re.compile(rf"day (\d{{1,2}} [A-Z][a-z]+),? (\d{{4}})\s+({CLOCK})(.*)")
SHIFT = re.compile(r"\bshift\b|\bset.?up\b|\bpack.?down\b", re.I)


def greens(get, today):
    cards = []
    for state in STATES:
        for number in range(20):
            page = get(GREENS.format(state.lower(), number))
            for heading in page.find_all("h2"):
                link = heading.find("a", href=True)
                if link:
                    cards.append(greens_card(heading, link, state))
            if not any("Next page" in text(a) for a in page.find_all("a")):
                break
    return merge_shifts(cards)


def greens_card(heading, link, state):
    # Climb from the heading to the card that also holds the date.
    card, match = heading, None
    while match is None:
        card = card.parent
        if card is None or len(card.find_all("h2")) > 1:
            raise ValueError(f"no date found for {text(heading)!r}")
        match = GREENS_WHEN.search(text(card))
    day = parse_date(f"{match[1]} {match[2]}")
    place = re.search(rf"([A-Z][A-Za-z' -]+), {STATE_CODE}|(Online)", match[4])
    name = urlparse(link["href"]).path.strip("/")
    title = text(heading)
    # Some titles are only a place ("Springvale"), so add the page name.
    words = [w for w in name.split("-") if len(w) > 3]
    # Only a one-part page name ("paint-for-treaty") says what the event is;
    # paths like "civicrm/event/register" are just the booking system.
    if "/" not in name and words and not any(w in title.lower() for w in words):
        title = f"{name.replace('-', ' ').capitalize()}: {title}"
    return event(
        uid=f"greens-{name}-{day}-{slug(text(heading))}",
        title=title,
        start=stamp(day, match[3]),
        url=urljoin("https://greens.org.au", link["href"]),
        place=suburb(place[1] or place[3]) if place else "",
        state="online" if place and place[3] else state,
    )


def merge_shifts(cards):
    """Volunteer shifts for one event become one entry."""
    groups = {}
    for card in cards:
        groups.setdefault((card["url"], card["start"][:10]), []).append(card)
    events = []
    for (url, day), group in groups.items():
        main = [c for c in group if not SHIFT.search(c["title"])]
        if not main:
            name = urlparse(url).path.strip("/")
            title = name.replace("-", " ").capitalize()
            # Shift times aren't the event's times, so list it as all day.
            main = [event(f"greens-{name}-{day}", title, day, url, place=group[0]["place"], state=group[0]["state"])]
        events += main
    return events


# ---------- Victorian Socialists ----------

VICSOC = "https://www.victoriansocialists.org.au"
VICSOC_LINK = re.compile(r"/events/(\d+)/?$")
VICSOC_WHEN = re.compile(rf"^([A-Z][a-z]{{2}}) (\d{{1,2}} [A-Z][a-z]+)(?: (\d{{4}}))? ?@ ?({CLOCK})$")


def vicsoc(get, today):
    events = {}
    for link in get(f"{VICSOC}/events").find_all("a", href=VICSOC_LINK):
        number = VICSOC_LINK.search(link["href"])[1]
        heading = link.find(["h2", "h3"])
        if heading is None or number in events:
            continue
        when = vicsoc_when(link, number)
        # The suburb is the element after the date (a <p> until December 2026, now not always).
        place = when.find_next_sibling()
        weekday, day_month, year, clock = VICSOC_WHEN.match(text(when)).groups()
        events[number] = event(
            uid=f"vicsoc-{number}",
            title=text(heading),
            start=stamp(find_year(weekday, day_month, year, today), clock),
            url=f"{VICSOC}/events/{number}",
            place=text(place) if place else "",
            state="online" if place and state_of(text(place)) == "online" else "VIC",
        )
    # The listing rarely gives a place; each event's own page links its address to a map.
    for e in events.values():
        if not e["place"]:
            maps = get(e["url"]).find("a", href=re.compile(r"google\.[a-z.]+/maps"))
            suburb_, state = address_place([text(maps)]) if maps else ("", "")
            if suburb_:
                e["place"], e["state"] = suburb_, state
    return list(events.values())


def vicsoc_when(link, number):
    """The date <p>: inside the link, or just outside it on the featured card."""
    node = link
    while node is not None:
        numbers = {VICSOC_LINK.search(a["href"])[1] for a in node.find_all("a", href=VICSOC_LINK)}
        if numbers - {number}:
            break  # climbed into a block that holds other events
        for p in node.find_all("p"):
            if VICSOC_WHEN.match(text(p)):
                return p
        node = node.parent
    raise ValueError(f"no date found for event {number}")


def find_year(weekday, day_month, year, today):
    """The site leaves the year off for this year's dates. The weekday settles it."""
    matches = []
    for y in [int(year)] if year else [today.year - 1, today.year, today.year + 1]:
        try:
            day = parse_date(f"{day_month} {y}")
        except ValueError:
            continue  # 29 Feb
        if day.strftime("%a") == weekday:
            matches.append(day)
    if not matches:
        raise ValueError(f"weekday does not match date: {weekday} {day_month} {year or ''}")
    return min(matches, key=lambda day: abs((day - today).days))


# ---------- Fusion ----------

FUSION = "https://www.fusionparty.org.au"
FUSION_WHEN = re.compile(rf"(\d{{1,2}} [A-Z][a-z]+ \d{{4}}), ({CLOCK})(?: ?[–-] ?({CLOCK}))?")
ADDRESS = re.compile(r"([^,]+), (VIC|NSW|QLD|SA|WA|TAS|ACT|NT),? \d{4}$")


def fusion(get, today):
    events = []
    page = get(f"{FUSION}/events/")
    for article in page.find_all("article"):
        link = article.select_one("h2 a[href]")
        listed = re.search(r"\d{1,2} [A-Z][a-z]+ \d{4}", text(article))
        if not link or not listed:
            continue
        url = urljoin(FUSION, link["href"])
        lines = [text(p) for p in get(url).find_all("p")]
        address = next((m for m in map(ADDRESS.search, lines) if m), None)
        when = next((m for m in map(FUSION_WHEN.search, lines) if m), None)
        day = parse_date(when[1] if when else listed[0])
        start = stamp(day, when[2] if when else None)
        end = stamp(day, when[3]) if when and when[3] else ""
        if end and end <= start:
            end = stamp(day + timedelta(days=1), when[3])  # runs past midnight
        events.append(event(
            uid=f"fusion-{urlparse(url).path.strip('/').split('/')[-1]}",
            title=text(link), start=start, end=end, url=url,
            place=address[1].strip() if address else "",
            state=address[2] if address else state_of(*lines),
        ))
    if not events and "There is nothing to show here yet" not in text(page):
        raise ValueError("no events found, and the page doesn't say there are none: its layout may have changed")
    return events


fusion.may_be_empty = True  # only when the page itself says so, checked above


# ---------- Green Left (also covers Socialist Alliance) ----------

GREENLEFT = "https://www.greenleft.org.au"


def greenleft(get, today):
    events = {}
    for number in range(20):
        page = get(f"{GREENLEFT}/events?page={number}")
        for article in page.find_all("article"):
            link = article.select_one("h3 a[href*='/event/']")
            place = article.find("li")
            if not link:
                continue
            url = urljoin(GREENLEFT, link["href"])
            if url not in events:
                heading = text(article.find_previous("h2"))  # "Friday, December 18, 2026"
                listed = datetime.strptime(heading, "%A, %B %d, %Y").date()
                city = text(place) if place else ""
                state = state_of(city)
                if state in ("", "VIC", "online"):
                    # Victorian (or unclear) events: open the event page for times and suburb.
                    events[url] = greenleft_event(get(url), url, text(link), listed, city)
                else:
                    # Other states: the listing's date and city are enough, and it saves a
                    # request per event ("Muloobinba / Newcastle" -> "Newcastle").
                    path = urlparse(url).path.strip("/").replace("/event/", "-")
                    events[url] = event(f"greenleft-{path}", text(link), listed.isoformat(), url,
                                        place=city.split("/")[-1].strip(), state=state)
        if not any("Next page" in text(a) for a in page.find_all("a")):
            break
    return list(events.values())


def section(heading):
    """Everything after an <h2> up to the next one, as one block to search."""
    block = BeautifulSoup("<div></div>", "html.parser").div
    for node in list(heading.next_siblings):
        if getattr(node, "name", None) == "h2":
            break
        block.append(copy.copy(node))
    return block


def greenleft_event(page, url, title, listed, city=""):
    sections = {text(h): section(h) for h in page.find_all("h2")}
    start, end = stamp(listed), ""
    times = [text(t) for t in sections["When"].find_all("time")] if sections.get("When") else []
    if times:
        # "1:00pm" + "5:00pm Saturday 19 December", or both with dates
        start = greenleft_time(times[0], listed)
        if len(times) > 1:
            end = greenleft_time(times[1], date.fromisoformat(start[:10]))
    place, state = "", ""
    if sections.get("Where"):
        where = sections["Where"]
        # Addresses may be marked up in parts (Drupal's address field): use those if there.
        locality, area = where.select_one(".locality"), where.select_one(".administrative-area")
        lines = [" ".join(x.split()) for x in where.get_text("\n").split("\n")]
        lines = [x for x in lines if x]
        place, state = address_place(lines)
        if locality:
            place = text(locality)
            state = state_of(text(area)) if area else state
        state = state or state_of(*lines)
    state = state or state_of(city)
    path = urlparse(url).path.strip("/").replace("/event/", "-")
    return event(f"greenleft-{path}", title, start, url, end=end if end > start else "", place=place, state=state)


def greenleft_time(value, near):
    clock = re.search(CLOCK, value)
    day = re.search(r"(\d{1,2} [A-Z][a-z]+)", value)
    if day:
        found = parse_date(f"{day[1]} {near.year}")
        if (near - found).days > 180:  # 31 December to 1 January
            found = parse_date(f"{day[1]} {near.year + 1}")
        near = found
    return stamp(near, clock[0] if clock else None)


# ---------- Humanitix host pages (used by several advocacy groups) ----------
# A host page (events.humanitix.com/host/<name>) lists its events as schema.org
# JSON-LD for search engines: an ItemList whose items are Events. We read that,
# not the page layout.
def humanitix(host_url, prefix="humanitix"):
    def fetch(get, today):
        page = get(host_url)
        scripts = page.find_all("script", type="application/ld+json")
        if not scripts:
            raise ValueError("no schema.org data on the host page: its layout changed")
        events = {}
        for script in scripts:
            try:
                data = json.loads(script.string or "")
            except ValueError:
                continue
            for node in ld_events(data):
                e = humanitix_event(node, host_url, prefix)
                if e:
                    events[e["uid"]] = e
        return list(events.values())
    fetch.may_be_empty = True  # a group with nothing on is normal, unlike a party's events page
    return fetch


def ld_events(node):
    """Every Event inside a JSON-LD value (lists, @graph, ItemList items)."""
    if isinstance(node, list):
        for n in node:
            yield from ld_events(n)
    elif isinstance(node, dict):
        kind = node.get("@type")
        kinds = kind if isinstance(kind, list) else [kind]
        if any(isinstance(k, str) and k.endswith("Event") for k in kinds):
            yield node
            return
        for key in ("@graph", "itemListElement", "item", "mainEntity"):
            if key in node:
                yield from ld_events(node[key])


def humanitix_event(node, host_url, prefix="humanitix"):
    status = str(node.get("eventStatus") or "")
    title = " ".join(html.unescape(str(node.get("name") or "")).split())
    if not title or not ld_time(node.get("startDate"), "") or "Cancelled" in status or "Postponed" in status:
        return None
    place, state, venue = "", "", ""
    places = node.get("location")
    for loc in places if isinstance(places, list) else [places]:
        if not isinstance(loc, dict):
            continue
        if "VirtualLocation" in str(loc.get("@type")):
            place, state = place or "Online", state or "online"
            continue
        venue = venue or venues.known_venue(str(loc.get("name") or ""))
        address = loc.get("address")
        if isinstance(address, dict):
            state = state_of(str(address.get("addressRegion") or "")) or state
            place = str(address.get("addressLocality") or "").strip() or place
    url = str(node.get("url") or host_url)
    start = ld_time(node.get("startDate"), state)
    end = ld_time(node.get("endDate"), state)
    return event(f"{prefix}-{slug(urlparse(url).path) or slug(title)}-{start[:10]}", title, start, url,
                 end=end if end > start else "", place=place, state=state, venue=venue)


def ld_time(value, state):
    """'2027-01-20T18:30:00+1100' -> '2027-01-20T18:30', as wall-clock time in the event's state.
    A time with a UTC offset is converted, so an online event listed in Perth time comes out right."""
    m = re.match(r"(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}:\d{2})(?::\d{2})?([+-]\d{2}:?\d{2}|Z)?)?", str(value or ""))
    if not m:
        return ""
    if not m.group(2):
        return m.group(1)
    if m.group(3):
        offset = m.group(3).replace("Z", "+00:00")
        offset = offset if ":" in offset else f"{offset[:3]}:{offset[3:]}"
        moment = datetime.fromisoformat(f"{m.group(1)}T{m.group(2)}{offset}")
        return moment.astimezone(ZoneInfo(ZONES.get(state, ZONES["VIC"]))).strftime("%Y-%m-%dT%H:%M")
    return f"{m.group(1)}T{m.group(2)}"


# ---------- Extinction Rebellion Australia (events page; Victorian events kept) ----------
# Each event is a link holding an <h2> title, a state ("VIC") and a date ("Fri 18 December").
XR = "https://ausrebellion.earth/events/"
XR_WHEN = re.compile(r"\b(Mon|Tue|Wed|Thu|Fri|Sat|Sun) (\d{1,2}) ([A-Z][a-z]+)\b")


def xr(get, today):
    events = {}
    for link in get(XR).find_all("a", href=True):
        heading = link.find("h2")
        when = XR_WHEN.search(text(link))
        if not heading or not when:
            continue
        state = state_of(*[t.strip() for t in link.stripped_strings])
        if state not in ("VIC", "online"):
            continue
        day = find_year(when[1], f"{when[2]} {when[3][:3]}", None, today)
        title = text(heading)
        events[link["href"]] = event(f"xr-{slug(title)}-{day}", title, day.isoformat(), link["href"],
                                     state=state)
    return list(events.values())


# ---------- Gerard Rennick People First (events page, server-rendered) ----------
# A date heading ("Tuesday January 12", no year), then one link row per event holding a kind
# ("Meeting", "Fundraiser"), the title, a time and "venue, suburb, STATE". Branch meetings are
# collected like the rest; hide.txt leaves them off the calendar.
PEOPLE_FIRST = "https://peoplesparty.org.au"
PF_CLOCK = re.compile(CLOCK)


def peoplefirst(get, today):
    events = {}
    day = None
    for node in get(f"{PEOPLE_FIRST}/events").select(".pf-ag-head, a.pf-ag-row[href]"):
        if "pf-ag-head" in node.get("class", []):
            head = re.match(r"([A-Z][a-z]{2})[a-z]* ([A-Z][a-z]{2})[a-z]* (\d{1,2})", text(node.select_one(".d") or node))
            day = find_year(head[1], f"{head[3]} {head[2]}", None, today) if head else None
            continue
        parts = [text(p) for p in node.select(".pf-ag-body > span")]
        when = next((m for m in map(PF_CLOCK.search, parts) if m), None)
        if day is None or len(parts) < 2 or not parts[1]:
            continue
        where = next((p for p in parts[2:] if re.search(STATE_CODE, p)), "")
        place, state = address_place([where.split("·")[0].strip()])
        venue = venues.known_venue(where)
        url = urljoin(PEOPLE_FIRST, node["href"])
        uid = f"pf-{urlparse(url).path.strip('/').split('/')[-1]}-{day}"
        events[uid] = event(uid, parts[1], stamp(day, when[0] if when else None), url,
                            place=place, venue=venue, state=state or ("online" if re.search(r"online", where, re.I) else ""))
    return list(events.values())


# ---------- NationBuilder calendars (Animal Justice Party, Legalise Cannabis, Family First, David Pocock) ----------
# One platform, two page designs. Both list events in `.item-content` blocks:
#  - cards: a link title in <h4>, "Saturday 16 Jan 2027 at 04:00 PM" in <strong>, and the venue in <em>
#    ("The Knox Made in Watson in Watson , Australia": the suburb is what follows the last " in ");
#  - tiles: a big "16 JAN" heading (no year or weekday), the title in <h3>, the time in <h5> and the
#    address in <h5 class="vsmall"> ("... Canterbury, NSW 2193, Australia"). The year is the next one that
#    puts that day on or after today, since the page lists upcoming events.
# A calendar with nothing on is normal and shows no list at all, so an empty one is fine; a page that is
# no longer a NationBuilder calendar is not.

def nb_clocks(value):
    """['7:30 AM', '1:00 PM'] from '7:30am - 1pm'."""
    return [f"{int(h)}:{m or '00'} {ap.upper()}" for h, m, ap in re.findall(r"\b(\d{1,2})(?::(\d{2}))? ?([ap]m)\b", value, re.I)]


def next_day(day_month, today):
    """The first date on or after today for '16 JAN'."""
    day, month = day_month.split()
    for year in (today.year, today.year + 1):
        found = datetime.strptime(f"{int(day)} {month[:3].title()} {year}", "%d %b %Y").date()
        if found >= today:
            return found
    raise ValueError(f"no date for {day_month}")


def nationbuilder(page_url, state=""):
    def fetch(get, today):
        page = get(page_url)
        if not page.select_one("[class*=page-type-calendar]"):
            raise ValueError("not a NationBuilder calendar page any more: its layout changed")
        events = {}
        for block in page.select(".item-content"):
            heading = block.select_one(".event-date-heading")
            link = block.select_one("h3 a[href]" if heading else "h4 a[href]")
            if not link:
                continue
            title = text(link)
            if heading:  # tile design
                day = next_day(text(heading), today)
                shown = [text(h) for h in block.select("h5") if "vsmall" not in (h.get("class") or [])]
                clocks = nb_clocks(" ".join(shown))
                address = [text(h).replace(" ,", ",") for h in block.select("h5.vsmall")]
                place, found_state = address_place(address)
            else:  # card design
                when = re.search(r"(\d{1,2} [A-Z][a-z]{2}) (\d{4})", text(block.select_one("strong") or block))
                if not when:
                    continue
                day = parse_date(f"{when[1]} {when[2]}")
                clocks = nb_clocks(text(block.select_one("strong")))
                where = text(block.select_one("em") or "")
                head = where.split(",")[0]
                place = suburb(head.rsplit(" in ", 1)[1]) if " in " in head else ""
                found_state = (re.search(STATE_CODE, where) or [""])[0]
            url = urljoin(page_url, link["href"])
            uid = f"nb-{urlparse(page_url).hostname}-{urlparse(url).path.strip('/')}-{day}"
            events[uid] = event(uid, title, stamp(day, clocks[0] if clocks else None), url,
                                end=stamp(day, clocks[1]) if len(clocks) > 1 else "",
                                place=place, state=found_state or state)
        return list(events.values())
    fetch.may_be_empty = True
    return fetch


# ---------- Public iCal feeds (e.g. a Google Calendar a group embeds on its site) ----------
# Such a calendar is often the group's whole diary, internal meetings included. The rule is what a
# member of the public would want to know about and could attend: only events whose title matches
# `allow` are kept, and never one whose own description says it is for members only. Recurring events are expanded a year ahead. Only title,
# time, suburb and link are kept: the location is reduced to a suburb, and meeting links
# (Zoom, Jitsi) become "Online".
def ical(feed_url, page_url, allow, state=""):
    allow = re.compile(allow, re.I)

    def fetch(get, today):
        import icalendar
        import recurring_ical_events
        calendar = icalendar.Calendar.from_ical(get(feed_url, raw=True))
        found = recurring_ical_events.of(calendar).between(today, today + timedelta(days=365))
        events = {}
        for item in found:
            title = " ".join(str(item.get("SUMMARY") or "").split())
            if not title or not allow.search(title) or str(item.get("STATUS") or "") == "CANCELLED":
                continue
            if re.search(r"\bmembers?[- ]only\b|\bfor (?:\w+ )?members\b", str(item.get("DESCRIPTION") or ""), re.I):
                continue
            where = " ".join(str(item.get("LOCATION") or "").replace("\\,", ",").split())
            place, here = address_place([where]) if where and not where.startswith("http") else ("", "")
            here = here or ("online" if where.startswith("http") else "") or state_of(where) or state
            start, end = ical_time(item["DTSTART"].dt, here), ical_time(item["DTEND"].dt, here) if "DTEND" in item else ""
            # The group published this location in its own public feed, so its venue name is kept (never the street address).
            venue = "" if here == "online" else venues.known_venue(where) or venues.public_venue(where, place)
            url = str(item.get("URL") or page_url)
            events[f"ical-{slug(title)}-{start}"] = event(
                f"ical-{slug(title)}-{start}", title, start, url, end=end if end > start else "",
                place="Online" if here == "online" else place, venue=venue, state=here)
        return list(events.values())
    fetch.may_be_empty = True  # a diary with nothing public on it is normal
    return fetch


def ical_time(value, state):
    """A date or datetime from an iCal feed as '2027-01-20' or wall-clock '2027-01-20T18:30' in the state's zone."""
    if not isinstance(value, datetime):
        return value.isoformat()
    if value.tzinfo:
        value = value.astimezone(ZoneInfo(ZONES.get(state, ZONES["VIC"])))
    return value.strftime("%Y-%m-%dT%H:%M")


RAHU_FEED = "https://calendar.google.com/calendar/ical/oh69cs5b4lkddffi21tfm0k8hc%40group.calendar.google.com/public/basic.ics"  # the calendar embedded on rahu.org.au/events

# ---------- Friends of the Earth Melbourne (events page drawn by JavaScript: needs the browser) ----------
# Each event is a .listing-container: a title link, a bold "Wed 23 Dec 2026 at 6:00 PM" and an italic address.
# One weekly meeting is listed for years ahead, so a title that repeats keeps only its next few dates.
FOE = "https://www.melbournefoe.org.au/events"
FOE_WHEN = re.compile(rf"(\d{{1,2}} [A-Z][a-z]+ \d{{4}})(?: at ({CLOCK}))?")


def foe(get, today, repeats=4):
    found = []
    for card in get(FOE).select(".listing-container"):
        link, when, where = card.select_one("h5 a[href]"), card.select_one("strong"), card.select_one("em")
        match = FOE_WHEN.search(text(when)) if when else None
        if not link or not match:
            continue
        day = parse_date(match[1])
        title = re.sub(r"\s*\|\s*RSVP$", "", text(link))
        place, state = address_place([text(where)]) if where else ("", "")
        url = urljoin(FOE, link["href"])
        found.append(event(f"foe-{urlparse(url).path.strip('/')}", title, stamp(day, match[2]), url,
                           place=place, state=state or state_of(text(where) if where else "")))
    seen = {}
    kept = []
    for e in sorted(found, key=lambda e: e["start"]):
        seen[e["title"]] = seen.get(e["title"], 0) + 1
        if seen[e["title"]] <= repeats:
            kept.append(e)
    return kept


# ---------- Folio Collective (a Wild Apricot site) ----------
# The listing has the date, time and location in labelled parts, so event pages aren't opened.
# There is an RSS feed too, but it had no items when this was written (nothing was on), so whether
# it carries event dates is unknown. Past events are listed further down and aren't collected.
FOLIO = "https://www.folio.org.au/events"
FOLIO_CLOCKS = re.compile(rf"({CLOCK})(?: ?[–-] ?({CLOCK}))?")


def folio(get, today):
    upcoming = get(FOLIO).select_one("#idUpcomingEventsContainer")
    if not upcoming:
        raise ValueError("no upcoming events section: the page's layout changed")
    past = upcoming.select_one("#idPastEventsContainer")
    if past:
        past.extract()
    events = []
    for card in upcoming.select("li[id^=idUpcomingEvent_]"):
        link = card.select_one("a.eventDetailsLink[href]")
        day = parse_date(text(card.select_one(".eventInfoStartDate .eventInfoBoxValue")))
        clocks = card.select_one(".eventInfoStartTime .eventInfoBoxValue")
        clocks = FOLIO_CLOCKS.search(text(clocks)) if clocks else None
        start = stamp(day, clocks[1] if clocks else None)
        end = stamp(day, clocks[2]) if clocks and clocks[2] else ""
        where = card.select_one(".eventInfoLocation .eventInfoBoxValue")
        where = text(where) if where else ""
        if re.search(r"\b(virtual|online|zoom)\b", where, re.I):
            place, state = "Online", "online"
        else:
            place, state = address_place([where])
            last = where.rpartition(",")[2].strip()  # "..., 122 George St, East Melbourne"
            if not state and "," in where and state_of(last) and not re.search(r"\d", last):
                place, state = last, state_of(last)
            state = state or state_of(where) or "VIC"  # a Melbourne group
        number = card["id"].rpartition("_")[2]
        events.append(event(f"folio-{number}", text(link), start, urljoin(FOLIO, link["href"]),
                            end=end if end > start else "", place=suburb(place), state=state,
                            venue=venues.known_venue(where)))
    if not events and "No events available" not in text(upcoming):
        raise ValueError("no events found, but the page doesn't say it is empty: its layout changed")
    return events


folio.may_be_empty = True  # nothing announced between conversations is normal


# ---------- Conversation at the Crossroads (a Squarespace site) ----------
# The site's robots.txt asks crawlers not to use Squarespace's ?format=json or ?format=ical
# versions, so this reads the ordinary page. The address is in each event's "Google Calendar" link.
CROSSROADS = "https://www.crossroadsconversation.com.au/events"


def crossroads(get, today):
    articles = get(CROSSROADS).select("article.eventlist-event")
    if not articles:  # past events stay listed, so there is always something
        raise ValueError("no events, not even past ones: the page's layout changed")
    events = []
    for article in articles:
        if "eventlist-event--past" in article["class"]:
            continue
        link = article.select_one("a.eventlist-title-link[href]")
        days = [date.fromisoformat(t["datetime"]) for t in article.select("time.event-date[datetime]")]
        clocks = [c[0] for c in (re.search(CLOCK, text(t)) for t in article.select(".eventlist-meta time")) if c]
        start = stamp(days[0], clocks[0] if clocks else None)
        end = stamp(days[-1], clocks[1]) if len(clocks) > 1 else ""
        export = article.select_one("a.eventlist-meta-export-google[href]")
        where = parse_qs(urlparse(export["href"]).query).get("location", [""])[0] if export else ""
        parts = [part.strip() for part in where.split(",")]  # street, suburb, state, postcode, country
        place = state = ""
        for before, part in zip(parts, parts[1:]):
            state = part if part in STATES else next((c for c, name in STATES.items() if name == part), "")
            if state:
                place = suburb(before)
                break
        venue = article.select_one(".eventlist-meta-address")
        path = urlparse(link["href"]).path
        events.append(event(f"crossroads-{path.strip('/').split('/')[-1]}", text(link), start, urljoin(CROSSROADS, path),
                            end=end if end > start else "", place=place, state=state,
                            venue=venues.known_venue(text(venue)) if venue else ""))
    return events


crossroads.may_be_empty = True  # nothing announced between talks is normal

# ---------- Merri Creek Management Committee ----------
# The list gives a day and month; the event's own page adds the year, time and suburb, so it is
# opened when it is on the same site. robots.txt rules out the list's filters and the feeds.
MERRI = "https://mcmc.org.au/news-events/events/"


def merri_creek(get, today):
    page = get(MERRI)
    events = []
    for card in page.select("article.mcmc-card"):
        link, tag = card.select_one("a.mcmc-card__link[href]"), card.select_one(".mcmc-card__tag")
        listed = re.fullmatch(r"\d{1,2} [A-Z][a-z]+", text(tag)) if tag else None
        if not link or not listed:
            continue
        url = urljoin(MERRI, link["href"])
        day = parse_date(f"{listed[0]} {today.year}")
        if (today - day).days > 60:  # no year on the card: in December, "7 February" is next year's
            day = parse_date(f"{listed[0]} {today.year + 1}")
        clocks, place = [], ""
        if urlparse(url).hostname == urlparse(MERRI).hostname:
            details = get(url).select_one(".mcmc-article__details")
            if details:
                lines = [text(li) for li in details.select("li")]
                when = details.select_one("time[datetime]")
                day = date.fromisoformat(when["datetime"][:10]) if when else day
                clocks = re.findall(CLOCK, " ".join(lines))
                last = lines[-1].rpartition(",")[2].strip()  # "Parker Reserve, Coburg North"
                # Exactly one comma: a regular event lists every council area it might be in.
                place = last if lines[-1].count(",") == 1 and not re.search(r"\d", last) else ""
        start = stamp(day, clocks[0] if clocks else None)
        end = stamp(day, clocks[1]) if len(clocks) > 1 else ""
        events.append(event(f"merri-{urlparse(url).path.strip('/').split('/')[-1] or slug(urlparse(url).hostname)}-{day}",
                            text(link).replace("\ufeff", "").strip(), start, url,
                            end=end if end > start else "", place=place, state="VIC"))
    if not events and not re.search(r"\b(?:0|no) (?:results|events)\b", text(page), re.I):
        raise ValueError("no events found, but the page doesn't say it is empty: its layout changed")
    return events


merri_creek.may_be_empty = True

# ---------- City of Boroondara council meetings ----------
BOROONDARA = "https://www.boroondara.vic.gov.au/your-council/councillors-and-meetings/council-and-committee-meetings"
BOROONDARA_WHEN = re.compile(rf"(\d{{1,2}} [A-Z][a-z]+ \d{{4}})(?:, ({CLOCK}))?")


def boroondara(get, today):
    events = []
    for card in get(BOROONDARA).select(".event-listing__content"):
        link, when = card.select_one(".card__title a[href]"), card.select_one(".svg-calendar")
        when = BOROONDARA_WHEN.search(text(when)) if when else None
        if not link or not when:
            continue
        where = card.select_one(".svg-location")
        url = urljoin(BOROONDARA, link["href"])
        events.append(event(
            f"boroondara-{urlparse(url).path.strip('/').split('/')[-1]}",
            re.sub(r"\s*[-–] \d{1,2} [A-Z][a-z]+ \d{4}$", "", text(link)),  # the date is shown anyway
            stamp(parse_date(when[1]), when[2]), url, state="VIC",
            place="Camberwell" if where and "Council Chamber" in text(where) else ""))  # 8 Inglesby Road
    return events


# ---------- Beach Patrol and Love Our Street ----------
# A public iCal feed of volunteer clean-ups. Titles are "<postcode> <suburb> at <meeting spot and
# time>", with all-day dates. Only the suburb and time are kept; the event's page has the spot.
BEACH_FEED = "https://www.beachpatrol.com.au/events/?ical=1"
BEACH_TITLE = re.compile(r"(\d{4})\s+(.+?)\s+at\s+(.*)")
BEACH_STATES = {"2": "NSW", "3": "VIC", "4": "QLD", "5": "SA", "6": "WA", "7": "TAS"}


def loose_clock(value):
    """'11:00am' from '11am', '9.30am–10.30am' or '9:30-10:30 am' (the start of a range), else None.
    A time without am or pm is left out rather than guessed."""
    number = r"(\d{1,2})(?:[:.](\d{2}))?"
    found = re.search(rf"\b{number}\s*([ap]m)?\s*(?:[-–]\s*{number}\s*([ap]m))?", value, re.I)
    while found and not (found[3] or found[6]):
        found = re.compile(rf"\b{number}\s*([ap]m)?\s*(?:[-–]\s*{number}\s*([ap]m))?", re.I).search(value, found.end())
    if not found or not 1 <= int(found[1]) <= 12:
        return None
    return f"{int(found[1])}:{found[2] or '00'}{(found[3] or found[6]).lower()}"


def beach_patrol(get, today):
    import icalendar
    events = {}
    for item in icalendar.Calendar.from_ical(get(BEACH_FEED, raw=True)).walk("VEVENT"):
        found = BEACH_TITLE.match(re.sub(r"\s{2,}", " / ", str(item.get("SUMMARY") or "").strip()))  # "Balaclava  Ripponlea"
        if not found or str(item.get("STATUS") or "") == "CANCELLED":
            continue
        day = item["DTSTART"].dt
        day = day.date() if isinstance(day, datetime) else day
        street = "Love Our Street" in str(item["CATEGORIES"].to_ical() if "CATEGORIES" in item else "")
        name = found[2].strip(" /")
        place, url = re.split(r" / |-", name)[0], str(item.get("URL") or "https://www.beachpatrol.com.au/events/")
        key = f"beach-{urlparse(url).path.strip('/').split('/')[-1]}-{day}"
        events[key] = event(key, f"{'Street' if street else 'Beach'} clean-up: {name}", stamp(day, loose_clock(found[3])), url,
                            place=place, state=BEACH_STATES.get(found[1][0], ""))
    if not events:  # clean-ups run all year round
        raise ValueError("no clean-ups in the feed: its titles or address changed")
    return list(events.values())


# ---------- Victorian National Parks Association ----------
# The activities calendar mixes bushwalks with citizen science. Only what helps look after a place,
# or a talk about it, is kept. Sessions of one activity on one day become one event.
VNPA = "https://www.vnpa.org.au/events/"
VNPA_KEEP = re.compile(r"\bhunt\b|census|\bcount\b|survey|plant|weed|working bee|clean.?up|citizen science|\btalk\b|forum|rally", re.I)
VNPA_SESSION = re.compile(r"[\s-]*(?:\d{1,4}[ap]m\s+)?(?:(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*\s+)?\d{1,2} "
                          r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b.*$")


def vnpa(get, today):
    cards = get(VNPA).select(".ms_lay1_card")
    if not cards:
        raise ValueError("no activities listed: the page's layout changed")
    events = {}
    for card in cards:
        whole, link = text(card), card.select_one("a[href]")
        when = re.search(r"(\d{2})/(\d{2})/(\d{4}), (\d{2}:\d{2} [AP]M)", whole)
        title = VNPA_SESSION.sub("", text(card.select_one("h4")))
        if not when or not VNPA_KEEP.search(title):
            continue
        day = date(int(when[3]), int(when[2]), int(when[1]))
        where = next((text(p).lstrip("📍 ") for p in card.select("p") if "📍" in text(p)), "")
        place, state = address_place([where])
        if not place and re.fullmatch(r"[A-Z][a-z]+(?: [A-Z][a-z]+){0,2}", where):
            place = where
        online = "🎯 Online" in whole
        key = f"vnpa-{slug(title)}-{day}"
        found = event(key, title, stamp(day, when[4]), link["href"] if link else VNPA,
                      place="Online" if online else suburb(place), state="online" if online else state or "VIC")
        if key not in events or found["start"] < events[key]["start"]:
            events[key] = found
    return list(events.values())


vnpa.may_be_empty = True  # it may list only walks

# ---------- ANTAR's list of 26 January events ----------
# One page, edited each year: some entries still carry last year's date, so an entry counts only if
# its year is this season's and its weekday (when given) is right.
ANTAR = "https://antar.org.au/issues/survival-day/events-listing/"
ANTAR_WHEN = re.compile(r"When\s*:\s*(?:([A-Z][a-z]+day),?\s+)?(\d{1,2} [A-Z][a-z]+),? (\d{4})(?:, ([^W]*))?")


def antar(get, today):
    page = get(ANTAR)
    events, state, title_before, seen = {}, "", None, 0
    names = {**{c: c for c in STATES}, **{n.upper(): c for c, n in STATES.items()}}
    for node in page.select("h1, h2, h3, h4, h5, p"):
        words = text(node)
        if words.upper() in names:
            state = names[words.upper()]
            continue
        when = ANTAR_WHEN.search(words)
        if not when:
            title_before = node if words else title_before
            continue
        seen += 1
        title = words[:when.start()].strip() or (text(title_before) if title_before else "")
        source = node if words[:when.start()].strip() else title_before
        day = parse_date(f"{when[2]} {when[3]}")
        if not title or len(title) > 120 or day < today or (when[1] and when[1] != f"{day:%A}"):
            continue
        link = source.select_one("a[href^=http]")
        # "10.30 AM – 4:30 PM", "5 :00 – 8:00 PM", but "7:15 AM for a 7:30 AM start" has no end.
        times = re.sub(r"\s*([:.])\s*(?=\d)", r"\1", when[4] or "")
        clocks = [loose_clock(half) for half in (times, re.split(r"[–-]", times, maxsplit=1)[1] if re.search(r"[–-]", times) else "")]
        where = re.search(r"Where\s*:\s*(.*?)(?:\s*What\s*:|\s*Cost\s*:|$)", words)
        where = where[1] if where else ""
        place, here = address_place([where])
        place = place or next((city for city in CITIES if re.search(rf"\b{city}\b", where)), "")
        start = stamp(day, clocks[0] if clocks else None)
        end = stamp(day, clocks[1]) if clocks[0] and clocks[1] else ""
        key = f"antar-{slug(title)}-{day}"
        events[key] = event(key, title, start, link["href"] if link else ANTAR, end=end if end > start else "",
                            place=suburb(place), state=here or state, venue=venues.known_venue(where))
    if not seen:
        raise ValueError("no dated entries: the page's layout changed")
    return list(events.values())


antar.may_be_empty = True  # nothing new is listed after January

# ---------- City of Whitehorse council meetings ----------
WHITEHORSE = "https://www.whitehorse.vic.gov.au/about-council/what-we-do/meetings/council-meeting-dates"


# Meetings that matter mostly to people who live in that council. Two councils often meet on the same day
# under the same title, so these are never merged as repeats; and the poster shows them only close by.
COUNCIL_MEETINGS = {"whitehorse", "boroondara"}


def whitehorse(get, today):
    events = []
    for cell in get(WHITEHORSE).select("td"):
        words = text(cell)
        found = re.search(r"\b(\d{1,2} [A-Z][a-z]+ \d{4})\b", words)
        if not found or parse_date(found[1]) < today:
            continue
        day = parse_date(found[1])
        events.append(event(f"whitehorse-{day}", "Council meeting" + (" (mayoral election)" if "Mayoral" in words else ""),
                            stamp(day), WHITEHORSE, place="Box Hill" if "Box Hill" in words else "Nunawading", state="VIC"))  # the Civic Centre, unless it says
    return events


# ---------- Refugee Action Collective Victoria ----------
RAC = "https://rac-vic.org/events/"


def rac(get, today):
    page = get(RAC)
    if not page.select_one(".event-list"):
        raise ValueError("no events list: the page's layout changed")
    events, month = [], ""
    for node in page.select(".event-list__month, a.event-list__event"):
        if "event-list__month" in node["class"]:
            month = text(node)  # "January 2027"
            continue
        first = parse_date(f"{text(node.select_one('.event-list__day'))} {month}")
        title, parts = text(node.select_one(".event-list__title")), [text(p) for p in node.select(".event-list__where-part")]
        clocks = re.findall(CLOCK, " ".join(parts))
        also = node.select_one(".event-list__also")  # "Also 25 Jan, 1 Feb"
        days = [first]
        for listed in re.findall(r"\d{1,2} [A-Z][a-z]{2}", text(also) if also else ""):
            day = parse_date(f"{listed} {first.year}")
            days.append(day if day >= first else parse_date(f"{listed} {first.year + 1}"))
        for day in days:
            start = stamp(day, clocks[0] if clocks else None)
            end = stamp(day, clocks[1]) if len(clocks) > 1 else ""
            events.append(event(f"rac-{urlparse(node['href']).path.strip('/').split('/')[-1]}-{day}", title, start,
                                urljoin(RAC, node["href"]), end=end if end > start else "",
                                place="Carlton" if "Kathleen Syme" in " ".join(parts) else "", state="VIC",
                                venue=venues.known_venue(*parts)))
    return events


rac.may_be_empty = True

CAPAD_FEED = "https://canberra-alliance.org.au/events/?ical=1"  # the "subscribe" feed of its public events page


# key: (name shown on the page, party or group id in parties.rec/orgs.rec, reader)
# Parties and groups with an events_url but no reader here are watched instead.
SOURCES = {
    "greens": ("Australian Greens", "greens", greens),
    "vicsoc": ("Victorian Socialists", "victorian-socialists", vicsoc),
    "fusion": ("Fusion", "fusion", fusion),
    "greenleft": ("Green Left / Socialist Alliance", "socialist-alliance", greenleft),
    "drw": ("Digital Rights Watch (Humanitix)", "digital-rights-watch",
            humanitix("https://events.humanitix.com/host/digital-rights-watch")),
    "cip": ("Community Independents Project (Humanitix)", "community-independents-project",
            humanitix("https://events.humanitix.com/host/61fa0c394d041b0bd0bba54f")),
    "dod": ("Designing Open Democracy (Humanitix)", "designing-open-democracy",
            humanitix("https://events.humanitix.com/host/designing-open-democracy")),
    "rahu": ("Renters and Housing Union (Humanitix)", "rahu",
             humanitix("https://events.humanitix.com/host/renters-and-housing-union")),
    "democrats": ("Australian Democrats (Humanitix)", "democrats",
                  humanitix("https://events.humanitix.com/host/612c88a6a33c960e65615a90")),
    "tai": ("The Australia Institute (Humanitix)", "australia-institute",
            humanitix("https://events.humanitix.com/host/theaustraliainstitute")),
    "pwda": ("People with Disability Australia (schema.org)", "pwda",
             humanitix("https://pwd.org.au/events", "pwda")),
    "xr": ("Extinction Rebellion Australia", "xr-victoria", xr),
    "foe": ("Friends of the Earth Melbourne", "foe-melbourne", foe),
    "folio": ("Folio Collective", "folio-collective", folio),
    "crossroads": ("Conversation at the Crossroads", "conversation-at-the-crossroads", crossroads),
    "capad": ("Canberra Alliance for Participatory Democracy (public calendar)", "capad",
              ical(CAPAD_FEED, "https://canberra-alliance.org.au/events/", "", state="ACT")),  # all public: every title kept
    "merri": ("Merri Creek Management Committee", "merri-creek", merri_creek),
    "boroondara": ("City of Boroondara council meetings", "boroondara-council", boroondara),
    "beach": ("Beach Patrol and Love Our Street", "beach-patrol", beach_patrol),
    "vnpa": ("Victorian National Parks Association", "vnpa", vnpa),
    "antar": ("ANTAR (26 January events)", "antar", antar),
    "whitehorse": ("City of Whitehorse council meetings", "whitehorse-council", whitehorse),
    "rac": ("Refugee Action Collective Victoria", "rac-vic", rac),
    "pfirst": ("Gerard Rennick People First", "gerard-rennick-people-first", peoplefirst),
    "ajp-vic": ("Animal Justice Party Victoria", "animal-justice", nationbuilder("https://vic.animaljusticeparty.org/events", "VIC")),
    "ajp-nsw": ("Animal Justice Party NSW", "animal-justice-nsw", nationbuilder("https://nsw.animaljusticeparty.org/events", "NSW")),
    "lcp": ("Legalise Cannabis Party", "legalise-cannabis", nationbuilder("https://www.legalisecannabis.org.au/events")),
    "family-first": ("Family First", "family-first", nationbuilder("https://www.familyfirstparty.org.au/events")),
    "pocock": ("David Pocock", "david-pocock", nationbuilder("https://www.davidpocock.com.au/events", "ACT")),
    "rahu-ical": ("Renters and Housing Union (public calendar)", "rahu",
                  ical(RAHU_FEED,
                       "https://www.rahu.org.au/events",
                       r"\b(rally|march|protest|forum|town hall|may day|launch|picnic|action day)\b", state="VIC")),
}

# The page a person opens, where that isn't what the reader fetches (the "human access" link).
# Every other source's human page is the page it reads ("our access").
HUMAN_PAGE = {"beach": "https://www.beachpatrol.com.au/events/", "capad": "https://canberra-alliance.org.au/events/", "rahu-ical": "https://www.rahu.org.au/events"}

# How each source prefers to be read, shown on the "How events are collected" page. A source's
# way in is the lightest one that works: a feed made for machines, then structured data in
# the page, then the page's layout, and a real browser window only for sites that refuse the rest.
ACCESS = {"greens": "page layout", "vicsoc": "page layout", "fusion": "page layout", "greenleft": "page layout",
          "drw": "schema.org data", "cip": "schema.org data", "dod": "schema.org data", "rahu": "schema.org data",
          "democrats": "schema.org data", "tai": "schema.org data", "pwda": "schema.org data", "xr": "page layout", "rahu-ical": "iCal feed", "foe": "page layout (browser)", "pfirst": "page layout", "folio": "page layout", "crossroads": "page layout", "capad": "iCal feed", "merri": "page layout", "beach": "iCal feed", "vnpa": "page layout", "antar": "page layout", "whitehorse": "page layout", "rac": "page layout", "boroondara": "page layout",
          "ajp-vic": "page layout", "ajp-nsw": "page layout", "lcp": "page layout", "family-first": "page layout", "pocock": "page layout"}

# How each source is read, for the "How events are collected" page (docs/sources.html).
HUMANITIX_HOW = ("Reads the host page's schema.org event data (the JSON-LD listing that search engines use). "
                 "One request a week.")
NATIONBUILDER_HOW = ("Reads the NationBuilder events list (title, date, time, suburb); street addresses are dropped. "
                     "The site refuses GitHub's servers but not the maintainer's computer, so the weekly GitHub run "
                     "skips it and keeps the old events; `python update.py` run locally reads it. An empty calendar shows no list.")
METHODS = {
    "ajp-vic": ("https://vic.animaljusticeparty.org/events", NATIONBUILDER_HOW),
    "ajp-nsw": ("https://nsw.animaljusticeparty.org/events", NATIONBUILDER_HOW),
    "lcp": ("https://www.legalisecannabis.org.au/events", NATIONBUILDER_HOW),
    "family-first": ("https://www.familyfirstparty.org.au/events", NATIONBUILDER_HOW),
    "pocock": ("https://www.davidpocock.com.au/events", NATIONBUILDER_HOW),
    "greens": ("https://greens.org.au/events/all",
               "Reads the event listing for each state and territory (a few pages each). Shifts of the same event "
               "on one day are merged. One request per listing page; event pages aren't opened."),
    "vicsoc": ("https://www.victoriansocialists.org.au/events",
               "Reads the event listing (title, date, time, suburb). An event's own page is opened only if the "
               "listing gives no suburb, and only the suburb is kept from it."),
    "fusion": ("https://www.fusionparty.org.au/events/",
               "Reads the event list, then each event's page for its time and suburb."),
    "greenleft": ("https://www.greenleft.org.au/events",
                  "Reads the Green Left events listing (Socialist Alliance's events appear there). Victorian events: "
                  "the event page is opened for times and suburb. Other states: the listing's date and city only."),
    "drw": ("https://events.humanitix.com/host/digital-rights-watch", HUMANITIX_HOW),
    "cip": ("https://events.humanitix.com/host/61fa0c394d041b0bd0bba54f", HUMANITIX_HOW),
    "dod": ("https://events.humanitix.com/host/designing-open-democracy", HUMANITIX_HOW),
    "rahu": ("https://events.humanitix.com/host/renters-and-housing-union",
             HUMANITIX_HOW + " (rahu.org.au itself refuses automated visitors, so it isn't read.)"),
    "democrats": ("https://events.humanitix.com/host/612c88a6a33c960e65615a90", HUMANITIX_HOW),
    "pwda": ("https://pwd.org.au/events", HUMANITIX_HOW.replace("the host page's", "the events page's")),
    "tai": ("https://events.humanitix.com/host/theaustraliainstitute", HUMANITIX_HOW),
    "pfirst": (f"{PEOPLE_FIRST}/events", "Reads the events list: a heading per date, then each event's kind, title, time and "
               "place. Branch meetings are collected but hidden by hide.txt."),
    "folio": (FOLIO, "Reads the upcoming events list (title, date, time, suburb); street addresses are dropped. One request a day; "
                     "event pages aren't opened. The page says so when nothing is on."),
    "crossroads": (CROSSROADS, "Reads the events list (title, date, time, suburb); street addresses are dropped. One request a day; "
                               "event pages aren't opened."),
    "capad": (CAPAD_FEED, "Reads the iCal feed of its public events page (title, dates, suburb if given). One request a day."),
    "merri": (MERRI, "Reads the events list, then each event's page on the same site for its time and suburb."),
    "boroondara": (BOROONDARA, "Reads the next council and committee meetings from the list on the council's meetings page "
                               "(title, date, time). One request a day."),
    "beach": (BEACH_FEED, "Reads the public iCal feed of volunteer beach and street clean-ups (date, suburb, and time if given). One request a day."),
    "vnpa": (VNPA, "Reads the activities calendar and keeps citizen science, planting and talks, not bushwalks. Sessions on one day are merged."),
    "antar": (ANTAR, "Reads ANTAR's list of Invasion Day, Survival Day and Day of Mourning events. Entries still dated last year are skipped."),
    "whitehorse": (WHITEHORSE, "Reads the council's table of meeting dates (no times are given, so meetings are all-day)."),
    "rac": (RAC, "Reads the events list, including the further dates of a repeating event."),
    "foe": (FOE, "Reads the events list, which the site draws with JavaScript, so it needs a real browser window "
                 "(python update.py --browser; the weekly GitHub run skips it). A meeting listed weekly for years keeps "
                 "only its next four dates."),
    "rahu-ical": (RAHU_FEED,
                  "Reads the public Google Calendar that the union shows on its events page (an iCal feed). It is the union's whole "
                  "diary, mostly branch and committee meetings for members, so only events a member of the public would "
                  "want to know of (rally, forum, march, May Day...) are kept, and none described as for members."),
    "xr": ("https://ausrebellion.earth/events/",
           "Reads Extinction Rebellion Australia's events listing and keeps Victorian and online events "
           "(title and date; times are in the description, so events are all-day)."),
}
