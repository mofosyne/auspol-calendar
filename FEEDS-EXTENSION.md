# Proposal: opinions in feed lists (draft)

A small extension to OPML (and to `feeds.json`) so a list can say what its author thinks of the feeds and lists it points to. Draft, in use nowhere yet. Comments welcome as issues.

## The idea

A feed list is already a blogroll: "here is what I publish and what I follow". This adds two optional opinions per entry, and keeps each opinion attached to the list that gave it. Nobody publishes a single "official" score. A reader app that follows several lists can count them its own way.

## Two scores, not one

Both are whole numbers from 1 to 5. Leave a field out for "no opinion". The scale is fixed so scores from different lists can be compared.

| Field | Question it answers | 1 | 5 |
|---|---|---|---|
| `recommendation` | Do I vouch for this? | I have doubts about it | I recommend it |
| `salience` | How much does it matter to this list's audience? | Marginal | Essential, you should know it exists |

They are separate on purpose. A group can be highly salient but not recommended (people should know it exists, though the author disagrees with it or distrusts it), or recommended but marginal (a good small group). A single score would blur those.

An optional `note` gives a short reason, one sentence at most.

## In OPML

Add an XML namespace and put the fields on any `<outline>`. Readers that don't know the namespace ignore them, so the file stays valid OPML 2.0.

```xml
<opml version="2.0" xmlns:fc="https://mofosyne.github.io/auspol-calendar/ns/feeds/1">
  <head>
    <title>Example list</title>
    <ownerName>Example Group</ownerName>
    <ownerId>https://example.org/feeds.opml</ownerId>
  </head>
  <body>
    <outline type="text/calendar" text="Example Group events" url="https://example.org/events.ics"/>
    <outline text="A group I follow" type="link" url="https://other.example/events"
             fc:recommendation="4" fc:salience="3" fc:note="Runs open meetings every month"/>
    <outline text="Another list" type="include" url="https://other.example/feeds.opml"
             fc:recommendation="5" fc:salience="5"/>
  </body>
</opml>
```

`type="include"` is how lists chain: it points at another OPML (or `feeds.json`) list that a reader may follow.

## In feeds.json

Same fields, plain names, on any entry in `feeds`, `follows` or a new `lists` array:

```json
{
  "name": "Example list",
  "url": "https://example.org/",
  "feeds":   [{"title": "Example Group events", "url": "https://example.org/events.ics", "type": "text/calendar"}],
  "follows": [{"name": "A group I follow", "url": "https://other.example/events",
               "recommendation": 4, "salience": 3, "note": "Runs open meetings every month"}],
  "lists":   [{"name": "Another list", "url": "https://other.example/feeds.json",
               "recommendation": 5, "salience": 5}]
}
```

## Rules for readers

1. **Keep the source.** Show an opinion with the list that gave it ("rated 4 by Example Group"), not as a merged number.
2. **Ignore self-votes.** A list's opinion of its own feeds does not count.
3. **The reader chooses whose opinions count.** Let people pick the lists they trust. Any aggregate is the reader's, not the publisher's.
4. **Say how you counted.** If you show a total, show how many lists it came from.
5. **Don't chase includes without limit.** Cap depth, de-duplicate by URL, and keep the same politeness as for any page (see PHILOSOPHY.md).

## What this is not

- Not a ranking of political groups. A salience score is "how much it matters to my audience", not "how good or important the group is".
- Not a replacement for the accessibility rating on the For site admins page. That one measures how easy a site is for a program to read, and says nothing about the group.
- Not a new standard. It is a convention on top of OPML 2.0 and JSON, and it can be dropped without breaking either.

## Open questions

- Is 1 to 5 enough, or should "advise against" be a separate flag?
- Should `fc:` be a registered namespace, or just a convention in the README?
- How should a reader treat a list that rates everything 5?
