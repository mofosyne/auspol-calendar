"""docs/groups.html: browse the events by group, and docs/groups/<id>.ics: one calendar feed per group.

One card per party or group: logo, name, what it is, the next few events, how many more are listed, a link
to the group's own events page, and a feed of just that group's events. Groups with nothing listed right now
are kept behind a toggle (they show where our data has gaps). Every group has an anchor, so a link like
groups.html#greens goes straight to its card. The page filters in the browser: a search box, kind of group
and topic. No lean is shown or filtered: groups are listed alike."""
from datetime import date
from html import escape

import site_builder
from parties import PARTIES, logo
from site_builder import SITE_NAME, SITE_NAV_CSS, KIND_LABELS, site_nav, where, times

NEXT = 3  # events shown on a card


def upcoming(rows, today):
    """{party id: its upcoming events, soonest first}."""
    by_group = {}
    for r in sorted(rows, key=lambda r: (r["start"], r["uid"])):
        if (r["end"] or r["start"])[:10] >= today:
            by_group.setdefault(r["party"], []).append(r)
    return by_group


def when(r):
    day = date.fromisoformat(r["start"][:10])
    return f"{day:%a} {day.day} {day:%b %Y}"


def card(pid, events):
    p = PARTIES[pid]
    image = logo(pid)
    img = f'<img class="logo" src="{image}" alt="" loading="lazy">' if image else '<span class="logo blank"></span>'
    kind = KIND_LABELS[p["kind"]].rstrip("s") if p["kind"] == "party" else "Advocacy or community group"
    topic = f' · <span class="tag">#{escape(p["topic"])}</span>' if p["topic"] else ""
    about = f'<p class="about">{escape(p["about"])}</p>' if p.get("about") else ""
    items = "".join(
        f'<li><span class="when">{escape(when(r))}</span> <a href="{escape(r["url"])}">{escape(r["title"])}</a>'
        f'<small class="muted">{escape(" · ".join(filter(None, [times(r), where(r)])))}</small></li>'
        for r in events[:NEXT])
    more = len(events) - NEXT
    count = (f"{len(events)} upcoming event{'s' if len(events) != 1 else ''}" + (f" (showing the next {NEXT})" if more > 0 else "")
             if events else "Nothing listed right now")
    links = []
    if events:
        links.append(f'<a href="groups/{escape(pid)}.ics">Calendar feed for this group</a>')
        links.append(f'<a href="poster.html?only={escape(pid)}">Poster for this group</a>')
    if p.get("events_url"):
        links.append(f'<a href="{escape(p["events_url"])}">Their events page</a>')
    elif p.get("website"):
        links.append(f'<a href="{escape(p["website"])}">Their website</a>')
    search = escape(f'{p["name"]} {p.get("about", "")} {p["topic"]}'.lower())
    return (f'<article class="group{"" if events else " empty"}" id="{escape(pid)}" data-kind="{p["kind"]}" '
            f'data-topic="{escape(p["topic"])}" data-search="{search}">'
            f'<header>{img}<div><h3><a href="#{escape(pid)}">{escape(p["name"])}</a></h3>'
            f'<p class="muted">{escape(kind)}{topic}</p></div></header>{about}'
            f'{"<ul class=next>" + items + "</ul>" if items else ""}'
            f'<p class="muted foot">{count}{" · " if links else ""}{" · ".join(links)}</p></article>')


