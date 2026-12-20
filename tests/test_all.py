import sys
import unittest
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))

import fixtures
import site_builder
import sources
import update

TODAY = date(2026, 12, 18)
NOW = datetime(2026, 12, 18, 9, 0, tzinfo=update.MELBOURNE)


def by_title(rows):
    return {r["title"]: r for r in rows}


class Sources(unittest.TestCase):
    def test_greens(self):
        rows = sources.greens(fixtures.get, TODAY)
        events = by_title(rows)
        self.assertEqual(len({r["uid"] for r in rows}), len(rows))
        self.assertFalse([t for t in events if "shift" in t.lower()])
        self.assertEqual(events["Paint for treaty: Springvale"]["start"], "2026-12-18T16:00")
        self.assertEqual(events["Paint for treaty: Springvale"]["place"], "Springvale")
        self.assertEqual(events["Local meetings: North-Eastern Metro"]["place"], "")
        self.assertEqual(events["Blak Greens January Meeting"]["place"], "Online")
        # Only shifts were listed, so one all-day entry
        self.assertEqual(events["Midsumma carnival"]["start"], "2027-01-17")
        self.assertEqual(events["Pride street party"]["place"], "Fitzroy")
        # 38 cards: 5 treaty BBQ shifts drop; 4 Midsumma and 3 street party shifts become 1 each
        self.assertEqual(len(rows), 38 - 5 - 3 - 2)

    def test_vicsoc(self):
        events = by_title(sources.vicsoc(fixtures.get, TODAY))
        self.assertEqual(len(events), 18)
        self.assertEqual(events["Preston Campaign Debrief & Celebration!"]["start"], "2026-12-18T18:00")
        self.assertEqual(events["VS Albert Park and Prahran Branch Meeting January 2027"]["place"], "")

    def test_vicsoc_year(self):
        self.assertEqual(sources.find_year("Mon", "4 Jan", None, TODAY).year, 2027)
        self.assertEqual(sources.find_year("Thu", "31 Dec", None, date(2027, 1, 2)).year, 2026)
        with self.assertRaises(ValueError):
            sources.find_year("Tue", "4 Jan", "2027", TODAY)

    def test_fusion_keeps_suburb_only(self):
        (row,) = sources.fusion(fixtures.get, TODAY)
        self.assertEqual((row["start"], row["end"]), ("2026-12-31T12:00", "2026-12-31T15:00"))
        self.assertEqual(row["place"], "Brunswick")

    def test_greenleft_is_victoria_only(self):
        events = by_title(sources.greenleft(fixtures.get, TODAY))
        self.assertEqual(len(events), 5)
        conference = events["21st Socialist Alliance National Conference"]
        self.assertEqual((conference["start"], conference["end"]), ("2027-01-08T18:30", "2027-01-10T18:00"))
        self.assertEqual(conference["place"], "Djilang / Geelong")
        party = events["Socialist Alliance 2026 End of Year Party in Naarm/Melbourne"]
        self.assertEqual((party["start"], party["end"], party["place"]),
                         ("2026-12-19T13:00", "2026-12-19T17:00", "Coburg"))

    def test_greenleft_new_year(self):
        self.assertEqual(sources.greenleft_time("1:00am Friday 01 January", date(2026, 12, 31)), "2027-01-01T01:00")


class Update(unittest.TestCase):
    old = {"uid": "a-past", "source": "a", "title": "Past", "start": "2026-12-01", "end": "", "place": "", "url": "https://x.org"}
    gone = {**old, "uid": "a-gone", "title": "Cancelled", "start": "2026-12-30"}
    new = {"uid": "a-new", "title": "New", "start": "2027-01-01", "end": "", "place": "", "url": "https://x.org"}

    def uids(self, fetch):
        rows, problems = update.collect(None, TODAY, [self.old, self.gone], {"a": ("A", fetch)})
        return {r["uid"] for r in rows}, problems

    def test_success_keeps_past_and_drops_cancelled(self):
        self.assertEqual(self.uids(lambda get, today: [self.new]), ({"a-past", "a-new"}, {}))

    def test_failure_or_empty_keeps_everything(self):
        def broken(get, today):
            raise RuntimeError("boom")
        for fetch in (broken, lambda get, today: []):
            uids, problems = self.uids(fetch)
            self.assertEqual(uids, {"a-past", "a-gone"})
            self.assertIn("a", problems)

    def test_bad_rows_are_refused(self):
        for change in ({"url": "javascript:x"}, {"start": "20/1/2027"}, {"title": ""}):
            with self.assertRaises(ValueError):
                update.check({**self.new, **change})


class Watch(unittest.TestCase):
    def status(self, page):
        def get(url):
            if page is None:
                raise RuntimeError("down")
            return fixtures.BeautifulSoup(page, "html.parser")
        ((_, _, status),) = update.check_watched(get, {"A": ("https://x.org", "No events")})
        return status

    def test_statuses(self):
        self.assertEqual(self.status("<p>No\n events.</p>"), "no events listed")
        self.assertEqual(self.status("<p>Conference</p>"), "page has changed, may list events")
        self.assertEqual(self.status(None), "could not be checked")


class Site(unittest.TestCase):
    rows = [
        {**Update.new, "source": "greens", "title": "Stall; tea, <b>cake</b>", "start": "2026-12-20", "end": ""},
        {**Update.new, "uid": "b", "source": "vicsoc", "start": "2027-01-08T18:30", "end": "2027-01-10T18:00"},
    ]

    def test_page(self):
        html = site_builder.page(self.rows, {"fusion": "x"}, [("Party", "https://x.org", "no events listed")], NOW)
        self.assertEqual(html.count("<table>"), 12)
        self.assertNotIn("<b>cake", html)
        self.assertNotIn("{{", html)
        self.assertIn("6:30pm to 6pm, 10 Jan", html)
        self.assertIn("Not refreshed in the last update: Fusion", html)

    def test_feed(self):
        feed = site_builder.feed(self.rows, NOW)
        self.assertTrue(all(len(line.encode()) <= 75 for line in feed.split("\r\n")))
        flat = feed.replace("\r\n ", "")
        self.assertIn("DTSTART;VALUE=DATE:20261220\r\nDTEND;VALUE=DATE:20261221", flat)
        self.assertIn("DTSTART:20270108T073000Z\r\nDTEND:20270110T070000Z", flat)  # AEDT is UTC+11
        self.assertIn("SUMMARY:Stall\\; tea\\, <b>cake</b> (Victorian Greens)", flat)


if __name__ == "__main__":
    unittest.main()
