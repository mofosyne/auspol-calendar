import json
"""Pages rebuilt from what each site showed on 18 December 2026. NOT the sites' real HTML."""
from html import escape
from urllib.parse import urlencode

from bs4 import BeautifulSoup

import sources

VG = "https://www.victoriangreens.org/"
GREENS = [
    [
        ("Springvale", "paint-for-treaty", "Friday 18 December, 2026", "4:00PM", "Springvale, VIC"),
        ("Keysborough", "paint-for-treaty", "Saturday 19 December, 2026", "2:00PM", "Keysborough, VIC"),
        ("South East Metro Campaign Celebration", "south-east-metro-campaign-celebration", "Saturday 19 December, 2026", "6:30PM", "Dandenong, VIC"),
        ("Make a Treaty rally sign with us ❤️💛🖤", "make-a-treaty-rally-sign-with-us", "Sunday 20 December, 2026", "12:00PM", "North Melbourne, VIC"),
        ("Maroondah-Knox Greens End-of-Year Picnic", "maroondah-knox-greens-end-of-year-picnic", "Sunday 20 December, 2026", "12:00PM", "Ringwood, VIC"),
        ("Help with Treaty BBQ at the Rally - Set Up", "greens-contingent-at-together-for-treaty-rally", "Monday 21 December, 2026", "7:30AM", "East Melbourne, VIC"),
        ("JOIN THE GREENS CONTINGENT AT TOGETHER FOR TREATY RALLY", "greens-contingent-at-together-for-treaty-rally", "Monday 21 December, 2026", "8:45AM", "East Melbourne, VIC"),
        ("Help with Treaty BBQ at the Rally - Shift 1", "greens-contingent-at-together-for-treaty-rally", "Monday 21 December, 2026", "8:45AM", "East Melbourne, VIC"),
        ("Help with Treaty BBQ at the Rally - Shift 2", "greens-contingent-at-together-for-treaty-rally", "Monday 21 December, 2026", "10:00AM", "East Melbourne, VIC"),
        ("Help with Treaty BBQ at the Rally - Shift 3", "greens-contingent-at-together-for-treaty-rally", "Monday 21 December, 2026", "11:15AM", "East Melbourne, VIC"),
        ("Help with Treaty BBQ at the Rally - Pack Down", "greens-contingent-at-together-for-treaty-rally", "Monday 21 December, 2026", "1:00PM", "East Melbourne, VIC"),
        ("IN-PERSON attendance at branch meeting & bbq", "branch-meeting-and-bbq-of-the-casey-greater-dandenong-greens-bran", "Thursday 7 January, 2027", "5:00PM", "Springvale, VIC"),
    ],
    [
        ("You Yangs Campaign Hike at the You Yangs", "you-yangs-campaign-hike-at-the-you-yangs", "Saturday 9 January, 2027", "9:00AM", "Little River, VIC"),
        ("Western Metro", "local-meetings", "Friday 15 January, 2027", "5:30PM", "Footscray, VIC"),
        ("South West Region Greens Summer Catch Up", "south-west-region-greens-summer-catch-up", "Saturday 16 January, 2027", "11:00AM", "Torquay, VIC"),
        ("Northern Metro (Inner City - Yarra & Melbourne)", "local-meetings", "Saturday 16 January, 2027", "12:00PM", "Fitzroy, VIC"),
        ("Northern Metro (Merri Bek & Hume)", "local-meetings", "Saturday 16 January, 2027", "12:00PM", "Brunswick, VIC"),
        ("Northern Metro (Darebin & Whittlesea)", "local-meetings", "Saturday 16 January, 2027", "12:00PM", "Thornbury, VIC"),
        ("South-Eastern Metro", "local-meetings", "Saturday 16 January, 2027", "12:00PM", "Frankston, VIC"),
        ("Northern Metro (Outer)", "local-meetings", "Saturday 16 January, 2027", "12:00PM", "Doncaster, VIC"),
        ("Midsumma Stall Set-Up", "midsumma-carnival", "Sunday 17 January, 2027", "9:30AM", ""),
        ("Midsumma Stall Noon Shift", "midsumma-carnival", "Sunday 17 January, 2027", "11:00AM", ""),
        ("Yarra River Cleanup and Barbecue", "yarra-river-cleanup-and-barbecue", "Sunday 17 January, 2027", "11:00AM", ""),
        ("Midsumma Stall Arvo Shift", "midsumma-carnival", "Sunday 17 January, 2027", "1:00PM", ""),
    ],
    [
        ("Midsumma Stall Late Arvo + Packdown Shift", "midsumma-carnival", "Sunday 17 January, 2027", "3:00PM", ""),
        ("Blak Greens January Meeting", "blak-greens-january-meeting", "Wednesday 20 January, 2027", "7:00PM", "Online"),
        ("Invasion Day Banner Painting Workshop", "invasion-day-banner-painting-workshop", "Saturday 23 January, 2027", "10:00AM", "Albion, VIC"),
        ("Midsumma Pride March", "midsumma-march", "Sunday 31 January, 2027", "9:30AM", "St Kilda, VIC"),
        ("Queer Greens Pride march", "civicrm/event/register?id=9", "Sunday 31 January, 2027", "10:00AM", "St Kilda, VIC"),
        ("You Yangs Campaign Launch", "you-yangs-campaign-launch", "Sunday 31 January, 2027", "12:00PM", "Norlane, VIC"),
        ("Southern Metro", "local-meetings", "Saturday 6 February, 2027", "12:00PM", "Prahran, VIC"),
        ("North-Eastern Metro", "local-meetings", "Saturday 6 February, 2027", "12:00PM", ""),
        ("Western Vic", "local-meetings", "Saturday 6 February, 2027", "12:00PM", "Ballarat, VIC"),
        ("Northern Vic", "local-meetings", "Saturday 6 February, 2027", "12:00PM", "Bendigo, VIC"),
        ("Eastern Vic", "local-meetings", "Saturday 6 February, 2027", "12:00PM", ""),
        ("Branch Social Event: Grazeland Spotswood", "branch-social-event-grazeland-spotswood", "Saturday 6 February, 2027", "3:00PM", "Spotswood, VIC"),
        ("Street Party Noon Shift", "pride-street-party", "Sunday 7 February, 2027", "11:30AM", "Fitzroy, VIC"),
    ],
    [
        ("Street Party Arvo Shift", "pride-street-party", "Sunday 7 February, 2027", "1:00PM", "Fitzroy, VIC"),
        ("Street Party Late Arvo Shift", "pride-street-party", "Sunday 7 February, 2027", "2:30PM", "Fitzroy, VIC"),
    ],
]

