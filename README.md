# auspol-calendar

Keep track of interesting events from all parties and political organisations/advocacy of interest to me.

A year calendar of political events in Victoria, with an `.ics` feed to subscribe to. Updated by running a script by hand.

## Update it

```
pip install -r requirements.txt    # first time only
python update.py
git add -A && git commit -m "Update events" && git push
```

The script reads the official sources, then writes `events.csv`, `docs/index.html` and `docs/events.ics`. If a source fails, its old events stay, and both the script and the page say so.

Subscribers only see changes after you push. Their calendar app then picks them up on its own schedule.

## Publish it (once)

In Settings > Pages, set the source to **GitHub Actions**. `.github/workflows/pages.yml` then publishes `docs/` each time a push changes it. To publish without a change, run **Publish site** by hand from the Actions tab.

## Sources

| Source | Page |
|---|---|
| Victorian Greens | greens.org.au/events/vic/all |
| Victorian Socialists | victoriansocialists.org.au/events |
| Fusion | fusionparty.org.au/events |
| Green Left (Socialist Alliance and other left groups) | greenleft.org.au/events |

**Watched, not read:** Victorian Labor, Nationals Victoria, One Nation Victoria and Libertarians Victoria. Their events pages were all empty on 18 December 2026, so there was nothing to build a reader from. The script says when one changes. Add the events to `manual.csv`, or write a reader then.

**Check by hand:** Animal Justice Party Victoria and Fusion's Google calendar.

**Not found:** the Victorian Liberals had no page at vicliberal.org.au/events. Other registered parties haven't been checked.

## Change what shows

- **Add an event:** add a row to `manual.csv`. Use `2027-01-20T18:30`, or `2027-01-20` for all day. `end` and `place` can be blank.
- **Hide events:** add a word or regex to `hide.txt`. Branch meetings are hidden to start with.
- **Add a source:** write a function in `sources.py` and add it to `SOURCES`.

## Good to know

- Greens volunteer shifts are merged into one entry. If only shifts are listed, the event shows as all day, because shift times aren't the event's times.
- Only the title, time, suburb and link are copied. Street addresses are left out, because some events are at people's homes.
- The page asks search engines not to index it. Remove the `robots` line in `template.html` to change that.
- `python -m unittest discover tests` runs the tests. They use pages rebuilt from what was on the sites on 18 December 2026, not the sites' real HTML.
