# auspol-calendar

Keep track of interesting events from all parties and political organisations/advocacy of interest to me.

A year calendar of political events across Australia, filterable by state (Victoria by default), with `.ics` feeds to subscribe to. Updated daily by a GitHub Actions workflow (the pages that are only watched for changes, weekly). Pushing a change to the page's code or data rebuilds the page from the events already collected, without contacting any site (`python update.py --build-only`).

The rules behind its choices (what gets listed, what is kept, how sources are read) are in [PHILOSOPHY.md](PHILOSOPHY.md). The working rules that follow from it, such as how events are sorted into civic buckets (`buckets.rec`), are in [EDITORIAL.md](EDITORIAL.md).

## Update it

**On GitHub:** Actions tab > **Update events** > Run workflow. It collects events, commits them and publishes the site. If a source fails, its old events stay, the site still publishes, and the run goes red. It also runs by itself every Monday morning, Melbourne time.

**On your own computer:**

```
pip install -r requirements.txt    # first time only
python update.py
git add -A && git commit -m "Update events" && git push
```

The script reads the official sources, then writes `events.rec`, `docs/index.html`, the `.ics` feeds, and `docs/events.csv` and `docs/events.json`. If a source fails, its old events stay, and both the script and the page say so.

Subscribers only see changes after you push. Their calendar app then picks them up on its own schedule.

## Pages that refuse automated visitors (co-browsing)

A few sites answer plain requests with a 403 or a bot check (Citizens Party, and the Eventbrite and TryBooking pages). On your own computer you can read them through a real, visible Chromium window instead:

```
pip install playwright             # first time only; uses your system Chromium or Chrome if found
python update.py --browser
```

A window opens and the script drives it, one page at a time, with a saved profile in `.browser-profile/` (not committed). If a site shows a "verify you are human" check, the script says so and waits up to three minutes while you click through it in the window. It never tries to solve checks itself. Set `BROWSER_PATH` to use a particular Chrome or Chromium. `--headless` hides the window but most of these sites refuse that, so it's only for pages that don't need you.

The sites that need this are listed in `BROWSER_HOSTS` in `sources.py`. The weekly GitHub run has no screen and no one to click, so it skips them: a reader's old events stay and a watched page keeps the status it had from your last `--browser` run, without turning the run red. Run `python update.py --browser` now and then and push the result.

Some checks don't clear in that window even when you click. The run waits once for each such site, then skips it and names it at the end. For those, visit the pages yourself:

```
python handover.py open    # an ordinary window listing the blocked pages: open each, answer its check
python handover.py read    # prints the text of the tabs you left open
```

`read` opens, clicks and closes nothing. It prints the pages so you can add public events to `manual.rec`. The window has its own profile outside this folder: don't log in to anything in it, and close it afterwards, since other programs on your computer can control it while it's open.

## Publish it (once)

In Settings > Pages, set the source to **GitHub Actions**. `.github/workflows/pages.yml` then publishes `docs/` each time a push changes it. To publish without a change, run **Publish site** by hand from the Actions tab.

## Parties and sources