VICSOC = [
    (4061, "Preston Campaign Debrief & Celebration!", "Fri 18 Dec @ 6:00 PM", "Preston"),
    (4066, "Politics over a pint: Treaty and the fight against racism", "Fri 18 Dec @ 6:00 PM", "Brunswick"),
    (4110, "Bendigo Branch Meeting", "Fri 18 Dec @ 6:00 PM", "Bendigo"),
    (4049, "Professional Socialists (PA/FSU) - End of Year Meeting", "Fri 18 Dec @ 6:30 PM", "Brunswick"),
    (4107, "Protect Treaty Working Bee", "Sun 20 Dec @ 11:00 AM", "Reservoir"),
    (4109, "Brunswick Defends Treaty", "Sun 20 Dec @ 11:00 AM", "Brunswick"),
    (3969, "Mordialloc Socialists - End Of Year Catch Up", "Sun 20 Dec @ 12:00 PM", "Mordialloc"),
    (4108, "Defend Treaty Working Bee – Melbourne", "Sun 20 Dec @ 3:00 PM", "Kensington"),
    (4090, "Together for Treaty Rally – Dandenong Contingent", "Mon 21 Dec @ 8:00 AM", "Dandenong"),
    (4106, "Footscray contingent to defend treaty", "Mon 21 Dec @ 8:00 AM", "Footscray"),
    (4043, "Poster Run - Werribee", "Mon 4 Jan 2027 @ 5:00 PM", "Werribee"),
    (4051, "Northcote Branch Meeting", "Tue 5 Jan 2027 @ 6:00 PM", "Northcote"),
    (4105, "Socialists In Healthcare Organising Meeting", "Mon 11 Jan 2027 @ 6:30 PM", "Brunswick"),
    (4029, "What is Socialism ? Werribee/Tarneit", "Tue 12 Jan 2027 @ 6:00 PM", "Werribee"),
    (4112, "Berwick-Pakenham Branch Meeting - January", "Tue 12 Jan 2027 @ 7:00 PM", "Pakenham"),
    (3970, "Mordialloc Socialists - January 2027 Branch Meeting", "Sun 17 Jan 2027 @ 12:00 PM", "Mordialloc"),
    (4095, "VS Albert Park and Prahran Branch Meeting January 2027", "Mon 18 Jan 2027 @ 6:00 PM", ""),
    (4087, "Socialist Fightback: Class Struggle Education and Training", "Tue 19 Jan 2027 @ 6:00 PM", "Brunswick"),
]

