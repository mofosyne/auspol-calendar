# Editorial rules

The working rules that turn [PHILOSOPHY.md](PHILOSOPHY.md) (what we value) into decisions: which bucket an event goes in, and which source to add next. The [README](README.md) covers how to use and run the calendar, and how the code does it.

## Civic buckets

Each event goes in one of the four buckets in [PHILOSOPHY.md](PHILOSOPHY.md#what-a-healthy-civic-mix-looks-like), by what a person would do there, not by who runs it:

| Bucket | Events that go in it |
|---|---|
| **Tend** | Clean-ups, planting, weeding, wildlife surveys, repair cafes, mutual aid, and working bees that aren't for a campaign |
| **Learn** | Talks, forums, workshops, training, conferences, town halls |
| **Decide** | Council meetings, public hearings, consultations, citizens' and community assemblies |
| **Push** | Rallies and campaigning, including doorknocking, flyering, phone banks, stalls, poster runs and banner making |
| *Meetings and socials* (kept apart) | Party and branch meetings, catch-ups, picnics, fundraisers |

How an event is sorted:

1. **Its title.** The first pattern in `buckets.rec` that matches decides, so the order of that file matters: "Campaign Working Bee" is Push, "Yarra River Cleanup and Barbecue" is Tend.
2. **Its group.** If no pattern matches, the group's usual bucket is used (the `bucket` field in `orgs.rec`), for groups that only do one kind of thing.
3. **Unsorted.** Anything left stays on the page, so a missing pattern shows up instead of hiding an event.

All buckets are on by default, and the "To do" boxes on the page switch each one off. The percentages in PHILOSOPHY.md guide which sources to add. They don't hide, limit or reorder events. The buckets don't change the feeds or the poster.

## Which source to add next

Favour the thinnest bucket, and the next month or two over the far future.

- **Tend** has Merri Creek Management Committee, Beach Patrol and Love Our Street, and the Victorian National Parks Association. Landcare Victoria's page loads its events separately, so it needs more work. Port Phillip EcoCentre's robots.txt asks automated visitors to stay out, so it isn't read.
- **Decide** has the councils of Boroondara and Whitehorse. City of Melbourne, Yarra, Port Phillip, Maribyrnong and Geelong answered with a bot check or a block, so they aren't read. Brisbane publishes its dates in a PDF. Moonee Valley and Darebin list dates as plain text and could be next.
- **Learn** is thin in January. Talks at Readings and courses at the Melbourne School of Continental Philosophy are added by hand (`manual.rec`), and only when the subject is a public question: a listing title such as "Professor Andrew Scott" doesn't say enough for a reader to choose. State Library Victoria, Monash, La Trobe, Deakin, the Royal Historical Society of Victoria, the Koorie Heritage Trust and the Australia Institute refuse automated visitors, so they aren't read.

When two groups list the same event (same title, day and state), it is shown once.
