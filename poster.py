"""docs/poster.html: a one-page A4 poster of events near a chosen place, to print or save as a PDF.

The page is static. It carries the events that have a suburb location, and the browser picks the
events within a chosen distance and draws them on a plain map: rings round the centre and one
numbered dot per suburb, with no tiles and no street detail (people think in suburbs they can
get to, not in streets). Nothing is requested from any other site."""
import json
from datetime import date

import site_builder
from site_builder import SITE_NAME, SITE_URL, place_key, who

# Places to centre a poster on besides the suburbs that have events: (label, lat, lon).
CENTRES = [
    ("Melbourne CBD", -37.8136, 144.9631), ("Geelong", -38.1499, 144.3617), ("Ballarat", -37.5622, 143.8503),
    ("Bendigo", -36.7570, 144.2794), ("Sydney CBD", -33.8688, 151.2093), ("Newcastle", -32.9283, 151.7817),
    ("Canberra", -35.2809, 149.1300), ("Brisbane CBD", -27.4698, 153.0251), ("Adelaide CBD", -34.9285, 138.6007),
    ("Perth CBD", -31.9505, 115.8605), ("Hobart", -42.8821, 147.3272), ("Darwin", -12.4634, 130.8456),
]


def poster_events(rows):
    """Events a poster could show: every lean, hand-added ones included, past ones left to the browser to drop."""
    places = site_builder.localities()
    out = []
    for r in rows:
        key = place_key(r["place"], r["state"])
        spot = places.get(key)
        online = r["state"] == "online"
        if not (spot or online):
            continue
        out.append({"t": r["title"], "s": r["start"], "e": r["end"], "p": r["place"], "k": key,
                    "w": who(r), "u": r["url"], "st": r["state"], "i": site_builder.importance(r),
                    "lat": spot[0] if spot else None, "lon": spot[1] if spot else None})
    return out