GREENLEFT = [
    ("Friday, December 18, 2026", "Weekly Friday picket", "/2026-12/event/weekly-friday-picket", "Muloobinba / Newcastle",
     ["5:00pm Friday 18 December"], ["Civic Park", "Hamilton NSW 2303", "Australia"]),
    ("Friday, December 18, 2026", "Protest: No, don't let the Royal commission silence dissent.",
     "/2026-12/event/protest-no-dont-let-royal-commission-silence-dissent", "Naarm / Melbourne",
     ["1:00pm Friday 18 December"], ["Parliament House of Victoria", "Spring Street", "Melbourne VIC 3000", "Australia"]),
    ("Saturday, December 19, 2026", "Socialist Alliance 2026 End of Year Party in Naarm/Melbourne",
     "/2026-12/event/socialist-alliance-2026-end-year-party-naarm-melbourne", "Naarm / Melbourne",
     ["1:00pm", "5:00pm Saturday 19 December"], ["Robinson Reserve", "104B Reynard Street", "Coburg VIC 3058", "Australia"]),
    ("Monday, December 21, 2026", "Rally at Parliament: Together for Treaty",
     "/2026-12/event/rally-parliament-together-treaty", "Naarm / Melbourne",
     ["9:00am", "11:00am Monday 21 December"], ["Parliament House", "Spring Street", "Naarm / Melbourne VIC 3000", "Australia"]),
    ("Friday, January 08, 2027", "21st Socialist Alliance National Conference",
     "/2027-01/event/21st-socialist-alliance-national-conference", "Djilang / Geelong",
     ["6:30pm Friday 08 January", "6:00pm Sunday 10 January"], ["Geelong Trades Hall", "123–127 Myers Street", "Djilang / Geelong VIC 3220", "Australia"]),
    ("Saturday, January 23, 2027", "Lanterns of Pride - Midsumma Festival 2027",
     "/2027-01/event/lanterns-pride-midsumma-festival-2027", "Naarm / Melbourne",
     ["11:00am", "1:00pm Saturday 23 January"], ["75 Reid St", "Fitzroy North VIC 3068", "Australia"]),
]


def greens_page(number):
    cards = "".join(
        f'<div><div><h2><a href="{VG}{path}">{escape(title)}</a></h2><p>Text</p><div><div><div><i>\uf073</i>'
        f"<span>{day}</span></div><div><i>\uf017</i><span>{time}</span></div></div><div><i>\uf3c5</i>"
        f"<span>{place}</span></div></div><div>See event</div></div></div>"
        for title, path, day, time, place in GREENS[number]
    )
    more = '<a href="?page=1"><span>Next page</span>››</a>' if number < len(GREENS) - 1 else ""
    return f"<h1>VIC Greens Events</h1><div>{cards}</div><nav>{more}</nav>"


def vicsoc_page():
    cards = []
    for i, (number, title, when, place) in enumerate(VICSOC):
        details = f"<div><p><svg></svg>{when}</p>{f'<p>{place}</p>' if place else ''}</div>"
        href = f"/events/{number}"
        if i == 0:  # featured card: the date is outside the link
            cards.append(
                f'<div><a href="{href}"></a><div><a href="{href}"><h3>{escape(title)}</h3></a>'
                f'{details}<p>Text</p><a href="{href}">Register</a></div></div>'
            )
        else:
            cards.append(f'<a href="{href}"><div><h3><mark>{escape(title)}</mark></h3>{details}</div></a>')
    return f"<main><div>{cards[0]}</div><div>{''.join(cards[1:])}</div></main>"


def greenleft_list():
    blocks = "".join(
        f'<div><h2>{day}</h2><ul><li><article><h3><a href="{path}">{escape(title)}</a></h3>'
        f"<ul><li>{place}</li></ul><p>Text</p></article></li></ul></div>"
        for day, title, path, place, _, _ in GREENLEFT
    )
    return f"<main>{blocks}</main><aside><article><img></article></aside>"