def groups_page(rows, now):
    today = now.date().isoformat()
    by_group = upcoming(rows, today)
    # Groups with events first, the one with the soonest event first; then the rest by name.
    ids = sorted(PARTIES, key=lambda i: (0 if i in by_group else 1, by_group[i][0]["start"] if i in by_group else "",
                                         PARTIES[i]["name"].lower()))
    listed = [i for i in ids if i in by_group]
    empty = [i for i in ids if i not in by_group]
    topics = sorted({PARTIES[i]["topic"] for i in ids if PARTIES[i]["topic"]})
    topic_options = "".join(f'<option value="{escape(t)}">#{escape(t)}</option>' for t in topics)
    kind_options = "".join(f'<option value="{k}">{escape(v)}</option>' for k, v in KIND_LABELS.items())
    return f"""<!DOCTYPE html>
<html lang="en-AU">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Groups | {escape(SITE_NAME)}</title>
<link rel="icon" href="logo.svg" type="image/svg+xml">
<style>
:root {{ color-scheme: light dark; --muted: light-dark(#595959, #a8a8a8); --line: light-dark(#ddd, #3c3c3c); }}
* {{ box-sizing: border-box; }}
body {{ font: 1rem/1.45 system-ui, sans-serif; max-width: 70rem; margin: 0 auto; padding: 1rem; }}
{SITE_NAV_CSS}
header.top h1 {{ margin: 0; line-height: 1.2; display: flex; align-items: center; gap: .6rem; font-size: 2rem; }}
header.top h1 img {{ width: 2.2rem; height: 2.2rem; flex: none; }}
header.top p {{ margin: .25rem 0 1rem; color: var(--muted); }}
.muted {{ color: var(--muted); }}
.controls {{ display: flex; flex-wrap: wrap; gap: .75rem; align-items: end; margin: 0 0 1rem; }}
.controls label {{ display: flex; flex-direction: column; font-size: .85rem; gap: .2rem; color: var(--muted); }}
.controls input[type=search], .controls select {{ font: inherit; color: CanvasText; padding: .4rem .5rem; border: 1px solid var(--line); border-radius: .4rem; background: Canvas; min-width: 12rem; }}
.controls .check {{ flex-direction: row; align-items: center; gap: .4rem; }}
#count {{ margin: 0 0 .75rem; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(21rem, 1fr)); gap: .9rem; }}
article.group {{ border: 1px solid var(--line); border-radius: .5rem; padding: .7rem .9rem; display: flex; flex-direction: column; gap: .35rem; }}
article.group:target {{ outline: 2px solid currentColor; }}
article.group header {{ display: flex; gap: .7rem; align-items: center; }}
article.group h3 {{ margin: 0; font-size: 1.05rem; line-height: 1.25; }}
article.group h3 a {{ color: inherit; text-decoration: none; }}
article.group header p {{ margin: 0; font-size: .85rem; }}
img.logo, span.logo {{ width: 2.6rem; height: 2.6rem; object-fit: contain; flex: none; background: #fff; border: 1px solid var(--line); border-radius: .3rem; }}
span.logo.blank {{ background: none; border-style: dashed; }}
.about {{ margin: 0; font-size: .9rem; }}
ul.next {{ margin: 0; padding: 0; list-style: none; display: grid; gap: .35rem; font-size: .92rem; }}
ul.next .when {{ font-weight: 600; display: block; font-size: .85rem; }}
ul.next small {{ display: block; }}
.foot {{ margin: auto 0 0; font-size: .85rem; padding-top: .3rem; }}
.tag {{ color: light-dark(#b3261e, #ef9a9a); }}
article.empty {{ opacity: .8; }}
[hidden] {{ display: none !important; }}
</style>
</head>
<body>
{site_nav("groups")}
<header class="top">
<h1><img src="logo.svg" alt="">Groups</h1>
<p>Every party and group we follow, with its next events and a calendar feed of just that group. A group with nothing listed may simply not publish its events somewhere we can read.</p>
</header>
<div class="controls" id="controls">
  <label>Search <input type="search" id="q" placeholder="Name or topic"></label>
  <label>Kind <select id="kind"><option value="">Any</option>{kind_options}</select></label>
  <label>Topic <select id="topic"><option value="">Any</option>{topic_options}</select></label>
  <label class="check"><input type="checkbox" id="showEmpty"> Also show groups with nothing listed ({len(empty)})</label>
</div>
<p id="count" class="muted" aria-live="polite"></p>
<div class="grid" id="grid">
{"".join(card(i, by_group[i]) for i in listed)}
{"".join(card(i, []) for i in empty)}
</div>
<script>
const cards = [...document.querySelectorAll("article.group")];
const $ = id => document.getElementById(id);
function apply() {{
  const q = $("q").value.trim().toLowerCase(), kind = $("kind").value, topic = $("topic").value, empties = $("showEmpty").checked;
  let n = 0;
  for (const c of cards) {{
    const show = (empties || !c.classList.contains("empty") || location.hash === "#" + c.id) && (!kind || c.dataset.kind === kind)
      && (!topic || c.dataset.topic === topic) && (!q || c.dataset.search.includes(q));
    c.hidden = !show; if (show) n++;
  }}
  $("count").textContent = n + " group" + (n === 1 ? "" : "s") + " shown";
}}
for (const id of ["q", "kind", "topic", "showEmpty"]) $(id).addEventListener("input", apply);
window.addEventListener("hashchange", apply);
apply();
</script>
</body>
</html>
"""


def group_feeds(rows, now):
    """(party id, calendar feed bytes) for every group that has upcoming events."""
    out = []
    for pid, events in upcoming(rows, now.date().isoformat()).items():
        out.append((pid, site_builder.feed(events, now, PARTIES[pid]["name"]).encode()))
    return out