def poster_page(rows, now):
    events = poster_events(rows)
    seen = {}
    for e in events:
        if e["lat"] is not None:
            seen.setdefault(e["k"], [e["p"] or e["k"], e["st"], e["lat"], e["lon"], 0])[4] += 1
    suburbs = sorted(seen.values(), key=lambda v: -v[4])
    data = {"events": events, "suburbs": suburbs, "centres": CENTRES, "site": SITE_URL, "generated": now.date().isoformat()}
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return (TEMPLATE.replace("{{NAME}}", SITE_NAME).replace("{{SITE}}", SITE_URL).replace("{{DATA}}", blob))


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en-AU">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Local events poster - {{NAME}}</title>
<style>
:root { color-scheme: light; --ink: #1d1d1b; --accent: #b3261e; }
* { box-sizing: border-box; }
body { margin: 0; font: 15px/1.4 system-ui, sans-serif; color: var(--ink); background: #eee; }
.controls { max-width: 210mm; margin: 0 auto; padding: .75rem 1rem; display: flex; flex-wrap: wrap; gap: .75rem; align-items: end; }
.controls label { display: flex; flex-direction: column; font-size: .8rem; gap: .2rem; }
.controls select, .controls button { font: inherit; padding: .35rem .5rem; }
.note { max-width: 210mm; margin: 0 auto .5rem; padding: 0 1rem; font-size: .85rem; color: #444; }
.sheet { width: 210mm; min-height: 297mm; margin: 0 auto 1rem; padding: 12mm; background: #fff; box-shadow: 0 0 6px #0003;
  display: flex; flex-direction: column; gap: 6mm; }
.sheet h1 { margin: 0; font-size: 26pt; line-height: 1.1; }
.sheet .sub { margin: 0; color: #444; font-size: 11pt; }
.body { display: grid; grid-template-columns: 90mm 1fr; gap: 6mm; flex: 1; align-items: start; }
.map svg { width: 100%; height: auto; border: 1px solid #bbb; background: #fafaf7; }
.map .legend { font-size: 8pt; color: #555; margin: 1mm 0 0; }
ol.list { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 2.2mm; }
ol.list li { display: grid; grid-template-columns: 8mm 1fr; gap: 2mm; font-size: 10pt; line-height: 1.25; }
ol.list .n { width: 7mm; height: 7mm; border-radius: 50%; background: var(--accent); color: #fff; font-weight: 700; font-size: 9pt;
  display: flex; align-items: center; justify-content: center; }
ol.list .when { font-weight: 700; }
ol.list .what b { font-weight: 700; }
ol.list small { color: #444; display: block; }
.online { border-top: 1px solid #ccc; padding-top: 2mm; font-size: 9.5pt; }
.online h2 { margin: 0 0 1mm; font-size: 10pt; }
.foot { border-top: 2px solid var(--ink); padding-top: 3mm; font-size: 8.5pt; color: #333; display: grid; gap: 1mm; }
.empty { padding: 1rem; border: 1px dashed #aaa; color: #444; }
@page { size: A4; margin: 0; }
@media print {
  body { background: #fff; }
  .controls, .note { display: none; }
  .sheet { margin: 0; box-shadow: none; width: 210mm; min-height: 297mm; }
}
@media (max-width: 800px) { .sheet { width: auto; min-height: 0; } .body { grid-template-columns: 1fr; } }
</style>
</head>
<body>
<div class="controls">
  <label>Centre <select id="centre"></select></label>
  <label>Distance <select id="radius">
    <option value="5">5 km (walk or ride)</option><option value="10">10 km</option>
    <option value="25" selected>25 km (a trip across town)</option><option value="50">50 km (a longer trip)</option></select></label>
  <label>Next <select id="weeks"><option value="2">2 weeks</option><option value="4" selected>4 weeks</option><option value="8">8 weeks</option></select></label>
  <button id="print" type="button">Print or save as PDF</button>
  <a href="index.html">Back to the calendar</a>
</div>
<p class="note">Distances are in a straight line, not travel time. Dots sit at the centre of each suburb, not at the venue.</p>
<main class="sheet" id="sheet" aria-live="polite"></main>
<script type="application/json" id="data">{{DATA}}</script>
<script>
const data = JSON.parse(document.getElementById("data").textContent);
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const MAX = 14;  // what fits on one A4 page
const days = ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"], months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];

// Centres: the suburbs that have events (busiest first), then the main cities.
const centres = [
  ...data.centres.map(c => ({label: c[0], lat: c[1], lon: c[2]})),
  ...data.suburbs.map(s => ({label: `${s[0]} ${s[1]}`, lat: s[2], lon: s[3]})),
];
const seenLabel = new Set();
const unique = centres.filter(c => !seenLabel.has(c.label.toLowerCase()) && seenLabel.add(c.label.toLowerCase()));
$("centre").innerHTML = unique.map((c, i) => `<option value="${i}">${esc(c.label)}</option>`).join("");

function km(a, b) {
  const r = Math.PI / 180, dLat = (b.lat - a.lat) * r, dLon = (b.lon - a.lon) * r;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin(dLon / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(h));
}
const dayOf = s => new Date(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10));
function when(e) {
  const d = dayOf(e.s), t = e.s.length > 10 ? e.s.slice(11) : "";
  let clock = "";
  if (t) { const h = +t.slice(0, 2); clock = ` ${h % 12 || 12}${t.slice(3) === "00" ? "" : ":" + t.slice(3)}${h < 12 ? "am" : "pm"}`; }
  return `${days[d.getDay()]} ${d.getDate()} ${months[d.getMonth()]}${clock}`;
}

function draw() {
  const c = unique[+$("centre").value], radius = +$("radius").value, weeks = +$("weeks").value;
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const until = new Date(today); until.setDate(until.getDate() + weeks * 7);
  const inWindow = e => dayOf((e.e || e.s)) >= today && dayOf(e.s) < until;
  const all = data.events.filter(inWindow).sort((a, b) => a.s.localeCompare(b.s) || a.t.localeCompare(b.t));
  const near = all.filter(e => e.lat !== null && km(c, e) <= radius);
  const online = all.filter(e => e.st === "online");
  const shown = near.slice(0, MAX);
  shown.forEach((e, i) => e.n = i + 1);

  // Map: x east, y north, equirectangular around the centre (fine at this scale). It zooms to fit
  // the events shown, so a few nearby events aren't squashed into the middle of a 25 km circle.
  const W = 360, H = 360, R = 160, cosLat = Math.cos(c.lat * Math.PI / 180);
  const reach = Math.max(2, ...shown.map(e => km(c, e)));
  const steps = [1, 2, 5, 10, 20, 25, 50, 100];
  const outer = steps.find(v => v >= reach * 1.1) || radius;  // outer ring: a round number just past the farthest dot
  const scale = R / outer;
  const at = e => [W / 2 + (e.lon - c.lon) * 111.32 * cosLat * scale, H / 2 - (e.lat - c.lat) * 110.57 * scale];
  const groups = new Map();
  shown.forEach(e => { (groups.get(e.k) || groups.set(e.k, []).get(e.k)).push(e); });
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Map of events near ${esc(c.label)}">`;
  for (const f of [1, 0.5]) {
    svg += `<circle cx="${W / 2}" cy="${H / 2}" r="${R * f}" fill="none" stroke="#bbb" stroke-dasharray="4 4"/>`;
    svg += `<text x="${W / 2 + R * f * 0.71 + 3}" y="${H / 2 - R * f * 0.71 - 2}" font-size="10" fill="#777">${+(outer * f).toFixed(1)} km</text>`;
  }
  svg += `<rect x="${W / 2 - 5}" y="${H / 2 - 5}" width="10" height="10" fill="#1d1d1b"/>`;
  // Labels go below, above, right or left of a dot, whichever is free; one that fits nowhere is left to the list.
  const taken = [];
  const free = b => b[0] >= 2 && b[2] <= W - 2 && b[1] >= 2 && b[3] <= H - 2 && !taken.some(t => b[0] < t[2] && b[2] > t[0] && b[1] < t[3] && b[3] > t[1]);
  const label = (x, y, text, bold, dotR) => {
    const w = text.length * 5 + 4, h = 11;
    for (const [dx, dy, anchor] of [[0, dotR + 10, "middle"], [0, -dotR - 3, "middle"], [dotR + 3, 3, "start"], [-dotR - 3, 3, "end"]]) {
      const left = anchor === "middle" ? x + dx - w / 2 : anchor === "start" ? x + dx : x + dx - w;
      const box = [left, y + dy - 9, left + w, y + dy + 2];
      if (free(box)) {
        taken.push(box);
        return `<text x="${x + dx}" y="${y + dy}" font-size="9" text-anchor="${anchor}" fill="#333"${bold ? ' font-weight="700"' : ""}>${esc(text)}</text>`;
      }
    }
    return "";
  };
  taken.push([W / 2 - 6, H / 2 - 6, W / 2 + 6, H / 2 + 6]);
  let labels = label(W / 2, H / 2, c.label, true, 5);
  for (const list of groups.values()) {
    const [x, y] = at(list[0]), r = list.length > 1 ? 11 : 9;
    taken.push([x - r, y - r, x + r, y + r]);
  }
  for (const list of groups.values()) {
    const [x, y] = at(list[0]), r = list.length > 1 ? 11 : 9;
    labels += label(x, y, list[0].p + (list.length > 1 ? " (" + list.map(e => e.n).join(", ") + ")" : ""), false, r);
  }
  for (const list of groups.values()) {
    const [x, y] = at(list[0]);
    svg += `<circle cx="${x}" cy="${y}" r="${list.length > 1 ? 11 : 9}" fill="#b3261e"/>`;
    svg += `<text x="${x}" y="${y + 3.5}" font-size="${list.length > 1 ? 9 : 10}" fill="#fff" font-weight="700" text-anchor="middle">${list.length > 1 ? list[0].n + "+" : list[0].n}</text>`;
  }
  svg += labels;
  svg += `</svg>`;

  const more = near.length - shown.length;
  const items = shown.map(e => `<li><span class="n">${e.n}</span><span class="what"><span class="when">${esc(when(e))}</span> <b>${esc(e.i === "key" ? "★ " + e.t : e.t)}</b>
    <small>${esc(e.p || "")}${e.p ? " · " : ""}${esc(e.w)}</small></span></li>`).join("");
  const fmt = d => `${d.getDate()} ${months[d.getMonth()]}`;
  const last = new Date(until); last.setDate(last.getDate() - 1);
  $("sheet").innerHTML = `
    <div><h1>What's on near ${esc(c.label)}</h1>
    <p class="sub">Politics and community events within ${radius} km, ${fmt(today)} to ${fmt(last)}.</p></div>
    <div class="body">
      <div class="map">${svg}<p class="legend">Square: ${esc(c.label)}. Rings: distance in a straight line. Numbers match the list.</p></div>
      <div>${shown.length ? `<ol class="list">${items}</ol>` : `<p class="empty">No events found near here in this time. Try a bigger distance or more weeks.</p>`}
      ${more > 0 ? `<p class="sub">…and ${more} more at ${esc(data.site)}</p>` : ""}</div>
    </div>
    ${online.length ? `<div class="online"><h2>Online</h2>${online.slice(0, 4).map(e => `${esc(when(e))} <b>${esc(e.t)}</b> (${esc(e.w)})`).join(" · ")}</div>` : ""}
    <div class="foot">
      <span>Organisers can change or cancel an event, so check the group's own page before you go. All events and links: <b>${esc(data.site)}</b></span>
      <span>Printed ${new Date().toLocaleDateString("en-AU")} from data collected ${esc(data.generated)}. Suburb positions © OpenStreetMap contributors (Nominatim).</span>
    </div>`;
}
for (const id of ["centre", "radius", "weeks"]) $(id).addEventListener("change", draw);
$("print").addEventListener("click", () => window.print());
$("centre").value = String(unique.findIndex(c => c.label === "Melbourne CBD"));
draw();
</script>
</body>
</html>
"""
