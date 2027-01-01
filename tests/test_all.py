import json
import sys
import tempfile
import unittest
import unittest.mock
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))

import fixtures
import site_builder
import sources
import browser
import recfile
import tables
import update

TODAY = date(2026, 12, 18)
NOW = datetime(2026, 12, 18, 9, 0, tzinfo=update.MELBOURNE)


def by_title(rows):
    return {r["title"]: r for r in rows}


class Sources(unittest.TestCase):
    def test_humanitix(self):
        events = by_title(sources.humanitix("https://events.humanitix.com/host/digital-rights-watch")(fixtures.get, TODAY))
        self.assertEqual(set(events), {"Privacy Act explainer night", "Sydney meetup", "Encryption webinar"})  # cancelled skipped
        self.assertEqual([events[t]["state"] for t in sorted(events)], ["online", "VIC", "NSW"])
        night = events["Privacy Act explainer night"]
        self.assertEqual((night["start"], night["end"], night["place"]), ("2027-02-11T18:00", "2027-02-11T20:00", "Fitzroy"))
        self.assertEqual(events["Encryption webinar"]["place"], "Online")
        self.assertNotIn("Example St", str(events))

    def test_ical_keeps_only_public_titles_and_no_street_addresses(self):
        events = by_title(sources.SOURCES["rahu-ical"][2](fixtures.get, TODAY))
        self.assertEqual(set(events), {"May Day rally", "Online renters forum"})  # meetings, members-only and past events dropped
        may = events["May Day rally"]
        self.assertEqual((may["start"], may["end"], may["place"], may["state"]), ("2027-05-01T11:00", "2027-05-01T13:00", "Melbourne", "VIC"))
        forum = events["Online renters forum"]
        self.assertEqual((forum["start"], forum["place"], forum["state"]), ("2027-02-10T19:30", "Online", "online"))
        self.assertNotIn("Swanston", str(events))
        self.assertNotIn("zoom", str(events))

    def test_foe_keeps_distinct_events_and_a_few_of_a_repeating_one(self):
        events = sources.foe(fixtures.get, TODAY)
        meetings = [e for e in events if "collective meeting" in e["title"]]
        self.assertEqual([e["start"] for e in meetings],
                         ["2027-01-06T18:00", "2027-01-13T18:00", "2027-01-20T18:00", "2027-01-27T18:00"])
        fair = by_title(events)["Climate Adaptation Fair 2027"]  # " | RSVP" dropped, no time = all day
        self.assertEqual((fair["start"], fair["place"], fair["state"]), ("2027-03-06", "Carlton", "VIC"))
        self.assertEqual(meetings[0]["place"], "Collingwood")
        self.assertNotIn("Smith St", str(events))
        self.assertEqual(len({e["uid"] for e in events}), len(events))

    def test_folio(self):
        debt, online, library = sources.folio(fixtures.get, TODAY)  # the past event isn't collected
        self.assertEqual((debt["uid"], debt["start"], debt["end"]), ("folio-11", "2027-02-25T18:00", "2027-02-25T20:30"))
        self.assertEqual((debt["place"], debt["state"], debt["url"]), ("Richmond", "VIC", "https://www.folio.org.au/event-11"))
        self.assertEqual((online["place"], online["state"]), ("Online", "online"))
        self.assertEqual((library["start"], library["place"], library["state"], library["venue"]),
                         ("2027-04-01", "East Melbourne", "VIC", "East Melbourne Library"))
        self.assertNotIn("Albert St", str(debt))

    def test_folio_tells_an_empty_list_from_a_changed_page(self):
        def page(markup):
            return lambda url: fixtures.BeautifulSoup(markup, "html.parser")
        self.assertEqual(sources.folio(page(fixtures.folio_page(empty=True)), TODAY), [])
        for changed in (fixtures.folio_page(), "<p>New design</p>"):
            with self.assertRaises(ValueError):
                sources.folio(page(changed), TODAY)

    def test_crossroads(self):
        spin, pub, webinar = sources.crossroads(fixtures.get, TODAY)  # the past event isn't collected
        self.assertEqual((spin["start"], spin["end"]), ("2027-03-30T17:45", "2027-03-30T21:00"))
        self.assertEqual((spin["place"], spin["state"], spin["venue"]), ("St Kilda", "VIC", "St Kilda Town Hall"))
        self.assertEqual(spin["url"], "https://www.crossroadsconversation.com.au/events/spin-cycle")
        self.assertEqual((pub["end"], pub["place"], pub["state"]), ("2027-04-11T18:00", "Fremantle", "WA"))
        self.assertEqual((webinar["place"], webinar["state"]), ("", ""))
        self.assertNotIn("Carlisle", str(spin))
        with self.assertRaises(ValueError):
            sources.crossroads(lambda url: fixtures.BeautifulSoup("<p>New design</p>", "html.parser"), TODAY)

    def test_capad(self):
        (festival,) = sources.SOURCES["capad"][2](fixtures.get, TODAY)
        self.assertEqual((festival["start"], festival["end"], festival["state"]), ("2027-06-19T13:30", "2027-06-21T19:30", "ACT"))
        self.assertEqual(festival["url"], "https://canberra-alliance.org.au/event/festival/")

    def test_merri_creek(self):
        crew, sketching, volunteers = sources.merri_creek(fixtures.get, TODAY)
        self.assertEqual((crew["title"], crew["start"], crew["end"]), ("Litter Crew", "2027-02-07T10:00", "2027-02-07T12:00"))
        self.assertEqual((crew["place"], crew["uid"]), ("Coburg North", "merri-litter-crew-2027-02-07"))
        # On another site: that page isn't opened, so the day comes from the card, in the next year.
        self.assertEqual((sketching["start"], sketching["url"]), ("2027-02-28", "https://hillcroft.example.com/"))
        self.assertEqual(volunteers["place"], "")
        self.assertNotIn("Mathieson", str([crew, volunteers]))

        def page(markup):
            return lambda url: fixtures.BeautifulSoup(markup, "html.parser")
        self.assertEqual(sources.merri_creek(page("<p>0 results</p>"), TODAY), [])
        with self.assertRaises(ValueError):
            sources.merri_creek(page("<p>New design</p>"), TODAY)

    def test_boroondara(self):
        (meeting,) = sources.boroondara(fixtures.get, TODAY)
        self.assertEqual((meeting["title"], meeting["start"], meeting["place"]), ("Council Meeting", "2027-02-22T18:30", "Camberwell"))
        self.assertEqual(meeting["url"], "https://www.boroondara.vic.gov.au/events/council-meeting-22-february-2027")

    def test_buckets(self):
        def bucket(title, party="greens"):
            return site_builder.bucket({"title": title, "party": party})
        for title, expected in {
            "Greens Doorknocking for Heathcote": "push", "Campaign Working Bee": "push", "Invasion Day Banner Painting Workshop": "push",
            "Yarra River Cleanup and Barbecue": "tend", "Snow Gum surveys": "tend", "Community Assembly": "decide",
            "Urban Planning Delegated Committee Meeting": "decide", "Protecting Protest for All Community Forum": "learn",
            "Town Hall 2 March": "learn", "Midsumma Pride March": "push", "Local meetings: Western Metro": "social",
            "Something else": "unsorted"}.items():
            self.assertEqual(bucket(title), expected, title)
        self.assertEqual(bucket("Ending the Spin Cycle", "conversation-at-the-crossroads"), "learn")  # the group's usual bucket
        self.assertEqual(bucket("Litter Crew BBQ", "folio-collective"), "tend")  # the title comes first

    def test_beach_patrol(self):
        port, mornington, balaclava = sources.beach_patrol(fixtures.get, TODAY)
        self.assertEqual((port["title"], port["start"], port["place"], port["state"]), ("Street clean-up: Port Melbourne", "2027-01-16T09:30", "Port Melbourne", "VIC"))
        self.assertEqual((mornington["title"], mornington["start"]), ("Beach clean-up: Mornington", "2027-01-16"))  # no am or pm: not guessed
        self.assertEqual((balaclava["title"], balaclava["place"]), ("Street clean-up: Balaclava / Ripponlea", "Balaclava"))
        self.assertNotIn("Carlisle", str(balaclava))

    def test_loose_clock(self):
        for value, expected in {"11am": "11:00am", "9.30am–10.30am": "9:30am", "9:30-10:30 am": "9:30am", "GT&KS": None,
                                "10:00am, Kerrie Road": "10:00am", "Rotunda 0900": None}.items():
            self.assertEqual(sources.loose_clock(value), expected, value)

    def test_vnpa(self):
        events = by_title(sources.vnpa(fixtures.get, TODAY))  # the bushwalk isn't kept
        self.assertEqual(set(events), {"San Remo Sea Slug Census", "Seagrass Seed Hunt", "Grassy Talk 44"})
        self.assertEqual((events["San Remo Sea Slug Census"]["start"], events["San Remo Sea Slug Census"]["place"]), ("2027-01-22T17:00", "San Remo"))
        self.assertEqual(events["Seagrass Seed Hunt"]["place"], "")
        self.assertEqual(events["Grassy Talk 44"]["state"], "online")

    def test_antar(self):
        events = by_title(sources.antar(fixtures.get, TODAY))  # last year's date and a wrong weekday are skipped
        self.assertEqual(set(events), {"Survival Day SA", "Solidarity Day"})
        sa, qld = events["Survival Day SA"], events["Solidarity Day"]
        self.assertEqual((sa["start"], sa["end"], sa["place"], sa["state"]), ("2027-01-26T10:30", "2027-01-26T16:30", "Adelaide", "SA"))
        self.assertEqual((qld["start"], qld["end"], qld["place"], qld["state"]), ("2027-01-26T07:15", "", "Graceville", "QLD"))

    def test_whitehorse_and_rac(self):
        january, mayor = sources.whitehorse(fixtures.get, TODAY)
        self.assertEqual((january["start"], january["place"]), ("2027-01-25", "Box Hill"))
        self.assertEqual(mayor["title"], "Council meeting (mayoral election)")
        self.assertEqual([(e["start"], e["end"], e["place"]) for e in sources.rac(fixtures.get, TODAY)],
                         [("2026-12-28T18:30", "2026-12-28T20:00", "Carlton"), ("2027-01-04T18:30", "2027-01-04T20:00", "Carlton")])

    def test_drop_repeats(self):
        def row(source, title, start, state="SA"):
            return {"source": source, "title": title, "start": start, "state": state}
        a, b = row("greenleft", "Survival Day SA 2027", "2027-01-26"), row("antar", "Survival Day SA 2027!", "2027-01-26T10:30")
        same_source = [row("greens", "Flyering", "2027-01-26T08:00"), row("greens", "Flyering", "2027-01-26T17:00")]
        self.assertEqual(update.drop_repeats([a, b, *same_source]), [b, *same_source])
        self.assertEqual(update.drop_repeats([a, row("antar", a["title"], a["start"], "NSW")])[0], a)

    def test_people_first(self):
        events = by_title(sources.peoplefirst(fixtures.get, TODAY))
        self.assertEqual(len(events), 3)
        meeting = events["Branch Meeting - Central QLD"]
        self.assertEqual((meeting["start"], meeting["place"], meeting["state"]), ("2027-01-12T19:00", "Gladstone Central", "QLD"))
        fundraiser = events["People First Event - speakers"]  # no year on the page: the weekday settles it
        self.assertEqual((fundraiser["start"], fundraiser["place"]), ("2027-03-20T13:30", "East Brisbane"))
        social = events["Christmas in July 2027"]
        self.assertEqual((social["start"], social["place"], social["state"]), ("2027-07-17T11:30", "", ""))
        self.assertEqual(len({e["uid"] for e in events.values()}), 3)
        self.assertIn("pfirst", update.SOURCES)

    def test_nationbuilder_cards_and_tiles(self):
        today = date(2026, 12, 23)
        cards = by_title(sources.SOURCES["pocock"][2](fixtures.get, today))
        self.assertEqual(len(cards), 3)  # the block with no link is not an event
        a = cards["Mobile Office 1 February 2027"]
        self.assertEqual((a["start"], a["place"], a["state"]), ("2027-02-01T09:00", "Nicholls", "ACT"))
        self.assertEqual(cards["Mobile Office 2 March 2027"]["place"], "Watson")  # "Made in Watson in Watson": the last "in"
        hall = cards["Town Hall 2 March"]
        self.assertEqual((hall["start"], hall["end"], hall["place"]), ("2027-03-02T18:00", "2027-03-02T19:30", "Canberra"))
        self.assertEqual(hall["url"], "https://www.davidpocock.com.au/town_hall_2_march_2027")
        bondi = sources.SOURCES["lcp"][2](fixtures.get, today)[0]
        self.assertEqual((bondi["title"], bondi["start"], bondi["place"], bondi["state"]), ("Chill & Chat, Bondi", "2027-01-16T16:00", "Bondi", ""))
        tiles = by_title(sources.SOURCES["ajp-nsw"][2](fixtures.get, today))
        run = tiles["Animal Justice Party NSW — parkrun with Francesco Corda"]  # no year on the page: the next 16 Jan
        self.assertEqual((run["start"], run["end"], run["place"], run["state"]), ("2027-01-16T07:30", "2027-01-16T09:30", "Canterbury", "NSW"))
        stall = tiles["Animal Justice Party Stall at Wickham Park Markets"]  # "8am - 1pm" has no minutes
        self.assertEqual((stall["start"], stall["end"], stall["place"]), ("2027-01-31T08:00", "2027-01-31T13:00", "Wickham"))
        for e in list(cards.values()) + list(tiles.values()):
            self.assertNotRegex(e["place"], r"\d")  # suburb only, never a street address
        # a day in January, seen in late December, is next year's; seen in mid January it is this year's
        self.assertEqual(sources.next_day("16 JAN", date(2027, 1, 16)), date(2027, 1, 16))
        self.assertEqual(sources.next_day("16 JAN", date(2027, 1, 17)), date(2028, 1, 16))

    def test_a_suburb_with_no_state_is_filled_in_only_when_unambiguous(self):
        import tempfile
        from pathlib import Path
        asked = []
        def lookup(place):
            asked.append(place)
            return {"Bondi": "NSW", "Richmond": None}[place]
        rows = [{"place": "Bondi", "state": ""}, {"place": "Richmond", "state": ""}, {"place": "Fitzroy", "state": "VIC"},
                {"place": "", "state": ""}, {"place": "Bondi", "state": ""}]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "suburb_states.rec"
            update.fill_states(rows, path, lookup)
            self.assertEqual([r["state"] for r in rows], ["NSW", "", "VIC", "", "NSW"])
            self.assertEqual(sorted(asked), ["Bondi", "Richmond"])  # each suburb once; Fitzroy already has a state
            rows2 = [{"place": "Bondi", "state": ""}, {"place": "Richmond", "state": ""}]
            update.fill_states(rows2, path, lambda place: self.fail("looked up again"))  # kept, including 'not sure'
            self.assertEqual([r["state"] for r in rows2], ["NSW", ""])
            def down(place): raise OSError("offline")
            rows3 = [{"place": "Carlton", "state": ""}]
            update.fill_states(rows3, path, down)  # a failed lookup is retried next run, never stored
            self.assertEqual(rows3[0]["state"], "")
            self.assertNotIn("Carlton", path.read_text())

    def test_nationbuilder_empty_calendar_is_fine_but_a_changed_page_is_not(self):
        today = date(2026, 12, 23)
        self.assertEqual(sources.SOURCES["ajp-vic"][2](fixtures.get, today), [])
        self.assertEqual(sources.SOURCES["family-first"][2](fixtures.get, today), [])
        other = lambda url, raw=False: fixtures.BeautifulSoup("<html><body class='home'><h1>Welcome</h1></body></html>", "html.parser")
        with self.assertRaises(ValueError):
            sources.SOURCES["ajp-vic"][2](other, today)
        rows, problems, _ = update.collect(fixtures.get, today, [], {k: sources.SOURCES[k] for k in ("ajp-vic", "pocock")})
        self.assertEqual((problems, len(rows)), ({}, 3))

    def test_local_only_sites_are_skipped_on_github_and_keep_their_status(self):
        import os, requests
        today = date(2026, 12, 23)
        old = [{"source": "pocock", "uid": "u1", "title": "Old", "start": "2027-02-01T09:00", "end": "", "place": "", "state": "ACT",
                "url": "https://www.davidpocock.com.au/x", "party": "david-pocock", "lean": "unplaced"}]
        asked = []
        def refuse(url, raw=False):
            asked.append(url)
            response = requests.Response(); response.status_code = 403
            raise requests.HTTPError("403 Forbidden", response=response)
        try:
            os.environ["GITHUB_ACTIONS"] = "true"
            rows, problems, _ = update.collect(update.routed(refuse), today, old, {"pocock": sources.SOURCES["pocock"]})
            self.assertEqual((asked, problems, [r["uid"] for r in rows]), ([], {}, ["u1"]))  # not asked, not failed, old events kept
            # a watched page that blocks only GitHub keeps what the maintainer's computer last saw
            parties = {"labor-wa": update.PARTIES["labor-wa"]}
            kept = update.check_watched(refuse, parties, {}, {"labor-wa": "no events listed"})
            self.assertEqual(kept["labor-wa"], "no events listed")
            fresh = update.check_watched(refuse, parties, {}, {})
            self.assertEqual(fresh["labor-wa"], update.BLOCKED)  # never seen before: recorded as seen
            os.environ["GITHUB_ACTIONS"] = "false"  # on the maintainer's computer a block is a real result
            self.assertEqual(update.check_watched(refuse, parties, {}, {"labor-wa": "no events listed"})["labor-wa"], update.BLOCKED)
            rows, problems, _ = update.collect(update.routed(refuse), today, old, {"pocock": sources.SOURCES["pocock"]})
            self.assertIn("pocock", problems)  # locally a 403 is a failure worth knowing about
        finally:
            os.environ.pop("GITHUB_ACTIONS", None)

    def test_empty_humanitix_host_is_not_a_failure(self):
        rows, problems, _ = update.collect(fixtures.get, TODAY, [], {k: v for k, v in update.SOURCES.items() if k == "dod"})
        self.assertEqual((rows, problems), ([], {}))

    def test_greens(self):
        rows = sources.greens(fixtures.get, TODAY)
        events = by_title(rows)
        self.assertEqual(len({r["uid"] for r in rows}), len(rows))
        self.assertFalse([t for t in events if "shift" in t.lower()])
        self.assertEqual(events["Paint for treaty: Springvale"]["start"], "2026-12-18T16:00")
        self.assertEqual(events["Paint for treaty: Springvale"]["place"], "Springvale")
        self.assertEqual(events["Local meetings: North-Eastern Metro"]["place"], "")
        self.assertEqual(events["Blak Greens January Meeting"]["place"], "Online")
        self.assertIn("Queer Greens Pride march", events)  # no booking-path prefix
        # Only shifts were listed, so one all-day entry
        self.assertEqual(events["Midsumma carnival"]["start"], "2027-01-17")
        self.assertEqual(events["Pride street party"]["place"], "Fitzroy")
        # 38 cards: 5 treaty BBQ shifts drop; 4 Midsumma and 3 street party shifts become 1 each
        self.assertEqual(len(rows), 39 - 5 - 3 - 2)

    def test_vicsoc(self):
        events = by_title(sources.vicsoc(fixtures.get, TODAY))
        self.assertEqual(len(events), 18)
        self.assertEqual(events["Preston Campaign Debrief & Celebration!"]["start"], "2026-12-18T18:00")
        filled = [e for e in sources.vicsoc(fixtures.get, TODAY) if e["uid"] == f"vicsoc-{fixtures.BLANK}"]
        self.assertEqual([(e["place"], e["state"]) for e in filled], [("Brunswick", "VIC")])  # from its own page, no street

    def test_xr_keeps_victoria(self):
        events = sources.xr(fixtures.get, TODAY)
        self.assertEqual(sorted((e["start"], e["state"]) for e in events), [("2026-12-18", "VIC"), ("2027-01-08", "VIC")])

    def test_vicsoc_year(self):
        self.assertEqual(sources.find_year("Mon", "4 Jan", None, TODAY).year, 2027)
        self.assertEqual(sources.find_year("Thu", "31 Dec", None, date(2027, 1, 2)).year, 2026)
        with self.assertRaises(ValueError):
            sources.find_year("Tue", "4 Jan", "2027", TODAY)

    def test_handover_reads_only_open_tabs_of_blocked_groups(self):
        import handover

        class Tab:  # has no goto, click or close: the reader must not need them
            def __init__(self, url, title, body):
                self.url, self._title, self._body = url, title, body

            def title(self):
                return self._title

            def inner_text(self, _):
                if self._body is None:
                    raise AssertionError("read a tab that isn't ours")
                return self._body

        parties = {i: {"events_url": f"https://www.{i}.org/events", "name": i} for i in ("aa", "bb", "cc")}
        pages = handover.blocked_pages([{"party": "aa", "result": "blocked"}, {"party": "cc", "result": "works"}],
                                       [{"party": "bb", "status": "blocked by a bot check"},
                                        {"party": "cc", "status": "blocked by a bot check"}], parties)
        self.assertEqual(set(pages), {"aa", "bb"})  # cc loads in the --browser window
        found = handover.read_tabs([Tab("https://aa.org/events", "Events", "Forum, 3 Feb"),
                                    Tab("https://www.bb.org/events", "Just a moment...", "Performing security verification"),
                                    Tab("https://bb.org/events", "403 Forbidden", "403 Forbidden. Access denied!"),
                                    Tab("https://mail.example/", "Mail", None)], pages)
        self.assertEqual([(f[0], f[2]) for f in found], [("aa", "Forum, 3 Feb"), ("bb", None), ("bb", None)])

    def test_hand_kept_places_fill_only_what_the_listing_left_out(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "event_places.rec"
            tables.write(path, [{"uid": "a", "place": "Newtown", "state": "NSW", "found_at": "https://x.org"},
                                {"uid": "b", "place": "Newtown", "state": "NSW", "found_at": "https://x.org"}])
            rows = [{"uid": "a", "place": "", "state": ""}, {"uid": "b", "place": "Glebe", "state": "NSW"},
                    {"uid": "c", "place": "", "state": "VIC"}]
            update.fill_places(rows, path)
        self.assertEqual([(r["place"], r["state"]) for r in rows], [("Newtown", "NSW"), ("Glebe", "NSW"), ("", "VIC")])

    def test_two_councils_meeting_on_one_day_stay_apart(self):
        row = {"title": "Council meeting", "start": "2027-02-22", "state": "VIC", "place": ""}
        rows = [{**row, "source": "whitehorse"}, {**row, "source": "boroondara", "title": "Council Meeting"}]
        self.assertEqual(len(update.drop_repeats(rows)), 2)
        self.assertEqual(len(update.drop_repeats([{**r, "source": s} for r, s in zip(rows, ("greens", "xr"))])), 1)

    def test_postcode_centres(self):
        codes = json.loads((Path(update.ROOT) / "docs" / "postcodes.json").read_text())
        self.assertGreater(len(codes), 2500)
        self.assertTrue(all(len(c) == 4 and -44 < lat < -9 and 112 < lon < 154 and size > 0 for c, (lat, lon, size, _) in codes.items()))
        lat, lon, _, name = codes["3056"]
        self.assertEqual(name, "Brunswick")
        spots = json.loads((Path(update.ROOT) / "docs" / "places.json").read_text())
        self.assertEqual(set(spots), set(sources.STATES))
        for state, rows in spots.items():  # each can be told apart by its name, state and (when repeated) postcode
            labels = [(r[0].lower(), *r[3:]) for r in rows]
            self.assertEqual(len(labels), len(set(labels)), state)
            outlines = Path(update.ROOT) / "docs" / "suburbs" / f"{state.lower()}.json"
            if outlines.exists():  # every suburb on the map can be clicked
                self.assertEqual({s["n"].lower() for s in json.loads(outlines.read_text())["suburbs"]} - {r[0].lower() for r in rows}, set(), state)
        self.assertTrue(abs(lat + 37.767) < .05 and abs(lon - 144.96) < .05)

    def test_a_webinar_with_no_place_is_online(self):
        self.assertEqual(sources.event("x", "Webinar: Digital health", "2027-02-17", "https://x.org")["state"], "online")
        self.assertEqual(sources.event("x", "Webinar night", "2027-02-17", "https://x.org", place="Carlton", state="VIC")["place"], "Carlton")

    def test_fusion_may_be_empty_only_when_its_page_says_so(self):
        from bs4 import BeautifulSoup
        quiet = BeautifulSoup("<main><p>There is nothing to show here yet.</p></main>", "html.parser")
        self.assertEqual(sources.fusion(lambda url: quiet, TODAY), [])
        changed = BeautifulSoup("<main><p>Our new events page</p></main>", "html.parser")
        with self.assertRaises(ValueError):
            sources.fusion(lambda url: changed, TODAY)

    def test_fusion_keeps_suburb_only(self):
        (row,) = sources.fusion(fixtures.get, TODAY)
        self.assertEqual((row["start"], row["end"]), ("2026-12-31T12:00", "2026-12-31T15:00"))
        self.assertEqual(row["place"], "Brunswick")

    def test_greenleft_every_state(self):
        events = by_title(sources.greenleft(fixtures.get, TODAY))
        self.assertEqual(len(events), 6)
        picket = events["Weekly Friday picket"]
        # Other states come from the listing alone (no request for the event page).
        self.assertEqual((picket["place"], picket["state"], picket["start"]), ("Newcastle", "NSW", "2026-12-18"))
        self.assertEqual(events["Rally at Parliament: Together for Treaty"]["state"], "VIC")
        conference = events["21st Socialist Alliance National Conference"]
        self.assertEqual((conference["start"], conference["end"]), ("2027-01-08T18:30", "2027-01-10T18:00"))
        self.assertEqual(conference["place"], "Djilang / Geelong")
        party = events["Socialist Alliance 2026 End of Year Party in Naarm/Melbourne"]
        self.assertEqual((party["start"], party["end"], party["place"]),
                         ("2026-12-19T13:00", "2026-12-19T17:00", "Coburg"))

    def test_greenleft_new_year(self):
        self.assertEqual(sources.greenleft_time("1:00am Friday 01 January", date(2026, 12, 31)), "2027-01-01T01:00")


class Update(unittest.TestCase):
    old = {"uid": "a-past", "source": "a", "party": "greens", "lean": "left", "title": "Past", "start": "2026-12-01", "end": "", "place": "", "url": "https://x.org"}
    gone = {**old, "uid": "a-gone", "title": "Cancelled", "start": "2026-12-30"}
    new = {"uid": "a-new", "title": "New", "start": "2027-01-01", "end": "", "place": "", "state": "VIC", "url": "https://x.org"}

    def run_collect(self, fetch, previous=None, party="greens"):
        status = [{"source": "a", "last_ok": "2026-12-01", "error": ""}]
        return update.collect(None, TODAY, previous or [self.old, self.gone], {"a": ("A", party, fetch)}, status)

    def test_success_keeps_past_and_drops_cancelled(self):
        rows, problems, status = self.run_collect(lambda get, today: [self.new])
        self.assertEqual({r["uid"] for r in rows}, {"a-past", "a-new"})
        self.assertEqual(status, [{"source": "a", "last_ok": "2026-12-18", "error": ""}])

    def test_failure_or_empty_keeps_everything(self):
        def broken(get, today):
            raise RuntimeError("boom")
        for fetch in (broken, lambda get, today: []):
            rows, problems, status = self.run_collect(fetch)
            self.assertEqual({r["uid"] for r in rows}, {"a-past", "a-gone"})
            self.assertEqual(status[0]["last_ok"], "2026-12-01")
            self.assertTrue(status[0]["error"])

    def test_lean_comes_from_parties_csv(self):
        rows, _, _ = self.run_collect(lambda get, today: [], party="one-nation")
        self.assertEqual({r["lean"] for r in rows}, {"right"})

    def test_bad_rows_are_refused(self):
        good = {**self.new, "party": "greens", "lean": "left"}
        update.check(good)
        for change in ({"url": "javascript:x"}, {"start": "20/1/2027"}, {"title": ""}, {"party": "nope"}):
            with self.assertRaises(ValueError):
                update.check({**good, **change})


class Watch(unittest.TestCase):
    def status(self, page):
        def get(url):
            if page is None:
                raise RuntimeError("down")
            return fixtures.BeautifulSoup(page, "html.parser")
        parties = {"x": {"name": "X", "events_url": "https://x.org", "empty_text": "No events"}}
        return update.check_watched(get, parties, {})["x"]

    def test_statuses(self):
        self.assertEqual(self.status("<p>No\n events.</p>"), "no events listed")
        self.assertEqual(self.status("<p>Conference</p>"), "page has changed, may list events")
        self.assertEqual(self.status(None), "could not be checked")

    def test_social_pages_are_linked_but_never_requested(self):
        def get(url):
            raise AssertionError("requested " + url)
        parties = {"x": {"name": "X", "events_url": "https://www.facebook.com/x/events", "empty_text": ""}}
        self.assertEqual(update.check_watched(get, parties, {})["x"], "behind a login")
        # a card for such a group says so, rather than "no events"
        pid = next(iter(update.PARTIES))
        self.assertIn("needs a login", site_builder.party_state(pid, {}, {pid: "behind a login"}))

    def test_parties_with_a_reader_are_not_watched(self):
        watched = update.check_watched(fixtures.get, update.PARTIES, update.SOURCES)
        self.assertNotIn("greens", watched)
        self.assertEqual(watched["labor"], "no events listed")
        self.assertNotIn("animal-justice", watched)  # read now, by the NationBuilder reader
        self.assertEqual(watched["libertarian"], "no events listed")


class FakePage:
    """Stands in for a Playwright page: shows each (status, title, body) in turn as visits and polls happen."""
    def __init__(self, *views):
        self.views, self.polls = list(views), 0

    def goto(self, url, **kw):
        self.url, self.polls = url, 0
        return type("R", (), {"status": self.views[0][0]})()

    def wait_for_load_state(self, *a, **kw):
        pass

    def _view(self):
        return self.views[min(self.polls, len(self.views) - 1)]

    def inner_text(self, sel):
        self.polls += 1
        return self._view()[2]

    def title(self):
        return self._view()[1]

    def content(self):
        return f"<html><body>{self._view()[2]}</body></html>"


class Cobrowse(unittest.TestCase):
    REAL = "Events " * 100

    def test_telling_a_refusal_from_a_page(self):
        self.assertTrue(browser.looks_blocked(200, "Just a moment...", "Checking"))
        self.assertTrue(browser.looks_blocked(403, "", ""))
        self.assertFalse(browser.looks_blocked(200, "Events", self.REAL))
        self.assertFalse(browser.looks_blocked(200, "Just a moment for the climate", self.REAL * 10))

    def test_reads_the_page(self):
        with browser.Browser(delay=0, launch=lambda: FakePage((200, "Events", self.REAL))) as b:
            self.assertIn("Events", b.get("https://x.org").get_text())

    def test_waits_only_once_a_run_for_a_site_that_stays_blocked(self):
        page = FakePage((403, "Just a moment...", "Checking"))
        with browser.Browser(delay=0, patience=0, launch=lambda: page) as b, unittest.mock.patch("time.sleep"):
            with self.assertRaises(RuntimeError):
                b.get("https://x.org/events")
            looked = page.polls
            self.assertEqual(update.browser_check(b, "https://x.org/events"), "blocked")
            self.assertEqual(page.polls, looked)  # not opened again
            self.assertEqual(list(b.refused), ["x.org"])

    def test_waits_for_the_visitor_to_pass_a_check(self):
        page = FakePage((403, "Just a moment...", "Checking"), (403, "Just a moment...", "Checking"), (200, "Events", self.REAL))
        with browser.Browser(delay=0, patience=30, launch=lambda: page) as b, \
                unittest.mock.patch("time.sleep"):
            self.assertIn("Events", b.get("https://x.org").get_text())

    def test_gives_up_when_no_one_clicks(self):
        page = FakePage((403, "Just a moment...", "Checking"))
        with browser.Browser(delay=0, patience=0, launch=lambda: page) as b, unittest.mock.patch("time.sleep"):
            with self.assertRaisesRegex(RuntimeError, "still blocked"):
                b.get("https://x.org")
        with browser.Browser(delay=0, headless=True, launch=lambda: page) as b:
            with self.assertRaisesRegex(RuntimeError, "checking for a human"):
                b.get("https://x.org")

    def test_a_site_that_redirects_itself_is_read_where_it_lands(self):
        page = FakePage((200, "Events", self.REAL))
        real_goto = page.goto

        def goto(url, **kw):
            real_goto(url)
            raise RuntimeError("Page.goto: Navigation to x is interrupted by another navigation to y")
        page.goto = goto
        with browser.Browser(delay=0, launch=lambda: page) as b:
            self.assertIn("Events", b.get("https://x.org").get_text())

    def test_only_listed_sites_use_the_browser(self):
        self.assertTrue(sources.needs_browser("https://citizensparty.org.au/events"))
        self.assertTrue(sources.needs_browser("https://www.eventbrite.com.au/o/x"))
        self.assertFalse(sources.needs_browser("https://greens.org.au/events"))
        self.assertFalse(sources.needs_browser("https://notcitizensparty.org.au/"))

    def test_routing(self):
        seen = []
        plain = lambda url: seen.append(("plain", url)) or "p"
        win = type("B", (), {"get": lambda self, url: seen.append(("browser", url)) or "b"})()
        self.assertEqual(update.routed(plain, win)("https://citizensparty.org.au/e"), "b")
        self.assertEqual(update.routed(plain, win)("https://greens.org.au/e"), "p")
        with self.assertRaises(sources.NeedsBrowser):
            update.routed(plain)("https://citizensparty.org.au/e")

    def test_without_a_browser_old_results_are_kept(self):
        def fetch(get, today):
            get("https://citizensparty.org.au/events")
        old = [{"uid": "u", "source": "k", "party": "greens", "lean": "left", "title": "T", "start": "2027-02-01",
                "end": "", "place": "", "state": "VIC", "url": "https://x.org"}]
        status = [{"source": "k", "last_ok": "2026-12-01", "error": ""}]
        rows, problems, status = update.collect(update.routed(fixtures.get), TODAY, old, {"k": ("K", "greens", fetch)}, status)
        self.assertEqual((len(rows), problems, status[0]["last_ok"]), (1, {}, "2026-12-01"))
        parties = {"x": {"name": "X", "events_url": "https://citizensparty.org.au/events", "empty_text": "No events"}}
        found = update.check_watched(update.routed(fixtures.get), parties, {}, {"x": "no events listed"})
        self.assertEqual(found, {"x": "no events listed"})
        self.assertEqual(update.check_watched(update.routed(fixtures.get), parties, {}), {"x": "check by hand"})


class KeyDates(unittest.TestCase):
    def test_a_commemoration_explains_itself_and_links_to_more(self):
        march = next(k for k in site_builder.KEYDATES["2027-01-31"] if k["label"] == "Midsumma Pride March")
        self.assertTrue(march["about"] and march["more"].startswith("https://"))
        day = site_builder.keydates("2027-01-31", "small")
        self.assertIn("◆ Midsumma Pride March", day)
        self.assertIn(f'<a href="{march["more"]}">More</a>', day)
        self.assertIn(march["about"][:30], site_builder.keydates("2027-01-31", "div"))  # tooltip
        self.assertNotIn(">More<", site_builder.keydates("2027-01-31", "div"))  # tiny cells stay short

    def test_commemoration_days_and_periods_are_tinted(self):
        days = site_builder.OBSERVANCE_DAYS
        self.assertEqual(days["2027-03-08"], "all")  # International Women's Day
        self.assertEqual(days["2027-01-18"], "VIC")  # inside the Midsumma Festival
        self.assertEqual(days["2027-01-31"], "VIC")  # the Pride March
        self.assertEqual((days["2027-05-27"], days["2027-06-03"]), ("all", "all"))  # National Reconciliation Week
        self.assertNotIn("2027-12-25", days)  # Christmas Day is a holiday, not a commemoration
        self.assertEqual(site_builder.observance_attrs("2027-01-18"), ' data-obs="VIC"')
        self.assertEqual(site_builder.observance_attrs("2027-12-25"), "")

    def test_the_last_day_of_a_commemoration_gets_a_border(self):
        ends = site_builder.OBSERVANCE_ENDS
        self.assertEqual((ends["2027-02-07"], ends["2027-06-03"], ends["2027-07-11"]), ("VIC", "all", "all"))
        self.assertEqual((ends["2027-01-31"], ends["2027-03-08"]), ("VIC", "all"))  # a single day ends itself
        self.assertNotIn("2027-01-18", ends)  # the middle of a period does not
        self.assertEqual(site_builder.observance_attrs("2027-02-07"), ' data-obs="VIC" data-obs-end="VIC"')
        self.assertEqual(site_builder.observance_attrs("2027-01-18"), ' data-obs="VIC"')
        for days in site_builder.KEYDATES.values():  # no text marker: the border says it
            self.assertFalse([k for k in days if k["label"].startswith("Last day")])

    def test_a_date_with_no_context_shows_no_more_link(self):
        self.assertNotIn("More", site_builder.keydates("2027-01-26", "small"))  # a public holiday

    def test_every_more_link_is_a_web_link(self):
        for days in site_builder.KEYDATES.values():
            for k in days:
                self.assertTrue(not k["more"] or k["more"].startswith(("http://", "https://")), k["label"])
        self.assertIn("About", site_builder.sources_page([], {}, NOW, 0))


class Export(unittest.TestCase):
    def test_sources_json(self):
        data = json.loads(site_builder.sources_data([], {"citizens-party": "no events listed"}, NOW))
        by_id = {s["id"]: s for s in data["sources"]}
        rahu = by_id["rahu-ical"]
        self.assertEqual((rahu["our_access"], rahu["needs_browser"]), ("iCal feed", False))
        self.assertTrue(rahu["our_url"].endswith("basic.ics"))
        self.assertEqual(rahu["human_url"], "https://www.rahu.org.au/events")  # what a person opens
        self.assertEqual(by_id["greens"]["our_access"], "page layout")
        self.assertEqual(by_id["greens"]["human_url"], by_id["greens"]["our_url"])
        self.assertTrue(by_id["citizens-party"]["needs_browser"])
        self.assertEqual((by_id["citizens-party"]["our_access"], by_id["citizens-party"]["status"]), ("watched", "no events listed"))
        self.assertTrue(all(s["human_url"].startswith("http") and s["our_url"].startswith("http") for s in data["sources"]))
        self.assertEqual(len({s["id"] for s in data["sources"]}), len(data["sources"]))


class Site(unittest.TestCase):
    rows = [
        {**Update.new, "source": "greens", "party": "greens", "lean": "left", "title": "Stall; tea, <b>cake</b>", "start": "2026-12-20", "end": ""},
        {**Update.new, "uid": "b", "source": "vicsoc", "party": "victorian-socialists", "lean": "left", "title": "Treaty rally", "start": "2027-01-08T18:30", "end": "2027-01-10T18:00"},
    ]
    status = [{"source": "fusion", "last_ok": "2026-12-01", "error": "x"}, {"source": "greens", "last_ok": "2026-12-18", "error": ""}]

    def test_page(self):
        right = {**self.rows[0], "uid": "r", "source": "manual", "party": "one-nation", "lean": "right", "title": "Right rally"}
        html = site_builder.page(self.rows + [right], self.status, {"labor": "no events listed"}, NOW)
        self.assertEqual(html.count("<table>"), 12)
        self.assertEqual(html.count('<table class="big"'), 12)
        self.assertNotIn("<b>cake", html)
        self.assertNotIn("{{", html)
        self.assertIn("6:30pm to 6pm, 10 Jan", html)
        self.assertIn("Not refreshed in the last update: Fusion", html)
        self.assertIn("Events last collected 18 December 2026", html)
        self.assertIn("Made with AI", html)
        self.assertIn('data-default="left unplaced"', html)
        self.assertIn('name="lean" value="right"', html)
        self.assertNotIn('name="lean" value="unplaced"', html)
        self.assertIn('data-tags="key rally treaty"', html)
        self.assertIn('value="volunteer"', html)  # "Stall"
        self.assertIn('src="logos/labor.jpg"', html)
        self.assertIn('name="party" value="labor"', html)  # listed even with no events
        self.assertIn('(no events)', html)
        self.assertNotIn('value="free-palestine"', html)
        self.assertIn('data-party="victorian-socialists"', html)
        self.assertIn("Events page has no events listed", html)
        self.assertIn("No events page found (checked 18 December 2026)", html)  # Liberal

    def test_map(self):
        import tempfile
        from pathlib import Path
        rows = [{"place": "Brunswick", "state": "VIC"}, {"place": "ST KILDA", "state": "VIC"}, {"place": "Online", "state": "online"},
                {"place": "", "state": "VIC"}, {"place": "Nowhere", "state": "VIC"}, {"place": "Richmond", "state": "NSW"}]
        asked = []
        def lookup(place):
            asked.append(place)
            return None if place.startswith("nowhere") else (-37.8, 145.0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "localities.rec"
            update.locate(rows, path, lookup)
            update.locate(rows, path, lookup)  # cached: nothing asked again
            saved = update.read_table(path)
        self.assertEqual(asked, ["brunswick, Victoria", "nowhere, Victoria", "richmond, New South Wales", "st kilda, Victoria"])
        self.assertEqual([(r["place"], r["lat"]) for r in saved],
                         [("brunswick, vic", "-37.8"), ("nowhere, vic", ""), ("richmond, nsw", "-37.8"), ("st kilda, vic", "-37.8")])
        html = site_builder.page(self.rows, self.status, {}, NOW)
        self.assertIn('data-view="map"', html)
        self.assertIn('id="pins"', html)
        self.assertIn('data-start="2027-01-08"', html)

    def test_greenleft_address_parts(self):
        from bs4 import BeautifulSoup
        html = ('<main><h2>Where</h2><p>Trades Hall<br><span class="locality">Carlton</span> '
                '<span class="administrative-area">VIC</span> <span class="postal-code">3053</span></p></main>')
        e = sources.greenleft_event(BeautifulSoup(html, "html.parser"), "https://x/2027-01/event/a", "T", date(2027, 1, 2))
        self.assertEqual((e["place"], e["state"]), ("Carlton", "VIC"))

    def test_state_branches_share_their_partys_logo_and_are_watched(self):
        self.assertEqual(site_builder.logo("labor-nsw"), site_builder.logo("labor"))
        self.assertTrue(site_builder.logo("labor-nsw"))
        self.assertEqual(site_builder.logo("some-new-party"), "")
        self.assertIn("labor-nsw", update.PARTIES)
        watched = update.check_watched(fixtures.get, {k: v for k, v in update.PARTIES.items() if k == "labor-nsw"}, {})
        self.assertEqual(watched["labor-nsw"], "no events listed")

    def test_sources_page_shows_logos_only_where_they_exist(self):
        with_logo = next(p for p in site_builder.PARTIES if site_builder.logo(p))
        self.assertIn(f'<img class="logo" src="{site_builder.logo(with_logo)}"', site_builder.named(with_logo))
        # Every party and group may have a logo, so take one away to check the other case.
        with unittest.mock.patch.object(site_builder, "logo", return_value=""):
            self.assertNotIn("<img", site_builder.named(with_logo))
        html = site_builder.sources_page([], {}, NOW, 0)
        self.assertGreater(html.count('<img class="logo"'), 20)  # in the status table (and the others)

    def test_every_page_has_the_same_top_bar(self):
        pages = {"calendar": site_builder.page([], [], {}, NOW), "sources": site_builder.sources_page([], {}, NOW, 0),
                 "admins": site_builder.admin_page(NOW)}
        for current, html in pages.items():
            self.assertEqual(html.count('<nav class="site"'), 1, current)
            bar = html[html.index('<nav class="site"'):].split("</nav>")[0]
            for _, href, label in site_builder.SITE_PAGES:
                self.assertIn(f'href="{href}"', bar, (current, href))
            self.assertEqual(bar.count("aria-current"), 1, current)  # one page marked as current
            self.assertIn("nav.site {", html)  # and the bar is styled
        self.assertIn('aria-current="page">How events are collected', pages["sources"])
        self.assertIn('aria-current="page">Calendar', pages["calendar"])

    def test_the_examples_for_admins_really_work(self):
        # The iCal example, read the way a real feed is read.
        import icalendar
        cal = icalendar.Calendar.from_ical(site_builder.EXAMPLE_ICAL.replace("\n", "\r\n"))
        event = next(iter(cal.walk("VEVENT")))
        self.assertEqual(str(event["SUMMARY"]), "Renters' rights forum")
        self.assertEqual(event["DTSTART"].dt.isoformat(), "2027-03-01T07:30:00+00:00")
        # The schema.org example, read by the same code that reads Humanitix hosts.
        data = json.loads(site_builder.EXAMPLE_JSONLD.split(">", 1)[1].rsplit("</script", 1)[0])
        parsed = [sources.humanitix_event(e, "https://example.org") for e in sources.ld_events(data)]
        self.assertEqual(len(parsed), 1)
        self.assertEqual((parsed[0]["start"], parsed[0]["end"], parsed[0]["place"], parsed[0]["state"]),
                         ("2027-03-01T18:30", "2027-03-01T20:30", "Fitzroy", "VIC"))
        self.assertIn('datetime="2027-03-01T18:30+11:00"', site_builder.EXAMPLE_HTML)
        # And the page shows them, with links to learn more.
        html = site_builder.admin_page(NOW)
        self.assertEqual(html.count("<details>"), 6)
        for link in ("en.wikipedia.org/wiki/ICalendar", "rfc5545", "schema.org/Event", "validator.schema.org",
                     "developer.mozilla.org", "icalendar.org/validator"):
            self.assertIn(link, html)
        self.assertIn("&lt;script type=&quot;application/ld+json&quot;&gt;", html)  # example code is escaped, not live
        # The pointer-list examples are valid too, and say the same things.
        import xml.etree.ElementTree as ET
        listed = json.loads(site_builder.EXAMPLE_FEEDS_JSON)
        self.assertEqual(listed["feeds"][0]["type"], "text/calendar")
        outlines = ET.fromstring(site_builder.EXAMPLE_OPML.split("?>", 1)[1]).findall(".//outline[@url]")
        self.assertEqual({o.get("type") for o in outlines}, {"text/calendar", "link", "include"})
        self.assertIn('rel="alternate"', site_builder.EXAMPLE_LINK)

    def test_feeds_list_in_json_and_opml(self):
        import xml.etree.ElementTree as ET
        status = [{"source": "greens", "last_ok": "2026-12-24", "error": ""}]
        data = json.loads(site_builder.feeds_json(status, {}, NOW))
        urls = [f["url"] for f in data["feeds"]]
        self.assertIn(site_builder.SITE_URL + "events-vic.ics", urls)
        self.assertIn(site_builder.SITE_URL + "events.json", urls)
        self.assertTrue(data["follows"])
        self.assertTrue(all(f["url"].startswith("http") for f in data["follows"]))
        self.assertEqual(len({f["url"] for f in data["follows"]}), len(data["follows"]))  # no repeats
        self.assertNotIn("facebook.com", " ".join(f["url"] for f in data["follows"]))  # logins aren't passed on
        opml = ET.fromstring(site_builder.feeds_opml(status, {}, NOW).split("?>", 1)[1])
        self.assertEqual(opml.get("version"), "2.0")
        outlines = opml.findall(".//outline[@url]")
        self.assertEqual(len(outlines), len(data["feeds"]) + len(data["follows"]))
        self.assertTrue(all(o.get("type") in ("text/calendar", "application/json", "link") for o in outlines))

    def test_logos_are_sized_on_every_page_that_shows_them(self):
        for html in (site_builder.admin_page(NOW), site_builder.sources_page([], {}, NOW, 0)):
            self.assertIn("td img.logo { height: 1.4rem", html)

    def test_json_and_admin_table_share_one_score(self):
        watched = {"labor-nsw": "no events listed", "labor-wa": "check by hand"}
        data = json.loads(site_builder.sources_data([], watched, NOW))["sources"]
        by_party = {s["party"]: s for s in data}
        self.assertEqual((by_party["labor-nsw"]["score"], by_party["labor-nsw"]["accessibility"]), ("yellow", "Open: page loads"))
        self.assertEqual(by_party["labor-wa"]["score"], "red")
        html = site_builder.admin_page(NOW, [], watched, [])
        for s in data:
            self.assertEqual(s["score"], site_builder.LIGHTS[site_builder.accessibility(s["party"], {}, watched)[0]])
        self.assertIn(site_builder.light("Open: page loads"), html)

    def test_a_bot_block_is_recorded_not_bypassed(self):
        import requests
        def refuse(code):
            def get(url, raw=False):
                response = requests.Response(); response.status_code = code
                raise requests.HTTPError(f"{code} refused", response=response)
            return get
        parties = {"labor-nsw": update.PARTIES["labor-nsw"], "labor-wa": update.PARTIES["labor-wa"]}
        for code in (403, 429):
            self.assertEqual(update.check_watched(refuse(code), parties, {})["labor-wa"], "blocked by a bot check")
        # a missing page is not a bot block
        self.assertNotEqual(update.check_watched(refuse(404), parties, {})["labor-wa"], "blocked by a bot check")
        level, why = site_builder.accessibility("labor-wa", {}, {"labor-wa": "blocked by a bot check"})
        self.assertEqual((level, site_builder.LIGHTS[level]), ("Blocks bots", "red"))
        self.assertIn("never try to get around", why)
        # and the whole site still builds with that status in the data (a missing wording once crashed it)
        watched = {"labor-wa": "blocked by a bot check"}
        self.assertIn("bot check", site_builder.sources_page([], watched, NOW, 0))
        self.assertIn("Blocks bots", site_builder.admin_page(NOW, [], watched, []))
        self.assertIn("labor-wa", site_builder.sources_data([], watched, NOW))

    def test_browser_results_are_recorded_and_scored(self):
        class Window:
            def __init__(self, outcome): self.outcome = outcome
            def get(self, url):
                if isinstance(self.outcome, Exception): raise self.outcome
        self.assertEqual(update.browser_check(Window(None), "https://x"), "works")
        self.assertEqual(update.browser_check(Window(RuntimeError("https://x: still blocked after 30s")), "https://x"), "blocked")
        self.assertEqual(update.browser_check(Window(RuntimeError("https://x is checking for a human")), "https://x"), "blocked")
        self.assertEqual(update.browser_check(Window(ValueError("certificate")), "https://x"), "error")
        parties = {"labor-wa": update.PARTIES["labor-wa"], "labor-nsw": update.PARTIES["labor-nsw"]}
        tried = update.check_in_browser(Window(None), parties, {"labor-wa": update.BLOCKED, "labor-nsw": "no events listed"},
                                        date(2026, 12, 23), {"old": {"result": "works", "date": "2026-12-01"}})
        self.assertEqual(set(tried), {"old", "labor-wa"})  # only the page plain requests could not get, plus what was kept
        blocked = {"labor-wa": "blocked by a bot check"}
        self.assertEqual(site_builder.accessibility("labor-wa", {}, blocked)[0], "Blocks bots")
        level, why = site_builder.accessibility("labor-wa", {}, blocked, {"labor-wa": "works"})
        self.assertEqual(level, "Needs a browser window"); self.assertIn("real browser window gets in", why)
        level, why = site_builder.accessibility("labor-wa", {}, blocked, {"labor-wa": "blocked"})
        self.assertEqual(level, "Blocks bots"); self.assertIn("Still blocked in a real browser", why)
        level, why = site_builder.accessibility("reform-australia", {}, {}, {"reform-australia": "blocked"})
        self.assertEqual(level, "Blocks bots")  # a site with no events page we could see, behind a bot check
        data = json.loads(site_builder.sources_data([], blocked, NOW, {"labor-wa": "works"}))["sources"]
        self.assertEqual({s["party"]: s["real_browser"] for s in data}["labor-wa"], "works")
        self.assertEqual({s["party"]: s["real_browser"] for s in data}["labor-nsw"], "not tried")

    def test_local_only_readers_are_scored_and_exported(self):
        level, why = site_builder.accessibility("david-pocock", {}, {})
        self.assertEqual((level, site_builder.LIGHTS[level]), ("Needs a local run", "yellow"))
        self.assertIn("GitHub", why)
        data = {s["id"]: s for s in json.loads(site_builder.sources_data([], {}, NOW))["sources"]}
        self.assertTrue(data["pocock"]["local_only"])
        self.assertFalse(data["greens"]["local_only"])

    def test_every_level_has_a_traffic_light(self):
        self.assertEqual(set(site_builder.LIGHTS), set(site_builder.ACCESS_ORDER))
        self.assertIn("light green", site_builder.light("Open: iCal feed"))
        self.assertIn("light yellow", site_builder.light("Needs a browser window"))
        self.assertIn("light red", site_builder.light("Couldn't read it"))
        html = site_builder.admin_page(NOW)
        self.assertIn("Green</span>", html)  # the colour is always also written as a word
        self.assertIn("<th>Score</th>", html)

    def test_admin_page_grades_every_group(self):
        html = site_builder.admin_page(NOW, [], {"labor-nsw": "no events listed", "labor-wa": "check by hand"}, [])
        self.assertIn('id="accessibility"', html)
        for pid in site_builder.PARTIES:
            self.assertIn(site_builder.escape(site_builder.PARTIES[pid]["name"]), html)
        self.assertEqual(site_builder.accessibility("labor-nsw", {}, {"labor-nsw": "no events listed"})[0], "Open: page loads")
        self.assertEqual(site_builder.accessibility("labor-wa", {}, {"labor-wa": "check by hand"})[0], "Couldn't read it")
        self.assertEqual(site_builder.accessibility("greens", {}, {})[0], "Open: page layout")
        levels = {site_builder.accessibility(p, {}, {})[0] for p in site_builder.PARTIES}
        self.assertLessEqual(levels, set(site_builder.ACCESS_ORDER))

    def test_site_admin_page(self):
        html = site_builder.admin_page(NOW)
        for phrase in ("iCal feed", "schema.org", "bot wall", "never try to get around", "open an issue", "sources.json",
                       "Limit by request rate", "from a cache"):
            self.assertIn(phrase, html)
        self.assertIn("for-site-admins.html", site_builder.sources_page([], {}, NOW, 0))  # linked from the sources page
        self.assertIn("for-site-admins", (update.ROOT / "update.py").read_text(encoding="utf-8"))  # and the user agent

    def test_sources_page_names_the_human_page(self):
        html = site_builder.sources_page([], {}, NOW, 0)
        self.assertIn("Human page (canonical)", html)
        row = next(r for r in html.split("<tr>") if "Renters and Housing Union (public calendar)" in r)
        self.assertIn("rahu.org.au/events", row)  # the page people open
        self.assertIn("basic.ics", row)  # the feed we fetch

    def test_search_status_table(self):
        rows = [{"party": "greens", "start": "2027-01-10"}, {"party": "greens", "start": "2020-01-01"}]
        status = [{"source": "greens", "last_ok": "2026-12-18", "error": ""}, {"source": "fusion", "last_ok": "", "error": "boom"}]
        watched = {"labor": "no events listed", "citizens-party": "check by hand"}
        by = lambda pid: site_builder.search_status(pid, {s["source"]: s for s in status}, watched, {"greens": 1}.get(pid, 0))
        self.assertEqual(by("greens")[0], "Collecting events")
        self.assertEqual(site_builder.search_status("rahu", {"rahu": {"last_ok": "2026-12-18", "error": ""}}, {}, 0)[0], "Read, nothing upcoming")
        self.assertEqual(site_builder.search_status("rahu", {}, {}, 0)[0], "Not read yet")  # a reader that has not run
        self.assertIn("browser", site_builder.search_status("foe-melbourne", {}, {}, 0)[1])
        self.assertEqual(by("fusion")[0], "Read failed")
        self.assertEqual(by("labor")[0], "Page lists no events")
        category, detail = by("citizens-party")
        self.assertEqual(category, "Check by hand")
        self.assertIn("browser", detail)
        html = site_builder.sources_page(status, watched, NOW, 0, rows)
        self.assertIn('id="status"', html)
        self.assertIn("Collecting events: 1", html)  # the old Greens event is not upcoming
        self.assertEqual(html.count(f"{site_builder.PARTIES['greens']['name']}</td><td>Party</td>"), 1)  # one row each

    def test_sources_page(self):
        html = site_builder.sources_page(self.status, {"labor": "no events listed"}, NOW, 2)
        self.assertIn("greens.org.au/events/all", html)
        self.assertIn("schema.org event data", html)
        self.assertIn("No upcoming events available", html)  # Labor's watched words
        self.assertIn("2 events added by hand", html)
        self.assertIn("Failed:", html)  # Fusion fails in the fixture status

    def test_keydates(self):
        self.assertIn("Australia Day public holiday / Invasion Day", site_builder.keydates("2027-01-26"))
        self.assertIn('data-state="VIC"', site_builder.keydates("2027-01-26"))
        self.assertIn("Federal Parliament sits", site_builder.keydates("2027-02-03"))  # inside a sitting range
        self.assertIn("(until 7 Feb)", site_builder.keydates("2027-01-17"))  # Midsumma, first day only
        self.assertEqual(site_builder.keydates("2027-01-18"), "")
        html = site_builder.page(self.rows, self.status, {}, NOW)
        self.assertIn('class="kdkey"', html)
        self.assertIn("pmc.gov.au", site_builder.sources_page(self.status, {}, NOW, 0))

    def test_importance(self):
        r = lambda title, **kw: {"title": title, "party": "greens", **kw}
        self.assertEqual(site_builder.importance(r("Queer Greens General Meeting")), "key")
        self.assertEqual(site_builder.importance(r("Together for Treaty Rally - Sunbury Contingent")), "regular")
        self.assertEqual(site_builder.importance(r("Greens Doorknocking for Heathcote")), "groundwork")
        self.assertEqual(site_builder.importance(r("Branch meeting", importance="key")), "key")  # set by hand
        self.assertEqual(site_builder.tags_for(r("Rally at Parliament: Together for Treaty"))[:2], ["key", "rally"])
        flat = site_builder.feed([{**self.rows[0], "title": "Annual General Meeting"}], NOW)
        self.assertIn("SUMMARY:★ Annual General Meeting", flat)
        self.assertIn("PRIORITY:1", flat)

    def test_state_clues(self):
        self.assertEqual(sources.state_of("Tarntanyangga / Victoria Square", "Tarntanya / Adelaide SA 5000"), "SA")
        self.assertEqual(sources.state_of("Climate act now"), "")
        self.assertEqual(sources.address_place(["Hamilton NSW 2303"]), ("Hamilton", "NSW"))

    def test_states(self):
        perth = {**self.rows[1], "uid": "p", "state": "WA", "start": "2027-01-08T18:30", "end": ""}
        flat = site_builder.feed([perth], NOW).replace("\r\n ", "")
        self.assertIn("DTSTART:20270108T103000Z", flat)  # Perth is UTC+8
        self.assertEqual(sources.ld_time("2027-01-08T18:30:00+1100", "WA"), "2027-01-08T15:30")
        self.assertEqual(sources.ld_time("2027-01-08T18:30:00+11:00", "online"), "2027-01-08T18:30")
        self.assertTrue(site_builder.in_state({"state": "online"}, "NSW"))
        self.assertFalse(site_builder.in_state({"state": "VIC"}, "NSW"))
        html = site_builder.page(self.rows + [perth], self.status, {}, NOW)
        self.assertIn('name="state" value="VIC" checked', html)
        self.assertIn('data-state="WA"', html)
        self.assertIn("6:30pm WA time", html)
        self.assertIn("Registered: federal (AEC), Victoria", html)  # Greens
        self.assertIn("Katter", html)  # federal-only parties listed

    def test_cards_link_to_wikipedia_only_if_there_is_a_page(self):
        for pid, p in update.PARTIES.items():
            self.assertRegex(p["wikipedia"], r"^(https://en\.wikipedia\.org/wiki/\S+)?$", pid)
        self.assertIn(">Wikipedia</a>", site_builder.party_group("left", {}, {}, "org"))
        one = {"power-2-people": update.PARTIES["power-2-people"]}
        with unittest.mock.patch.object(site_builder, "PARTIES", one):
            self.assertNotIn("Wikipedia", site_builder.party_group("unplaced", {}, {}, "party"))

    def test_every_party_has_a_logo(self):
        from parties import logo
        self.assertEqual([p for p, v in update.PARTIES.items() if "VIC" in v["registered"] and not logo(p)], [])

    def test_advocacy_groups(self):
        drw = {**self.rows[0], "uid": "d", "source": "drw", "party": "digital-rights-watch", "lean": "unplaced",
               "title": "Members night", "start": "2027-01-15T18:00"}
        html = site_builder.page(self.rows + [drw], self.status, {}, NOW)
        self.assertIn('id="groups"', html)
        self.assertIn("Institute of Public Affairs", html)
        self.assertIn('data-tags="digital-rights"', html)  # the group's topic, though the title has no match
        self.assertIn('value="digital-rights"', html)
        self.assertEqual(update.PARTIES["ipa"]["lean"], "right")

    def test_tag_filter_is_grouped_and_every_tag_has_a_group(self):
        grouped = [t for _, tags in site_builder.TAG_GROUPS for t in tags]
        self.assertEqual(sorted(grouped), sorted(["key", "groundwork", *site_builder.TAGS]))
        html = site_builder.page(self.rows, self.status, {}, NOW)
        for label in ("What you&#x27;d do:", "What it&#x27;s about:"):
            self.assertIn(label, html)
        self.assertLess(html.index("What you&#x27;d do:"), html.index("What it&#x27;s about:"))

    def test_poster_page_carries_only_events_with_a_known_suburb(self):
        import json, re, poster
        rows = [{**self.rows[0], "place": "Fitzroy", "state": "VIC"}, {**self.rows[0], "uid": "x", "place": "", "state": "online"},
                {**self.rows[0], "uid": "y", "place": "Nowhere", "state": "VIC"}]
        html = poster.poster_page(rows, datetime.now())
        data = json.loads(re.search(r'id="data">(.*?)</script>', html, re.S).group(1))
        self.assertEqual([e["p"] for e in data["events"]], ["Fitzroy"])  # no online-only, no unknown suburb
        self.assertIn("@page { size: A4", html)
        self.assertIn("QR Code Generator for JavaScript", html)  # the library is built into the page

    def test_poster_carries_what_the_customise_form_needs(self):
        import poster
        row = {**self.rows[0], "place": "Fitzroy", "state": "VIC"}
        page = poster.poster_page([row], datetime(2026, 12, 26))
        for need in ('id="custom"', '"tagGroups"', '"groups"', '"kd"', '"ln"', "saveUrl", "filterNote", "seriesOf"):
            self.assertIn(need, page)

    def test_earlier_months_stay_on_the_page_folded_away(self):
        def row(uid, start):
            return {**self.rows[0], "uid": uid, "start": start, "end": ""}
        rows = [row("long-ago", "2026-08-03"), row("last-month", "2026-12-20T10:00"), row("coming", "2027-01-20")]
        html = site_builder.page(rows, [], {}, datetime(2027, 1, 5, 9, 0))
        self.assertNotIn('data-uid="long-ago"', html)
        self.assertEqual(html.count('data-uid="last-month"'), 2)  # Month and List
        fold = html.split('<details class="earlier">')[1].split("</details>")[0]
        self.assertIn("December 2026", fold)
        self.assertNotIn("November 2026", fold)  # nothing on file before December
        self.assertNotIn('data-uid="coming"', fold)
        self.assertNotIn('class="earlier"', site_builder.page(rows[2:], [], {}, datetime(2027, 1, 5, 9, 0)))

    def test_coverage_note_counts_groups_with_upcoming_events(self):
        from parties import PARTIES
        rows = [{"party": "greens", "start": "2027-01-10T18:00", "end": ""}, {"party": "greens", "start": "2027-01-11", "end": ""},
                {"party": "fusion", "start": "2026-12-01", "end": ""}, {"party": "labor", "start": "2026-12-20", "end": "2026-12-29"}]
        self.assertTrue(site_builder.coverage(rows, "2026-12-28").startswith(f"2 of the {len(PARTIES)} "))

    def test_groups_page_lists_each_group_with_its_next_events_and_a_feed(self):
        import groups
        from parties import PARTIES
        row = {**self.rows[0], "start": "2027-01-10T18:00", "end": "", "place": "Fitzroy", "state": "VIC"}
        page = groups.groups_page([row], datetime(2026, 12, 28, 9, 0))
        self.assertIn(f'id="{row["party"]}"', page)
        self.assertIn(f'groups/{row["party"]}.ics', page)
        self.assertEqual(page.count("<article "), len(PARTIES))  # every group, including those with nothing listed
        self.assertIn("Nothing listed right now", page)
        self.assertEqual([p for p, _ in groups.group_feeds([row], datetime(2026, 12, 28, 9, 0))], [row["party"]])
        for leaning in ("data-lean", "Left-leaning", "Right-leaning"):
            self.assertNotIn(leaning, page)  # groups are listed alike: no lean shown or filtered

    def test_hand_added_events_say_where_they_were_found(self):
        row = {**self.rows[0], "found_at": "https://www.example.org/events/"}
        item = site_builder.event_item(row)
        self.assertIn('Found at <a href="https://www.example.org/events/">example.org</a>', item)
        self.assertNotIn("Found at", site_builder.event_item({**row, "found_at": ""}))

    def test_venue_shows_with_the_suburb_in_the_list_and_the_calendar_feed(self):
        row = {**self.rows[0], "place": "Carlton", "venue": "Trades Hall", "state": "VIC"}
        self.assertEqual(site_builder.where(row), "Trades Hall, Carlton")
        self.assertEqual(site_builder.where({**row, "venue": ""}), "Carlton")
        self.assertIn("Trades Hall, Carlton", site_builder.event_item(row))

    def test_kind_filter_marks_events_and_groups(self):
        html = site_builder.page(self.rows, self.status, {}, NOW)
        self.assertIn('name="kind" value="party" checked', html)
        self.assertIn('name="kind" value="org" checked', html)
        self.assertIn('data-kind="party"', html)
        self.assertIn('label data-color="ipa" data-lean="right" data-kind="org"', html)

    def test_feed(self):
        feed = site_builder.feed(self.rows, NOW)
        self.assertTrue(all(len(line.encode()) <= 75 for line in feed.split("\r\n")))
        flat = feed.replace("\r\n ", "")
        self.assertIn("DTSTART;VALUE=DATE:20261220\r\nDTEND;VALUE=DATE:20261221", flat)
        self.assertIn("DTSTART:20270108T073000Z\r\nDTEND:20270110T070000Z", flat)  # AEDT is UTC+11
        self.assertIn("SUMMARY:Stall\\; tea\\, <b>cake</b> (Australian Greens)", flat)
        self.assertIn("CATEGORIES:key,rally,treaty", flat)


class Recfiles(unittest.TestCase):
    HEAD = recfile.header("T", ["id", "state", "note"], key="id", mandatory=["id"], enum={"state": ["VIC", "NSW"]})

    def test_round_trip_keeps_multiline_and_drops_empty_fields(self):
        rows = [{"id": "a", "state": "VIC", "note": "one\ntwo"}, {"id": "b", "state": "", "note": ""}]
        text = recfile.dumps(self.HEAD, rows, ["id", "state", "note"])
        self.assertNotIn("state:", text.split("\n\n")[2])  # empty fields are left out
        self.assertIn("+ two", text)
        schema, back = recfile.parse(text)
        self.assertEqual(back, rows[:1] + [{"id": "b"}])
        self.assertEqual(schema["key"], "id")

    def test_bad_records_are_refused(self):
        def bad(body):
            schema, rows = recfile.parse(self.HEAD + "\n\n" + body)
            with self.assertRaises(recfile.RecError) as caught:
                recfile.validate(schema, rows)
            return str(caught.exception)
        self.assertIn("used twice", bad("id: a\n\nid: a"))
        self.assertIn("must be one of", bad("id: a\nstate: QLD"))
        self.assertIn("not an allowed field", bad("id: a\nstat: VIC"))
        self.assertIn("id is required", bad("state: VIC"))
        with self.assertRaises(recfile.RecError):
            recfile.parse("%rec: T\n\nid: a\nid: b")

    def test_events_survive_write_and_read(self):
        row = {**{f: "" for f in update.FIELDS}, "uid": "x-1", "source": "xr", "party": "xr-victoria", "lean": "unplaced",
               "title": "Vigil: with, commas \"and quotes\"", "start": "2027-01-08T18:30", "state": "VIC",
               "url": "https://example.org/e", "first_seen": "2026-12-21", "last_seen": "2026-12-24"}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.rec"
            tables.write(path, [row])
            self.assertEqual(update.read_events(path), [row])

    def test_every_table_file_matches_its_schema(self):
        for name in tables.TABLES:
            text = (update.ROOT / name).read_text(encoding="utf-8")
            self.assertTrue(text.startswith(tables.head(name) + "\n"), f"{name}: header differs from tables.py")
            schema, records = recfile.parse(text, name)
            recfile.validate(schema, records, name)
            self.assertEqual(schema["allowed"], tables.fields(name))

    def test_committed_data_files_are_valid(self):
        events = update.read_events(update.ROOT / "events.rec")
        self.assertGreater(len(events), 50)
        self.assertTrue(all(r["first_seen"] <= r["last_seen"] for r in events))
        update.manual_rows(update.ROOT / "manual.rec")  # every record passes check()

    def test_first_seen_is_kept_and_last_seen_moves(self):
        old = {"uid": "xr-a-2027-02-01", "source": "xr", "title": "A", "start": "2027-02-01", "url": "https://e.org/a",
               "state": "VIC", "first_seen": "2026-12-01", "last_seen": "2026-12-08"}
        def fetch(get, today):
            return [{"uid": "xr-a-2027-02-01", "title": "A", "start": "2027-02-01", "end": "", "url": "https://e.org/a", "state": "VIC"},
                    {"uid": "xr-b-2027-02-02", "title": "B", "start": "2027-02-02", "end": "", "url": "https://e.org/b", "state": "VIC"}]
        fetch.may_be_empty = True
        rows, _, _ = update.collect(lambda u: None, date(2026, 12, 24), [old], {"xr": ("XR", "xr-victoria", fetch)})
        by = {r["uid"]: r for r in rows}
        self.assertEqual((by["xr-a-2027-02-01"]["first_seen"], by["xr-a-2027-02-01"]["last_seen"]), ("2026-12-01", "2026-12-24"))
        self.assertEqual((by["xr-b-2027-02-02"]["first_seen"], by["xr-b-2027-02-02"]["last_seen"]), ("2026-12-24", "2026-12-24"))

    def test_failed_source_keeps_last_seen(self):
        old = {"uid": "xr-a-2027-02-01", "source": "xr", "title": "A", "start": "2027-02-01", "url": "https://e.org/a",
               "state": "VIC", "first_seen": "2026-12-01", "last_seen": "2026-12-08"}
        def fetch(get, today):
            raise ValueError("down")
        rows, problems, _ = update.collect(lambda u: None, date(2026, 12, 24), [old], {"xr": ("XR", "xr-victoria", fetch)})
        self.assertEqual(rows[0]["last_seen"], "2026-12-08")
        self.assertIn("xr", problems)

    def test_publish_writes_rec_csv_and_json_exports(self):
        import csv as _csv
        row = {**{f: "" for f in update.FIELDS}, "uid": "x-1", "source": "xr", "party": "xr-victoria", "lean": "unplaced",
               "title": "Vigil", "start": "2027-01-08", "state": "VIC", "url": "https://example.org/e"}
        with tempfile.TemporaryDirectory() as tmp, unittest.mock.patch.object(update, "ROOT", Path(tmp)):
            update.publish([row], [], {}, NOW)
            self.assertEqual(update.read_events(Path(tmp) / "events.rec"), [row])
            with open(Path(tmp) / "docs" / "events.csv", newline="", encoding="utf-8") as f:
                self.assertEqual(list(_csv.DictReader(f)), [row])
            data = json.loads((Path(tmp) / "docs" / "events.json").read_text(encoding="utf-8"))
            self.assertEqual(data["events"], [row])
            self.assertIn("generated", data)
            page = (Path(tmp) / "docs" / "sources.html").read_text(encoding="utf-8")
            self.assertIn('href="events.csv"', page)
            self.assertIn("check the original link", page)


    def test_poster_offers_pdf_png_and_print(self):
        import poster
        page = poster.poster_page([], datetime(2026, 12, 26))
        for need in ('id="pdf"', 'id="png"', 'id="print"', "fitPreview", 'id="pdfnote"', "onePagePdf", "data-u="):
            self.assertIn(need, page)

    def test_poster_offers_a_metro_and_a_regional_area_for_each_big_state(self):
        import poster
        kinds = {(a["state"], a["kind"]) for a in poster.AREAS}
        for st in ("VIC", "NSW", "QLD", "SA", "WA"):
            self.assertIn((st, "metro"), kinds)
            self.assertIn((st, "regional"), kinds)
        page = poster.poster_page([], datetime(2026, 12, 26))
        self.assertIn("A trip to the city", page)
        self.assertIn("Regional activity", page)

    def test_venues_keep_only_public_names_never_street_addresses_or_homes(self):
        import venues
        self.assertEqual(venues.known_venue("Level 2, Northcote Town Hall, 189 High St"), "Northcote Town Hall")
        self.assertEqual(venues.known_venue("Trades Hall, Carlton"), "Trades Hall")
        self.assertEqual(venues.known_venue("Sam's house, Fitzroy"), "")
        self.assertEqual(venues.public_venue("Collingwood Library, Hoddle St, Collingwood VIC 3066", "Collingwood"), "Collingwood Library")
        for private in ("54 Victoria St, Carlton VIC 3053", "Sam's place, Fitzroy VIC", "https://zoom.us/j/123", "Our home, 3 Smith St"):
            self.assertEqual(venues.public_venue(private, "Carlton"), "", private)

if __name__ == "__main__":
    unittest.main()