def greenleft_detail(times, where):
    when = " to ".join(f"<time>{t}</time>" for t in times)
    return f"<div><h2>When</h2><p>{when}</p></div><div><h2>Where</h2><p>{'<br>'.join(where)}</p></div>"


PAGES = {sources.GREENS.format("vic", i): greens_page(i) for i in range(len(GREENS))}
PAGES |= {sources.GREENS.format(s.lower(), 0): "<p>No events</p>" for s in sources.STATES if s != "VIC"}
PAGES[f"{sources.VICSOC}/events"] = vicsoc_page()
# Each event's own page: the address is a Google Maps link, as on the site on 21 Dec 2026.
for number, *_ in VICSOC:
    PAGES[f"{sources.VICSOC}/events/{number}"] = "<main><p>Sat 9 Jan 2027 @ 12:00 PM</p></main>"
BLANK = next(n for n, _, _, place in VICSOC if not place)
PAGES[f"{sources.VICSOC}/events/{BLANK}"] = (
    '<main><p>Sat 9 Jan 2027 @ 12:00 PM</p><p><a href="https://www.google.com/maps/search/?api=1&amp;query=x">'
    "Level 1/280 Sydney Rd, Brunswick VIC 3056</a></p></main>")
PAGES[f"{sources.GREENLEFT}/events?page=0"] = greenleft_list()
PAGES |= {sources.GREENLEFT + path: greenleft_detail(t, w) for _, _, path, _, t, w in GREENLEFT if t}
PAGES[f"{sources.FUSION}/events/"] = (
    '<article><h2><a href="/events/melbourne-nye-lunch/">Melbourne NYE Lunch</a></h2>'
    "<p>31 December 2026</p></article><div><h2>Previous Events</h2></div>"
)
PAGES[f"{sources.FUSION}/events/melbourne-nye-lunch/"] = (
    "<h2>Details</h2><p>31 Dec 2026, 12:00pm – 3:00pm AEDT (Australia/Melbourne)</p>"
    "<p>1/1 Example Street, Brunswick, VIC, 3056</p>"
)

def humanitix_page(*events):
    profile = {"@type": "ProfilePage", "mainEntity": {"@type": "Organization", "name": "Host"}}
    items = {"@type": "ItemList", "itemListElement": [{"@type": "ListItem", "item": e} for e in events]}
    blocks = [profile] + ([items] if events else [])
    return "".join(f'<script type="application/ld+json">{json.dumps(b)}</script>' for b in blocks)


PAGES["https://events.humanitix.com/host/digital-rights-watch"] = humanitix_page(
    {"@type": "Event", "name": "Privacy Act explainer night", "url": "https://events.humanitix.com/privacy-night",
     "startDate": "2027-02-11T18:00:00+1100", "endDate": "2027-02-11T20:00:00+1100",
     "location": {"@type": "Place", "name": "A hall", "address": {"@type": "PostalAddress",
                  "streetAddress": "1 Example St", "addressLocality": "Fitzroy", "addressRegion": "VIC"}}},
    {"@type": "Event", "name": "Sydney meetup", "url": "https://events.humanitix.com/syd",
     "startDate": "2027-02-12T18:00:00+1100",
     "location": {"@type": "Place", "address": {"@type": "PostalAddress", "addressLocality": "Ultimo", "addressRegion": "NSW"}}},
    {"@type": "Event", "name": "Encryption webinar", "url": "https://events.humanitix.com/webinar",
     "startDate": "2027-03-01T12:00:00+1100", "location": {"@type": "VirtualLocation", "url": "https://x"}},
    {"@type": "Event", "name": "Called off", "url": "https://events.humanitix.com/off",
     "startDate": "2027-03-02", "eventStatus": "https://schema.org/EventCancelled"},
)
PAGES["https://events.humanitix.com/host/61fa0c394d041b0bd0bba54f"] = humanitix_page()
PAGES["https://events.humanitix.com/host/designing-open-democracy"] = humanitix_page()

