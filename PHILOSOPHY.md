# Philosophy

Why this project makes the choices it does. The README says how things work; this says what to decide when a new case isn't covered. When a rule here and a convenient shortcut disagree, the rule wins.

## From philosophy to the calendar

Each layer answers one question and hands its answer down. What people find when they use the calendar comes back up.

```mermaid
flowchart TD
    P["<b>Philosophy</b><br/>What do we value?<br/>PHILOSOPHY.md"]
    E["<b>Editorial rules</b><br/>What gets listed, and where does it go?<br/>EDITORIAL.md"]
    D["<b>Choices as data</b><br/>Which groups, tags and hidden titles?<br/>orgs.rec, parties.rec, buckets.rec, tags.rec, hide.txt"]
    C["<b>Code</b><br/>How is it collected and built?<br/>sources.py, update.py, site_builder.py"]
    F["<b>The calendar</b><br/>What can I go to?<br/>web page, feeds, poster"]
    S(["Parties' and groups' own event pages"])

    P -->|values become rules| E
    E -->|rules become lists and patterns| D
    D -->|the code reads them| C
    S -->|events collected| C
    C -->|builds| F
    F -.->|gaps and surprises| E
    F -.->|does it help people take part?| P
```

One example, top to bottom: we value tending a place (philosophy), so a creek clean-up counts as Tend and thin buckets get new sources first (editorial). A group that runs clean-ups is then added to `orgs.rec` (data), a reader collects its events (code), and someone finds one near them (the calendar).

When something looks wrong on the calendar, fix it in the highest layer that is wrong. A missed event may need only a pattern in `buckets.rec`. An event that was sorted as the rules say, but feels wrong, needs a better rule.

## Who it's for

The aim is a general public resource: a place anyone can use to see what political events are on near them. For now the scope is deliberately personal, built around the maintainer's own interests and Victoria first, because it's easier to test in real life when one person depends on it. Features and sources get proven by actually using them before they're offered to everyone.

What follows from that:

- **Build it as if it were public already.** The rules below (what's kept, how sites are treated, how failure shows) apply now, not later. A personal tool is the cheapest place to get them right.
- **Don't promise what hasn't been tested.** The page isn't indexed by search engines and says it's AI-made and unaffiliated. It opens up when it has earned that, not before.
- **Write for someone who has never heard of it.** Labels, filters and explanations should make sense to a newcomer who doesn't know the maintainer's context.
- **Personal choices are visible, not hidden.** Where the maintainer's taste decides something (which groups are listed, what's hidden), it sits in a plain file anyone can read and change, so it can be replaced by a broader rule later.

## Why one calendar for many parties

Every party and group already publishes its own events, so a calendar of one party adds little. What's missing is the view across all of them: one place to see what is on, filter it by state, lean and importance, and one feed to subscribe to.

- **Breadth is the point.** A party's own page tells you what that party wants you to see. Putting parties and advocacy groups side by side shows what is happening, and where, across politics.
- **No party is the default.** Left-leaning and unplaced parties show first and the right-leaning ones sit behind a toggle with their own feed. That is a display choice for filtering, not a ranking, and the reason for each lean is shown.
- **Small and unfamiliar groups count.** The pages hardest to find and read (the ones that refuse bots, publish only a feed, or are linked from nowhere) are where a combined calendar helps most, which is why so much of this project is about access.
- **Where a source can't be read, say so.** A party we can't collect from is listed as "check by hand", never silently left out, so a gap on the calendar isn't mistaken for a quiet party.

## What a healthy civic mix looks like

Civic life is more than parties and rallies. The calendar should make it easy to find a mix of four things:

| Bucket | Share of civic attention | What it means | Rough rhythm |
|---|---|---|---|
| **Tend** | 40% | Looking after a place and its people: clean-ups, planting, working bees, mutual aid | Monthly, near home |
| **Learn** | 25% | Talks, forums, workshops | Every month or two, sometimes from people you disagree with |
| **Decide** | 20% | Voting, council meetings, consultations, citizens' assemblies | Every vote, plus a few local decisions a year |
| **Push** | 15% | Rallies, campaigning, doorknocking | When something matters enough to you |

The shares are of whatever time someone gives to civic life, not of their life, averaged over a year. **They are this project's own judgement, not a researched figure.** An election year will rightly look different.

- **Tend is the base.** It needs no agreement on politics, so people work beside those they'd otherwise only argue with.
- **Learn should lead somewhere.** Attention that never turns into action is closer to being a spectator.
- **Decide is the most neglected.** A council meeting has few people in the room, so each one counts for more.
- **Push works best in bursts.** Kept up constantly, it burns people out.