`parties.rec` lists every party on the federal (AEC) register and the Victorian (VEC) register; the `registered` column says which. From the Victorian register it leaves out Free Palestine and Climate Action Now. Those two are left out because their names are misleading: Free Palestine was founded by Avi Yemini to direct left-wing votes to the right, and Climate Action Now by Monica Smit of Reignite Democracy Australia ([Pedestrian](https://www.pedestrian.tv/news/psa-victorian-election-fake-parties-free-palestine-climate-action-now)). Put Australia First, Save the Environment and I'm Voting to Avoid the Fine are also left out, by the maintainer's choice. Each party has its name, website, events page, Wikipedia page (if there is one; a branch without its own page links to the wider organisation's), logo and **lean** (`left`, `right` or `unplaced`). Left-leaning and unplaced parties show by default and go in `events.ics`. Right-leaning parties sit behind a toggle on the page and have their own feed, `events-right.ics`. Change `DEFAULT_LEANS` in `parties.py` to change what shows by default.

`orgs.rec` lists advocacy groups and think tanks in the same format, plus a **topic** (`digital-rights`, `democracy`, `think-tank`, `campaigning`) that is added as a tag to their events. They share the lean toggles and feeds with the parties; single-issue groups are `unplaced`. Ids must not clash with `parties.rec`. Groups with a Humanitix host page are read by the `humanitix(...)` reader in `sources.py`, which uses the page's schema.org event data.

Leans come from [political-dataset](https://github.com/mofosyne/political-dataset): mainly whether its how-to-vote analysis groups a party with the left- or right-leaning card registrants (`analysis/preference_spectrum.yaml`), with the policy compass for Fusion. Parties with no clear signal are `unplaced`. The reason for each is in `lean_basis` and shown on the page.

Events come from these readers in `sources.py`:

| Source | Party | Page |
|---|---|---|
| Australian Greens | greens | greens.org.au/events/<state>/all, for each state |
| Victorian Socialists | victorian-socialists | victoriansocialists.org.au/events |
| Fusion | fusion | fusionparty.org.au/events |
| Green Left (Socialist Alliance and other left groups) | socialist-alliance | greenleft.org.au/events |
| Folio Collective | folio-collective | folio.org.au/events |
| Conversation at the Crossroads | conversation-at-the-crossroads | crossroadsconversation.com.au/events |
| Canberra Alliance for Participatory Democracy (iCal feed) | capad | canberra-alliance.org.au/events |
| Merri Creek Management Committee | merri-creek | mcmc.org.au/news-events/events, then each event's page |
| City of Boroondara council meetings | boroondara-council | boroondara.vic.gov.au council and committee meetings |
| Beach Patrol and Love Our Street (iCal feed) | beach-patrol | beachpatrol.com.au/events |
| Victorian National Parks Association (citizen science and talks, not walks) | vnpa | vnpa.org.au/events |
| ANTAR's list of 26 January events | antar | antar.org.au/issues/survival-day/events-listing |
| City of Whitehorse council meetings | whitehorse-council | whitehorse.vic.gov.au council meeting dates |
| Refugee Action Collective Victoria | rac-vic | rac-vic.org/events |
| RAHU public calendar (iCal feed; only titles that look public) | rahu | the Google Calendar on rahu.org.au/events |
| Animal Justice Party (Victoria, NSW), Legalise Cannabis Party, Family First, David Pocock | animal-justice, animal-justice-nsw, legalise-cannabis, family-first, david-pocock | their NationBuilder `/events` pages (one reader, two page designs) |

The NationBuilder sites turn GitHub's servers away (HTTP 403) but load from the maintainer's own computer with the same plain request, so the weekly GitHub run skips them and keeps their old events, and `python update.py` run locally reads them (`LOCAL_ONLY_HOSTS` in `sources.py`). A watched page that blocks only GitHub keeps the status the last local run found. The site-admins page scores these "Needs a local run".

Any other party with an `events_url` is **watched**: if `empty_text` is set, the script says when that text disappears from the page (Labor, Nationals, One Nation and Libertarians were all empty on 18 December 2026). Without it, the page is listed as "check by hand".

Each party card also shows a short summary of the party's published policies and a policies link, copied from political-dataset (`analysis/party_overview.yaml`, machine-written there, and `entities/entities.yaml`).

Logos are copied from political-dataset's `logos/`: the versions registered with the Victorian or Australian Electoral Commission. A few federal-only parties use the logo from their own website instead, and some have none yet. Logos of advocacy groups and think tanks come from the group's own website, or Wikimedia where that site blocks automated visits. Each belongs to its party or group and is used only to identify it.

## Change what shows

- **Add an event:** add a record to `manual.rec` (copy one that is there). `party` is an id from `parties.rec` or `orgs.rec`. Use `2027-01-20T18:30`, or `2027-01-20` for all day. `found_at` is required: the page where you found the event (it is shown as "Found at" on the page and in the calendar feeds, so a reader can check it). `end` and `place` can be left out. The header at the top of the file lists the allowed fields, and a typo in a field name or state stops the build with the record's number.
- **Hide events:** add a word or regex to `hide.txt`. Branch meetings are hidden to start with.
- **Hashtags:** `tags.rec` gives each tag a regex. An event gets every tag whose pattern matches its title. Tags show on the page, can filter it, and go in the feed as categories.
- **Add a reader:** write a function in `sources.py` and add it to `SOURCES` with its party id.

## Good to know

- Greens volunteer shifts are merged into one entry. If only shifts are listed, the event shows as all day, because shift times aren't the event's times.
- Only the title, time, suburb and link are copied, plus a venue name when it is a well-known public venue (`venues.rec`) or a group published it in its own public iCal feed. Street addresses are left out, because some events are at people's homes.
- The page asks search engines not to index it. Remove the `robots` line in `template.html` to change that.
- `status.rec` records when each reader last worked, which the page shows as "Events last collected".
- The page carries a notice that it was made with AI and isn't affiliated with any party.
- `python -m unittest discover tests` runs the tests. They use pages rebuilt from what was on the sites on 18 December 2026, not the sites' real HTML.

## Map

The Map tab shows events in the next two months, one pin per suburb (never the venue's street address). `update.py` looks up each new suburb once with OpenStreetMap's Nominatim (one request a second) and caches it in `localities.rec`. A suburb it can't find gets blank coordinates; fill them in by hand if it matters. Leaflet and the OpenStreetMap tiles load only when the Map tab is opened.

## States

Every event has a `state`: `ACT`, `NSW`, `NT`, `QLD`, `SA`, `TAS`, `VIC`, `WA`, `online`, or blank if the page doesn't say. The page opens on Victoria (`DEFAULT_STATE` in `site_builder.py`); online events and ones with no state show under every state. Times are wall-clock time in the event's own state, and times in QLD, SA, NT and WA are labelled as such.

**Groups.** `docs/groups.html` (from `groups.py`) has one card per party or group: logo, kind, topic, its next three events, how many more are listed, a link to its own events page, and `docs/groups/<id>.ics`, a calendar feed of just that group (made only while it has upcoming events). A search box and kind and topic menus narrow it; groups with nothing listed are behind a tick box, since they show where our data has gaps. A card's address is `groups.html#<id>`. Each card also links to `poster.html?only=<id>`, a poster of just that group's events (opening on the area where most of them are, over 8 weeks). No lean is shown or filtered.

**Civic events poster.** `docs/poster.html` makes a one-page A4 poster of events near a chosen centre, to print or download as a PDF (with a link over each event) or a PNG, both made in the browser: a suburb-outline map with numbered dots (shaded suburbs have events), the events beside it with their group logos and a QR code to each event's own page, with the months it covers under the title. The centre can be a place from the menu, or any suburb or postcode typed in the search box (`poster.html?area=sBrunswick, VIC`, `?area=z3056`). Clicking a suburb on the map does the same as searching for it. `docs/places.json` lists about 8,300 suburbs and towns, and `docs/postcodes.json` has a rough centre, size and main suburb or town (used in the title) for each of about 2,600 postcodes, from OpenStreetMap by `tools/osm_postcodes.py`, and a postcode larger than the chosen distance widens it. Besides a free centre and distance it has ready-made areas: Metro Melbourne, Sydney, Brisbane, Adelaide and Perth (within 25 km of the CBD; the map keeps the CBD in the middle and zooms in as far as keeps every event in view, but never closer than a set suburb needs, such as Sunshine for Melbourne), and the rest of each of those states; when one has spare room, the other's events fill it under "A trip to the city" or "Regional activity". The period is the next 2, 4 or 8 weeks, or a calendar month (the rest of this one, next month, the month after), named in the subtitle by month so the poster doesn't say which day it was made. When a group repeats one meeting on 3 or more dates and combining them lets more different events fit, the first date is a normal box and a small "more dates" box under it lists the rest and points to the group's own events page with a QR code; if everything fits, nothing is combined. A "Customise" section narrows it: parties or advocacy and community groups, left, right or unplaced, only certain activities or topics, or leaving out any one group; the choices are kept in the page address (`poster.html?area=a0&tag=climate`), so a customised poster can be shared. It takes as many events as fit, one organisation at a time (key events first, an organisation's repeats of one meeting last) so no group fills the page, and shows them by date. Online-only events and events with no known suburb are left out. Council meetings (Whitehorse, Boroondara) show only on a poster centred on a place within 5 km of the meeting, or on a poster of that council alone. The outlines are `docs/suburbs/<state>.json`, extracted from OpenStreetMap (© OpenStreetMap contributors, [Open Database Licence](https://www.openstreetmap.org/copyright)) by `tools/osm_suburbs.py` for the areas our events are in; the dashed passenger rail lines on the city maps are `docs/rail.json`, from `tools/osm_rail.py` (one request per city; only the city's own urban network, cut off about 45 km from the CBD, simplified to about 200 m); `tools/suburbs.py` does the same from the ABS or Geoscape boundary files if those are used later. If the outlines can't load (the page opened straight from disk), it falls back to a few OpenStreetMap map tiles. The QR codes are drawn in the browser by `vendor/qrcode.js` (qrcode-generator by Kazuhiko Arase, MIT licence), built into the page. The calendar page reads `?state=VIC&view=list` from a link.

**Feed discovery.** `docs/feeds.json` and `docs/feeds.opml` list this site's own feeds and the events pages (and iCal feeds, where there is one) of every group it follows, so a calendar app or a personal crawler can start from one list and reach the rest. The calendar page links the OPML with `<link rel="alternate" type="text/x-opml">`. The same two habits are proposed to other groups on the For site admins page: link your feed from every page, and publish a `feeds.json` next to it. It is a proposal in use on this site only so far, built from existing formats (iCalendar and OPML) and not a new standard. A draft for letting lists carry opinions about the feeds they follow (a recommendation and a salience score, kept with the list that gave it) is in [FEEDS-EXTENSION.md](FEEDS-EXTENSION.md).

The same events as a spreadsheet and as JSON: `docs/events.csv` and `docs/events.json`. Use them rather than reading `events.rec`.

Feeds, all of the leans shown by default: `events-vic.ics`, `events-nsw.ics` and so on for each state, `events-all.ics` for all of Australia, and `events.ics`, which is the Victorian feed (its address predates the other states). Right-leaning events from every state are in `events-right.ics`.

Federal-only parties' placements come from how they are commonly described (each card says), not from how-to-vote cards, which the dataset only has for Victoria.

## Source list for other scrapers

`docs/sources.json` lists every events page this project knows: the sources it reads, the pages it only watches, and for each the canonical page a person opens (`human_url`, the one the calendar links to), what we actually fetch (`our_url`, often the same page), how we read it (`our_access`: `iCal feed`, `schema.org data`, `page layout`, `watched` or `link only`), whether that needs a real browser (`needs_browser`), its party or group and lean and how the last read went. It is rebuilt with the site, so other tools can reuse the list.

## Being a polite bot

The site's **How events are collected** page (`docs/sources.html`) lists every source, the page it reads, the method and how the last read went, plus the watched pages and the parties with no events page. It is generated from `METHODS` in `sources.py`, so update the method text there when a reader changes.


Each source with a reader is read once a day, and the pages that are only watched for changes once a week (plus when you press "Run workflow", which does both). `python update.py --events-only` is the daily run. An event's `last_seen` date moves on at most once a week, so the daily run doesn't rewrite every event, one request a second, with a user agent that names this repo. Pushes never contact the sites. Event pages are opened only where the listing lacks something needed: Green Left event pages only for Victorian events, and Victorian Socialists event pages only when the listing gives no suburb. Suburb locations are looked up once each and cached in `localities.rec`.

## Importance

Every event is `key`, `regular` or `groundwork`. The first row of `importance.rec` whose pattern matches the title decides; no match is `regular`. Key events (AGMs and general meetings, conferences, preselections, launches, forums, debates, rallies and marches, but not "contingent" feeder groups) get a ★ and bold title, bigger pins on the map that don't fade, and `PRIORITY:1` in the feeds. Groundwork is doorknocking, flyering, stalls, poster runs and phone banks. Both levels are also hashtags (#key, #groundwork), so the "Only show" filter can pick them. A `manual.rec` record can set its own level in the `importance` column.

## Key dates

`dates.rec` lists days events may be aimed at: Victorian public holidays, parliament sitting days, elections and budgets, and commemorations (`start`, `end`, `kind`, `state`, `label`, `source`). Every row links its official source; add a date only once its source publishes it. A row can also have `about` (one line of context, in your own words or lifted from the linked page) and `more` (any link that explains it best: Wikipedia, the organiser or the UN). With `about` set, the day's heading shows the line with a **More** link, and the tooltip and the sources page carry it too. Leave both blank for self-explanatory dates like public holidays. In the calendar grids, public holidays tint their day red, and `observance` rows tint yellow, for a single day or every day of a period such as a festival or a week, and each one's last day (a single day, or the end of a period) gets a small border on its right-hand side, so a day next to a period stands apart from it. Victorian ones hide when another state is chosen. Sitting days show on every day of their range; other ranges (festivals, weeks) show on their first day with "until ...". Rows with `state` VIC show only when Victoria or all of Australia is chosen. The list, with sources, is on the "How events are collected" page.

## How the data is stored

All the project's data is kept in [recfiles](https://www.gnu.org/software/recutils/): plain text, one `Field: value` per line, a blank line between records, and a header at the top of each file that declares its fields. `events.rec` holds every event collected (past ones too, never deleted) and `manual.rec` the ones added by hand. `first_seen` and `last_seen` on each event say when a weekly run first and last found it, so an event that disappears from its source can be told from one that was never there. The rest are the lists you edit (`parties.rec`, `orgs.rec`, `tags.rec`, `importance.rec`, `dates.rec`, `suburb_states.rec`, and `event_places.rec` for events whose suburb is given only on their own page) and what the runs record (`status.rec`, `watched.rec`, `browser.rec`, `localities.rec`). Every file is checked against its own header each time it is read: required fields, unique keys, and fixed lists for states, leans, importance levels and date kinds. A typo stops the build and names the file and record. `tables.py` holds the schemas and `recfile.py` is a small reader and writer for the part of the format used here, so the `recutils` tools are optional (`recsel` and `recfix` work on these files). To edit a list, change the record in a text editor; to add one, copy a record and change it. Exports for everyone else are `docs/events.csv` and `docs/events.json`.

This is an events tracker, not an archive: we keep only the title, time, suburb, state and link, and don't save copies of the pages. An organiser can change or cancel an event after we collect it, and `last_seen` shows only when we last found it listed, so check the original link before going.