# Friends of the Earth Melbourne and Extinction Rebellion Australia, rebuilt from what their
# events pages showed on 22 Dec 2026.
PAGES[sources.XR] = (
    '<ul><li><a href="https://www.facebook.com/events/1"><p>18 Dec</p><h2>Friday Vigil for Climate, Parliament House</h2>'
    "<p>ACTION</p><p>Come along</p><p>VIC</p><p>Fri 18 December</p></a></li>"
    '<li><a href="https://www.facebook.com/events/2"><p>08 Jan</p><h2>Friday Vigil for Climate</h2>'
    "<p>VIC</p><p>Fri 8 January</p></a></li>"
    '<li><a href="https://www.facebook.com/events/3"><p>31 Jan</p><h2>XR SA All In Meeting</h2>'
    "<p>SA</p><p>Sun 31 January</p></a></li></ul>")
PAGES["https://events.humanitix.com/host/renters-and-housing-union"] = humanitix_page()

from parties import PARTIES
PAGES |= {p["events_url"]: f"<p>{p['empty_text']}.</p>" for p in PARTIES.values() if p["empty_text"]}


def get(url, raw=False):
    return PAGES[url].encode() if raw else BeautifulSoup(PAGES[url], "html.parser")


RAHU_ICAL = sources.RAHU_FEED
PAGES[RAHU_ICAL] = "\r\n".join([
    "BEGIN:VCALENDAR", "VERSION:2.0",
    "BEGIN:VEVENT", "UID:a", "SUMMARY:May Day rally", "DTSTART;TZID=Australia/Melbourne:20270501T110000",
    "DTEND;TZID=Australia/Melbourne:20270501T130000", "LOCATION:State Library\\, 328 Swanston St\\, Melbourne VIC 3000", "END:VEVENT",
    "BEGIN:VEVENT", "UID:b", "SUMMARY:Operations Committee Meeting", "DTSTART:20270105T090000Z",
    "RRULE:FREQ=WEEKLY;COUNT=3", "LOCATION:https://zoom.us/j/1", "END:VEVENT",
    "BEGIN:VEVENT", "UID:c", "SUMMARY:Online renters forum", "DTSTART:20270210T083000Z", "LOCATION:https://zoom.us/j/2", "END:VEVENT",
    "BEGIN:VEVENT", "UID:e", "SUMMARY:Action day planning", "DTSTART:20270301T090000Z",
    "DESCRIPTION:Open to members only.", "END:VEVENT",
    "BEGIN:VEVENT", "UID:d", "SUMMARY:Old rally", "DTSTART;VALUE=DATE:20200101", "END:VEVENT",
    "END:VCALENDAR", ""])


def foe_page():
    cards = [(f"Join us for a Sustainable Cities collective meeting!", f"Wed {d} Jan 2027 at 6:00 PM",
              "312 Smith St, Wurundjeri Country, Collingwood, VIC 3066, Australia", f"sustainable_cities_2027010{i}")
             for i, d in enumerate((6, 13, 20, 27, "3 Feb", "10 Feb"), 1)]
    cards[4] = (cards[4][0], "Wed 3 Feb 2027 at 6:00 PM", cards[4][2], cards[4][3])
    cards[5] = (cards[5][0], "Wed 10 Feb 2027 at 6:00 PM", cards[5][2], cards[5][3])
    cards.append(("Climate Adaptation Fair 2027 | RSVP", "Sat 6 Mar 2027", "Carlton Gardens, Carlton, VIC 3053, Australia", "climate_adaptation_fair"))
    html = "".join(
        f'<div class="listing-container"><h5><a href="https://www.melbournefoe.org.au/{s}">{t}</a></h5>'
        f'<div><strong>{w}</strong></div><div><em>{a}</em></div></div>' for t, w, a, s in cards)
    return f"<main>{html}</main>"


PAGES[sources.FOE] = foe_page()


def peoplefirst_page():
    def row(href, kind, title, time, where, branch):
        return (f'<a class="pf-ag-row" href="{href}"><span class="pf-ag-body"><span>{kind}</span><span>{title}</span>'
                f'<span>{time}</span><span class="pf-ev-where"><svg></svg><span>{where}</span></span><span>{branch}</span></span></a>')
    head = lambda d, n: f'<div class="pf-ag-head"><span class="d">{d}</span><span class="n">{n} event</span></div>'
    return "<main>" + "".join([
        head("Tuesday January 12", 1),
        row("/events/branch-meeting-central-qld", "Meeting", "Branch Meeting - Central QLD", "7:00 PM",
            "Gladstone Library Meeting Room (and ONLINE), Gladstone Central, QLD \u00b7 Online option available", "Central QLD Branch"),
        head("Saturday March 20", 1),
        row("/events/fundraiser-lunch", "Fundraiser", "People First Event - speakers", "1:30 PM",
            "Lord Stanley Hotel, East Brisbane, QLD", "People First"),
        head("Saturday July 17", 1),
        row("/events/christmas-in-july", "Social", "Christmas in July 2027", "11:30 AM", "TBA", "People First"),
    ]) + "</main>"


