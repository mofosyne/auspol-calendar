"""One function per official source: fetch(get, today) -> list of event dicts.

get(url) returns a parsed page. Event dates are Melbourne local time:
"2027-01-20T18:30" for a timed event, "2027-01-20" for an all-day one.
Only title, time, suburb and link are kept. No street addresses or contacts.
"""
import json
import re
from datetime import date, datetime, timedelta
from urllib.parse import urljoin, urlparse

CLOCK = r"\d{1,2}:\d{2} ?[apAP][mM]"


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


def event(uid, title, start, url, end="", place=""):
    return dict(uid=uid, title=title, start=start, end=end, place=place, url=url)


# ---------- Victorian Greens ----------

GREENS = (
    "https://greens.org.au/events/vic/all"
    "?field_fed-elec=All&field_state-elec=All&field_lga=All&page={}"
)
GREENS_WHEN = re.compile(rf"day (\d{{1,2}} [A-Z][a-z]+),? (\d{{4}})\s+({CLOCK})(.*)")
SHIFT = re.compile(r"\bshift\b|\bset.?up\b|\bpack.?down\b", re.I)


def greens(get, today):
    cards = []
    for number in range(20):
        page = get(GREENS.format(number))
        for heading in page.find_all("h2"):
            link = heading.find("a", href=True)
            if link:
                cards.append(greens_card(heading, link))
        if not any("Next page" in text(a) for a in page.find_all("a")):
            break
    return merge_shifts(cards)


def greens_card(heading, link):
    # Climb from the heading to the card that also holds the date.
    card, match = heading, None
    while match is None:
        card = card.parent
        if card is None or len(card.find_all("h2")) > 1:
            raise ValueError(f"no date found for {text(heading)!r}")
        match = GREENS_WHEN.search(text(card))
    day = parse_date(f"{match[1]} {match[2]}")
    place = re.search(r"([A-Z][A-Za-z' -]+), VIC|(Online)", match[4])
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
        place=(place[1] or place[2]).strip() if place else "",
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
            main = [event(f"greens-{name}-{day}", title, day, url, place=group[0]["place"])]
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
        place = when.find_next_sibling("p")
        weekday, day_month, year, clock = VICSOC_WHEN.match(text(when)).groups()
        events[number] = event(
            uid=f"vicsoc-{number}",
            title=text(heading),
            start=stamp(find_year(weekday, day_month, year, today), clock),
            url=f"{VICSOC}/events/{number}",
            place=text(place) if place else "",
        )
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
    for article in get(f"{FUSION}/events/").find_all("article"):
        link = article.select_one("h2 a[href]")
        listed = re.search(r"\d{1,2} [A-Z][a-z]+ \d{4}", text(article))
        if not link or not listed:
            continue
        url = urljoin(FUSION, link["href"])
        lines = [text(p) for p in get(url).find_all("p")]
        address = next((m for m in map(ADDRESS.search, lines) if m), None)
        if address and address[2] != "VIC":
            continue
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
        ))
    return events


# ---------- Green Left (also covers Socialist Alliance) ----------

GREENLEFT = "https://www.greenleft.org.au"
GREENLEFT_PLACES = re.compile(r"Melbourne|Geelong|Ballarat|Bendigo|Victoria", re.I)


def greenleft(get, today):
    events = {}
    for number in range(20):
        page = get(f"{GREENLEFT}/events?page={number}")
        for article in page.find_all("article"):
            link = article.select_one("h3 a[href*='/event/']")
            place = article.find("li")
            if not link or not place or not GREENLEFT_PLACES.search(text(place)):
                continue
            url = urljoin(GREENLEFT, link["href"])
            if url not in events:
                heading = text(article.find_previous("h2"))  # "Friday, December 18, 2026"
                listed = datetime.strptime(heading, "%A, %B %d, %Y").date()
                events[url] = greenleft_event(get(url), url, text(link), listed)
        if not any("Next page" in text(a) for a in page.find_all("a")):
            break
    return list(events.values())


def greenleft_event(page, url, title, listed):
    sections = {text(h): h.find_next_sibling("p") for h in page.find_all("h2")}
    start, end = stamp(listed), ""
    times = [text(t) for t in sections["When"].find_all("time")] if sections.get("When") else []
    if times:
        # "1:00pm" + "5:00pm Saturday 19 December", or both with dates
        start = greenleft_time(times[0], listed)
        if len(times) > 1:
            end = greenleft_time(times[1], date.fromisoformat(start[:10]))
    place = ""
    if sections.get("Where"):
        lines = [" ".join(x.split()) for x in sections["Where"].get_text("\n").split("\n")]
        place = next((m[1] for m in (re.match(r"(.+?),? VIC\b", x) for x in lines) if m), "")
    path = urlparse(url).path.strip("/").replace("/event/", "-")
    return event(f"greenleft-{path}", title, start, url, end=end if end > start else "", place=place)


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
# not the page layout. Events with a state other than Victoria are skipped.
def humanitix(host_url):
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
                e = humanitix_event(node, host_url)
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


def humanitix_event(node, host_url):
    status = str(node.get("eventStatus") or "")
    title = " ".join(str(node.get("name") or "").split())
    start = ld_time(node.get("startDate"))
    if not title or not start or "Cancelled" in status or "Postponed" in status:
        return None
    place = ""
    places = node.get("location")
    for loc in places if isinstance(places, list) else [places]:
        if not isinstance(loc, dict):
            continue
        if "VirtualLocation" in str(loc.get("@type")):
            place = place or "Online"
            continue
        address = loc.get("address")
        if isinstance(address, dict):
            region = str(address.get("addressRegion") or "").strip().lower()
            if region and region not in ("vic", "victoria"):
                return None
            place = str(address.get("addressLocality") or "").strip() or place
    url = str(node.get("url") or host_url)
    end = ld_time(node.get("endDate")) or ""
    return event(f"humanitix-{slug(urlparse(url).path) or slug(title)}-{start[:10]}", title, start, url,
                 end=end if end > start else "", place=place)


def ld_time(value):
    """'2027-01-20T18:30:00+1100' -> '2027-01-20T18:30' (the local time as written)."""
    m = re.match(r"(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}:\d{2}))?", str(value or ""))
    if not m:
        return ""
    return f"{m.group(1)}T{m.group(2)}" if m.group(2) else m.group(1)


# key: (name shown on the page, party or group id in parties.csv/orgs.csv, reader)
# Parties and groups with an events_url but no reader here are watched instead.
SOURCES = {
    "greens": ("Victorian Greens", "greens", greens),
    "vicsoc": ("Victorian Socialists", "victorian-socialists", vicsoc),
    "fusion": ("Fusion", "fusion", fusion),
    "greenleft": ("Green Left / Socialist Alliance", "socialist-alliance", greenleft),
    "drw": ("Digital Rights Watch (Humanitix)", "digital-rights-watch",
            humanitix("https://events.humanitix.com/host/digital-rights-watch")),
    "cip": ("Community Independents Project (Humanitix)", "community-independents-project",
            humanitix("https://events.humanitix.com/host/61fa0c394d041b0bd0bba54f")),
    "dod": ("Designing Open Democracy (Humanitix)", "designing-open-democracy",
            humanitix("https://events.humanitix.com/host/designing-open-democracy")),
}