**It's a guide, never a score.** This is an opinion about balance, not a measure of anyone. People's time, health and caring duties differ, so the page doesn't count, rank or nag.

**What follows for the calendar:**

- Sort events by what a person would *do*, not by who runs them. Doorknocking is Push even when volunteers do it. Party meetings and socials are kept apart, since they mostly serve people already involved.
- When choosing the next source, favour the thinnest bucket.
- Tend and Decide sources don't need to be political groups. Section 1's test still applies: would the public want to know, and could they attend?

How events get sorted into the buckets is in [EDITORIAL.md](EDITORIAL.md#civic-buckets).

## 1. Publish what the public would want to know

The test for any event is: **would a member of the public want to know about it, and could they attend?** Rallies, forums, launches, conferences and AGMs pass. Internal logistics don't: committee meetings, casework check-ins, anything described as for members.

- Whether something is *public* and whether it's *worth listing* are separate questions. A group's own public page showing an event settles the first. It doesn't settle the second.
- Context decides what's public. A calendar a group embeds on its own events page is the group publishing it. Don't treat that as sensitive, and don't treat a hidden link as permission either.
- Filtering is an editorial choice, so keep it visible: `hide.txt`, `importance.rec` and each reader's allow-list. An event someone would expect to see shouldn't vanish silently. If a reader drops it, a rule says why.

## 2. Keep as little as possible

Only the **title, time, suburb, state and link** are kept. No street addresses, contacts or meeting links (Zoom, Teams, Jitsi). Some events are at people's homes, and a link to join a call is an invitation to the people it was sent to. Where a source offers more, the reader drops it. The event's own link takes people to the group, who can decide what to share. The one addition is a venue *name*: a well-known public venue (a town hall, a library, Trades Hall: the list is `venues.rec`), or the venue name from a location a group put in its own public iCal feed, cut down to the name with no street address, unit or postcode. Anything that reads as a home or a meeting link is dropped.

## 3. Two kinds of access: human and ours

Every source has a **human page**, which is canonical (what a person opens, what the group built for people, and what the calendar links to) and **our access** (what we actually fetch). They are often the same. They differ when a lighter, steadier route exists.

Prefer the lightest route that works, in this order:

1. **A feed made for machines** (iCal, JSON).
2. **Structured data in the page** (schema.org JSON-LD).
3. **The page's layout.** This is the most fragile, so it fails loudest.
4. **A real browser window**, only for sites that refuse everything else, and only on the maintainer's own computer.

Each source's human page, our page, how we read it and whether that needs a browser are recorded in `docs/sources.json` and on the "How events are collected" page, so other scrapers can reuse the list instead of rediscovering it.

## 4. Be a polite visitor

- Once a day for the sources we read, once a week for the pages we only watch, one request a second, with a user agent that names this repo.
- Never contact a site to rebuild the page (`--build-only`).
- Open a detail page only if the listing lacks something we need.
- **Never defeat a check.** If a site wants proof of a human, a human does it in the browser window (`--browser`), or we don't read that site. Where a site refuses that window too, the maintainer may visit the page themselves in an ordinary browser window and the script reads only the tab they left open (`handover.py`); it opens and clicks nothing. We don't solve CAPTCHAs, rotate identities or hide what we are.
- If a site doesn't want to be read, the answer is to link to it and check by hand.
- **Social networks (Facebook and the like) are linked, never requested.** Their events sit behind a login, so the card says "behind a login", not "no events", and a group that only posts there doesn't look quiet.

## 5. Fail loudly, keep what we had

A broken reader keeps its old events, the page says so, and the run goes red. An empty page is a failure unless emptiness is normal for that source, so a layout change is never mistaken for a quiet month. A source that can't run here (one that needs the browser, or that turns GitHub's servers away but not the maintainer's computer, in the weekly GitHub run) is skipped, not failed, and keeps what it had. Likewise a block seen only from GitHub never overwrites what a local run found.

## 6. Say what it is

The page says it was made with AI and isn't affiliated with any party. A party's lean is a rough grouping for filtering, never a verdict, and each card shows its reason. A group is listed because it is of interest to the maintainer and its events may interest others. Listing isn't endorsement.

## 7. Check against the real thing

Tests use pages rebuilt from what the sites showed on a given day, not their real HTML, so they prove our logic, not the site. When a reader is added or changed, run it against the live source once and look at the output before trusting it.