PAGES[f"{sources.PEOPLE_FIRST}/events"] = peoplefirst_page()


# ---- NationBuilder calendars, as the sites showed on 23 Dec 2026 (card design and tile design) ----
def nb_page(*blocks, body="page-type-calendar page-pages-show-calendar"):
    return f'<html><body class="{body}"><div id="content">' + "".join(blocks) + "</div></body></html>"


def nb_card(href, title, when, where):
    return (f'<div class="col-md-4 mb-5"><div class="item-thumbnail"><a href="{href}"><style>#x {{ height: 220px }}</style></a></div>'
            f'<div class="item-content p-3"><h4><a href="{href}">{title}</a></h4><div class="py-1"><strong>{when}</strong></div>'
            f'<div class="py-1"><em>{where}</em></div><div>Come along to one of our events...</div></div></div>')


def nb_tile(href, title, day, clock, *address):
    lines = "<br/>".join(address)
    return (f'<div class="item-content card"><h1 class="event-date-heading">{day}</h1><h3><a href="{href}">{title}</a></h3>'
            f'<h5 class="mb-0">{clock}</h5><h5 class="vsmall"><div>{lines}</div></h5></div>')


PAGES["https://www.davidpocock.com.au/events"] = nb_page(
    nb_card("/mobile_office_1_february", "Mobile Office 1 February 2027", "Monday 1 Feb 2027 at 09:00 AM",
            "Northside Garden Cafe\n      in Nicholls , Australia"),
    nb_card("/mobile_office_2_mar_2027", "Mobile Office 2 March 2027", "Tuesday 2 Mar 2027 at 09:00 AM",
            "The Knox Made in Watson in Watson , Australia"),
    nb_card("/town_hall_2_march_2027", "Town Hall 2 March", "Tuesday 2 Mar 2027 at 06:00 PM - 07:30 PM",
            "Kambri ANU in Canberra, Australia"),
    '<div class="item-content"><p>A news item with no link title</p></div>')
PAGES["https://www.legalisecannabis.org.au/events"] = nb_page(
    nb_card("/chill_chat_bondi", "Chill &amp; Chat, Bondi", "Saturday 16 Jan 2027 at 04:00 PM", "TBA\n  in Bondi, Australia"))
PAGES["https://nsw.animaljusticeparty.org/events"] = nb_page(
    nb_tile("/parkrun_with_francesco_corda", "Animal Justice Party NSW — parkrun with Francesco Corda", "16 JAN", "7:30am - 9:30am",
            "Saint Mary Mackillop Reserve", "Cnr Canterbury Road and Berna Street,", "Canterbury, NSW 2193,", "Australia,"),
    nb_tile("/markets", "Animal Justice Party Stall at Wickham Park Markets", "31 JAN", "8am - 1pm",
            "Wickham Park", "22 Albert St, Wickham, NSW 2293, Australia,"))
# Nothing on: the page is the intro text and no list at all (Animal Justice Victoria), or says so (Family First).
PAGES["https://vic.animaljusticeparty.org/events"] = nb_page("<h1>Upcoming Events</h1><p>Campaign events, volunteer days.</p>")
PAGES["https://www.familyfirstparty.org.au/events"] = nb_page("<p>Check out our upcoming events on the map and calendar below. No events yet.</p>",
                                                              body="page-type-calendar page-pages-show-calendar-wide")


def folio_page(*cards, empty=False):
    """Wild Apricot's events page: cards for upcoming events, then a table of past ones inside the same section."""
    items = "".join(
        f'<li class="boxesListItem" id="idUpcomingEvent_{n}"><h4><a class="eventDetailsLink" href="https://www.folio.org.au/event-{n}">{escape(t)}</a></h4>'
        f'<ul class="boxInfo"><li class="eventInfoStartDate"><label>When</label><div class="eventInfoBoxValue"><strong>{d}</strong></div></li>'
        + (f'<li class="eventInfoStartTime"><div class="eventInfoBoxValue"><span><div>\n\t{c}\n</div></span></div></li>' if c else "")
        + f'<li class="eventInfoLocation"><label>Location</label><div class="eventInfoBoxValue"><span>{escape(w)}</span></div></li></ul></li>'
        for n, t, d, c, w in cards)
    return ('<div id="idUpcomingEventsContainer"><h3>Upcoming events</h3>' + ("<p>No events available.</p>" if empty else f"<ul>{items}</ul>")
            + '<div id="idPastEventsContainer"><h3>Past events</h3><table><tr id="idPastEvent_1"><td>12 Dec 2026</td>'
              '<td><a class="pastEventLink" href="https://www.folio.org.au/event-1">End of Year Soirée</a></td></tr></table></div></div>')


PAGES[sources.FOLIO] = folio_page(
    (11, "How might we pay down our debt?", "25 Feb 2027", "6:00 PM - 8:30 PM", "Sanders Place, 11-15 Albert St, Richmond VIC 3121"),
    (12, "Reimagining democracy", "03 Mar 2027", "9:00 PM - 10:00 PM", "Virtual"),
    (13, "Unpacking the referendum", "1 Apr 2027", "", "East Melbourne Library, 122 George St, East Melbourne"),
)


def crossroads_event(slug, title, day, start, end, venue="", address="", past=False, last=""):
    return (f'<article class="eventlist-event eventlist-event--{"past" if past else "upcoming"}"><h1><a class="eventlist-title-link" href="/events/{slug}">{escape(title)}</a></h1>'
            f'<ul class="eventlist-meta"><li><time class="event-date" datetime="{day}">x</time></li><li><time datetime="{day}">{start}</time></li>'
            + (f'<li><time class="event-date" datetime="{last}">x</time></li>' if last else "") + f'<li><time datetime="{last or day}">{end}</time></li>'
            f'<li class="eventlist-meta-address">{escape(venue)} <a href="#">(map)</a></li>'
            f'<li><a class="eventlist-meta-export-google" href="http://www.google.com/calendar/event?{urlencode({"action": "TEMPLATE", "location": address})}">Google Calendar</a></li></ul></article>')


PAGES[sources.CROSSROADS] = "".join([
    crossroads_event("spin-cycle", "Ending the Spin Cycle", "2027-03-30", "5:45 pm", "9:00 pm", "St Kilda Town Hall", "99A Carlisle Street, St Kilda, Victoria, 3182, Australia"),
    crossroads_event("pub", "Big ideas at the pub", "2027-04-10", "4:00 pm", "6:00 pm", "Sail and Anchor", "64 South Terrace, Fremantle, WA, 6160, Australia", last="2027-04-11"),
    crossroads_event("webinar", "A talk with no location", "2027-04-20", "6:00 pm", "7:00 pm"),
    crossroads_event("old", "Already happened", "2026-11-30", "5:45 pm", "9:00 pm", past=True),
])
PAGES[sources.CAPAD_FEED] = "\r\n".join([
    "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:x",
    "BEGIN:VEVENT", "UID:1", "DTSTART;TZID=Australia/Sydney:20270619T133000", "DTEND;TZID=Australia/Sydney:20270621T193000",
    "SUMMARY:Festival of ACT Democracy 2027", "URL:https://canberra-alliance.org.au/event/festival/", "END:VEVENT", "END:VCALENDAR", ""])


def merri_card(tag, title, url):
    return (f'<article class="mcmc-card"><p class="mcmc-card__tag">{tag}</p><h3><a class="mcmc-card__link" href="{url}">{escape(title)}</a></h3></article>')


def merri_event(day, clocks, where):
    return f'<ul class="mcmc-article__details"><li><time datetime="{day}">x</time></li><li>{clocks}</li><li>{where}</li></ul><p>Meeting point: 1 Mathieson St</p>'


PAGES[sources.MERRI] = (merri_card("7 February", "\ufeffLitter Crew", sources.MERRI + "litter-crew/")
                        + merri_card("28 February", "Sketching and Weeding", "https://hillcroft.example.com/")
                        + merri_card("28 April", "Wednesday Volunteers", sources.MERRI + "volunteers/"))
PAGES[sources.MERRI + "litter-crew/"] = merri_event("2027-02-07", "10:00 am – 12:00 pm", "Parker Reserve, Coburg North")
PAGES[sources.MERRI + "volunteers/"] = merri_event("2027-04-28", "9:50 am – 12:00 pm", "Darebin, Hume, Yarra")
PAGES[sources.BOROONDARA] = (
    '<div class="event-listing__content"><div class="card__title"><h2><a href="/events/council-meeting-22-february-2027">Council Meeting - 22 February 2027</a></h2></div>'
    '<div class="svg-calendar">Event Occurrence: Mon 22 February 2027, 6:30 pm</div><div class="svg-location">Location: Council Chamber</div></div>')


PAGES[sources.BEACH_FEED] = "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:x", *(line for n, (title, kind) in enumerate([
    ("3207 Port Melbourne at Town Hall 9:30-10:30 am", "Love Our Street cleans"), ("3931 Mornington at Fishermans Beach 9:15 for a 9:30 start", "BeachPatrol cleans"),
    ("3185 Balaclava  Ripponlea at Carlisle St\\, 9am", "Love Our Street cleans")]) for line in (
    "BEGIN:VEVENT", f"UID:{n}", "DTSTART;VALUE=DATE:20270116", "DTEND;VALUE=DATE:20270117", f"SUMMARY:{title}", f"CATEGORIES:{kind}",
    f"URL:https://www.beachpatrol.com.au/event/clean-{n}/", "END:VEVENT")), "END:VCALENDAR", ""])


def vnpa_card(title, when, where, how="In Person"):
    return (f'<div class="ms_lay1_card"><h4>{escape(title)}</h4><p>📅 {when}</p><p>📍 {escape(where)}</p><p>🎯 {how}</p>'
            f'<a href="https://vnpa.example.com/{len(title)}">Register</a></div>')


PAGES[sources.VNPA] = "".join([
    vnpa_card("Explore Woodlands Historic Park", "18/01/2027, 09:30 AM", "Somerton Rd, Greenvale VIC 3059"),
    vnpa_card("San Remo Sea Slug Census 630pm Fri 22 Jan", "22/01/2027, 06:30 PM", "San Remo"),
    vnpa_card("San Remo Sea Slug Census 5pm Fri 22 Jan", "22/01/2027, 05:00 PM", "San Remo"),
    vnpa_card("Seagrass Seed Hunt - 18 Jan 12-1pm", "18/01/2027, 12:00 PM", "Beach Reserve - carpark south of the jetty"),
    vnpa_card("Grassy Talk 44", "02/02/2027, 06:30 PM", "", "Online")])
PAGES[sources.ANTAR] = (
    "<h2>SA</h2><p><strong>Survival Day SA</strong> When: 26 January 2027, 10.30 AM – 4:30 PM Where: Victoria Square, Grote St, Adelaide SA 5000 What: March</p>"
    "<h2>QLD</h2><p><strong>Solidarity Day</strong> When : 26 January 2027, 7:15 AM for a 7:30 AM start Where : Park, end of Example Ave, Graceville, QLD What : x</p>"
    "<p>Last year's festival When : 26 January 2026, 10:00 AM – 7:00 PM Where : Park What : x</p>"
    "<p>Wrong weekday When : Saturday, 24 January 2027, 5 :00 – 8:00 PM Where : Park What : x</p>")
PAGES[sources.WHITEHORSE] = ("<table><tr><td>Monday</td><td>7 December 2026</td></tr><tr><td>Monday</td><td><p>25 January 2027</p><p>(At Box Hill Town Hall Chamber)</p></td></tr>"
                             "<tr><td>Wednesday</td><td>10 November 2027 (Mayoral Election)</td></tr></table>")
PAGES[sources.RAC] = (
    '<div class="event-list"><h2 class="event-list__month">December 2026</h2><a class="event-list__event" href="https://rac-vic.org/events/weekly-meeting/">'
    '<span class="event-list__day">28</span><span class="event-list__title">Weekly meeting</span><span class="event-list__where-part">6:30 pm – 8:00 pm</span>'
    '<span class="event-list__where-part">Kathleen Syme Library</span><span class="event-list__also">Also 4 Jan</span></a></div>')
