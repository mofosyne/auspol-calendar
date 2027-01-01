"""docs/poster.html: a one-page A4 poster of civic events near a chosen place, to print or save as a PDF.

The page is static. It carries the events that have a suburb location (online-only events are left
out: the poster is for going somewhere), and the browser picks the events within a chosen distance,
draws them as numbered dots on an OpenStreetMap map (a handful of tiles, loaded when the poster is
drawn, with the credit printed on the map), and adds a QR code that opens the calendar on the same
state. The QR code is made in the browser by vendor/qrcode.js (qrcode-generator by Kazuhiko Arase,
MIT licence), which is built into the page so it has no other files to load."""
import json
from pathlib import Path

import site_builder
from parties import logo
from site_builder import SITE_NAME, SITE_URL, place_key, who

# Places to centre a poster on besides the suburbs that have events: (label, state, lat, lon).
CENTRES = [
    ("Melbourne CBD", "VIC", -37.8136, 144.9631), ("Geelong", "VIC", -38.1499, 144.3617),
    ("Ballarat", "VIC", -37.5622, 143.8503), ("Bendigo", "VIC", -36.7570, 144.2794),
    ("Sydney CBD", "NSW", -33.8688, 151.2093), ("Newcastle", "NSW", -32.9283, 151.7817),
    ("Canberra", "ACT", -35.2809, 149.1300), ("Brisbane CBD", "QLD", -27.4698, 153.0251),
    ("Adelaide CBD", "SA", -34.9285, 138.6007), ("Perth CBD", "WA", -31.9505, 115.8605),
    ("Hobart", "TAS", -42.8821, 147.3272), ("Darwin", "NT", -12.4634, 130.8456),
]


# Ready-made posters: each big state's capital area (a circle round the CBD) and the rest of the state. The
# poster for one fills any spare room from the other, headed "Regional activity" or "A trip to the city".
# The last pair is a reference suburb the metro map must always show (Sunshine for Melbourne): the map keeps that
# scale every time, so posters look alike from month to month, and events farther out sit on the map's edge.
_METROS = [("VIC", "Victoria", "Melbourne", -37.8136, 144.9631, (-37.7886, 144.8325)),
           ("NSW", "New South Wales", "Sydney", -33.8688, 151.2093, (-33.8150, 151.0011)),
           ("QLD", "Queensland", "Brisbane", -27.4698, 153.0251, (-27.4989, 152.9731)),
           ("SA", "South Australia", "Adelaide", -34.9285, 138.6007, (-34.7625, 138.6419)),
           ("WA", "Western Australia", "Perth", -31.9505, 115.8605, (-31.8895, 116.0100))]
AREAS = []
for _st, _name, _city, _lat, _lon, _ref in _METROS:
    _base = {"state": _st, "statename": _name, "lat": _lat, "lon": _lon, "radius": 25, "city": f"{_city} CBD"}
    AREAS.append({**_base, "label": f"Metro {_city}", "kind": "metro", "ref": list(_ref)})
    AREAS.append({**_base, "label": f"Regional {_name}", "kind": "regional", "metro": f"Metro {_city}"})
AREAS.append({"label": "Canberra and the ACT", "kind": "whole", "state": "ACT", "statename": "the ACT", "lat": -35.2809,
              "lon": 149.1300, "radius": 30, "city": "Canberra"})


def poster_events(rows):
    """Events a poster could show: every lean, hand-added ones included, only those with a known
    suburb (so no online-only events), past ones left to the browser to drop."""
    places = site_builder.localities()
    out = []
    for r in rows:
        spot = places.get(place_key(r["place"], r["state"]))
        if not spot:
            continue
        out.append({"t": r["title"], "s": r["start"], "e": r["end"], "p": r["place"], "v": r.get("venue", ""), "k": place_key(r["place"], r["state"]),
                    "w": who(r), "u": r["url"], "st": r["state"], "i": site_builder.importance(r),
                    "lg": logo(r["party"]) or "", "lat": spot[0], "lon": spot[1],
                    "g": r["party"], "lo": r["source"] in site_builder.COUNCIL_MEETINGS, "ev": site_builder.PARTIES[r["party"]].get("events_url") or site_builder.PARTIES[r["party"]].get("website") or "", "kd": site_builder.PARTIES[r["party"]]["kind"], "ln": r["lean"],
                    "tg": [t for t in site_builder.tags_for(r) if t not in ("key", "groundwork")]})
    return out


def poster_page(rows, now):
    events = poster_events(rows)
    seen = {}
    for e in events:
        seen.setdefault(e["k"], [e["p"] or e["k"], e["st"], e["lat"], e["lon"], 0])[4] += 1
    suburbs = sorted(seen.values(), key=lambda v: -v[4])
    present = {t for e in events for t in e["tg"]}
    groups = {}
    for e in events:
        groups[e["g"]] = [e["g"], site_builder.PARTIES[e["g"]]["name"], e["kd"], e["ln"]]
    data = {"groups": sorted(groups.values(), key=lambda g: (g[2], g[1].lower())),
            "tagGroups": [[label, [t for t in tags if t in present]] for label, tags in site_builder.TAG_GROUPS[1:3]],
            "kinds": site_builder.KIND_LABELS, "events": events, "suburbs": suburbs, "centres": CENTRES, "areas": AREAS, "site": SITE_URL, "name": SITE_NAME,
            "generated": now.date().isoformat()}
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    qr = (Path(__file__).parent / "vendor" / "qrcode.js").read_text(encoding="utf-8")
    return TEMPLATE.replace("{{NAVCSS}}", site_builder.SITE_NAV_CSS).replace("{{NAV}}", site_builder.site_nav("poster")).replace("{{NAME}}", SITE_NAME).replace("{{DATA}}", blob).replace("{{QR}}", qr)


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en-AU">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Local poster | {{NAME}}</title>
<link rel="icon" href="logo.svg" type="image/svg+xml">
<style>
/* The page around the poster follows the rest of the site; the A4 sheet is paper, so it stays white. */
:root { color-scheme: light dark; --muted: light-dark(#595959, #a8a8a8); --line: light-dark(#ddd, #3c3c3c); --ink: #1d1d1b; --accent: #b3261e; }
* { box-sizing: border-box; }
body { font: 1rem/1.45 system-ui, sans-serif; max-width: 70rem; margin: 0 auto; padding: 1rem; }
{{NAVCSS}}
header h1 { margin: 0; line-height: 1.2; display: flex; align-items: center; gap: .6rem; font-size: 2rem; }
header h1 .logo { width: 2.2rem; height: 2.2rem; flex: none; }
header p { margin: .25rem 0 1rem; color: var(--muted); }
.controls { display: flex; flex-wrap: wrap; gap: .75rem; align-items: end; margin: 0 0 1rem; }
.controls label { display: flex; flex-direction: column; font-size: .85rem; gap: .2rem; color: var(--muted); }
.controls select, .controls input { font: inherit; color: CanvasText; padding: .4rem .5rem; border: 1px solid var(--line); border-radius: .4rem; background: Canvas; }
.controls button { font: inherit; padding: .5rem .9rem; border: 1px solid currentColor; border-radius: .4rem; background: none; color: inherit; cursor: pointer; font-weight: 600; }
.controls button:hover { background: light-dark(#f0f0f0, #2a2a2a); }
form#custom { display: grid; gap: .6rem; padding: .3rem 0 .5rem; }
form#custom fieldset { border: 0; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: .1rem .9rem; align-items: baseline; }
form#custom legend, form#custom .lab { font-weight: 600; color: CanvasText; padding: 0; margin: 0 .5rem .2rem 0; float: left; }
form#custom .lab { display: block; float: none; }
form#custom label { white-space: nowrap; }
form#custom .groups { max-height: 14rem; overflow: auto; columns: 2 18rem; border: 1px solid var(--line); border-radius: .4rem; padding: .4rem .6rem; }
form#custom .groups label.out { text-decoration: line-through; color: var(--muted); }
form#custom .groups label { display: block; white-space: normal; break-inside: avoid; }
form#custom button.mini { padding: .05rem .5rem; margin-left: .3rem; font-size: .85rem; font-weight: 400; }
form#custom button { font: inherit; padding: .3rem .7rem; border: 1px solid currentColor; border-radius: .4rem; background: none; color: inherit; cursor: pointer; justify-self: start; }
#previewnote, #maphint { margin: 0 0 .5rem; font-size: .9rem; color: var(--muted); }
details.note { margin: 0 0 1rem; border: 1px solid var(--line); border-radius: 6px; padding: .3rem .8rem; font-size: .9rem; color: var(--muted); }
details.note summary { cursor: pointer; font-weight: 600; padding: .2rem 0; color: CanvasText; }
.sheet { width: 210mm; height: 297mm; margin: 0 auto 1rem; padding: 10mm; background: #fff; color: var(--ink); box-shadow: 0 0 0 1px var(--line), 0 2px 10px #0003;
  display: flex; flex-direction: column; gap: 4mm; overflow: hidden; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.kicker { margin: 0; font-size: 9pt; letter-spacing: .12em; text-transform: uppercase; color: var(--accent); font-weight: 700; }
.sheet h1 { margin: 0; font-size: 25pt; line-height: 1.1; }
.sheet .sub { margin: 0; color: #444; font-size: 10.5pt; }
.mapbox { position: relative; width: 190mm; height: 85mm; overflow: hidden; border: 1px solid #999; background: #e9e6df; flex: none; }
.stage { position: absolute; left: 0; top: 0; width: 720px; height: 322px; transform-origin: 0 0; }
.stage img.tile { position: absolute; width: 256px; height: 256px; }
.stage svg { position: absolute; left: 0; top: 0; }
.credit { position: absolute; right: 0; bottom: 0; background: #fffc; font-size: 7pt; padding: 0 3px; color: #333; }
.credit a { color: inherit; }
ol.list { margin: 0; padding: 0; list-style: none; columns: 2; column-gap: 3mm; }
ol.list li { display: grid; grid-template-columns: 9mm 1fr 16mm; gap: 2mm; align-items: start; font-size: 9.5pt; line-height: 1.2; margin: 0 0 2mm; padding: 1.6mm; border: .25mm solid #b9b6ad; border-radius: 1.5mm; break-inside: avoid; }
ol.list .n { width: 6.5mm; height: 6.5mm; border-radius: 50%; background: var(--accent); color: #fff; font-weight: 700; font-size: 8.5pt;
  display: flex; align-items: center; justify-content: center; }
ol.list .when { font-weight: 700; display: block; }
ol.list b { font-weight: 700; }
ol.list small { color: #444; display: flex; align-items: center; gap: 1.2mm; margin-top: .6mm; }
ol.list li.first { margin-bottom: 0; border-bottom-left-radius: 0; border-bottom-right-radius: 0; break-after: avoid; }
ol.list li.meta { border-top-style: dashed; border-top-left-radius: 0; border-top-right-radius: 0; background: #f6f5f1; break-before: avoid; }
ol.list .tags { display: block; margin-top: .4mm; font-size: 7.5pt; color: var(--accent); }
ol.list .id { display: flex; flex-direction: column; align-items: center; gap: 1.2mm; }
ol.list .id img { width: 9mm; height: 9mm; object-fit: contain; }
ol.list .qr svg { width: 16mm; height: 16mm; display: block; }
.lists { flex: none; display: flex; flex-direction: column; gap: 3mm; }
.measuring .lists { padding-bottom: 4mm; }
h2.extras { margin: 1mm 0 0; font-size: 10pt; border-top: 1px solid #ccc; padding-top: 2mm; }
ol.list .n.x { background: #777; font-size: 9pt; }
.empty { padding: 1rem; border: 1px dashed #aaa; color: #444; }
@page { size: A4; margin: 0; }
.mapbox svg text, .mapbox svg polyline, .mapbox svg rect { pointer-events: none; }
.mapbox [data-n] { cursor: pointer; }
@media (hover: hover) { .mapbox path[data-n]:hover { fill: #dbe7f5; } }
@media print {
  nav.site, header, .controls, #pdfnote, #postnote, #previewnote, #maphint, details.note { display: none; }
  body { max-width: none; padding: 0; }
  .sheet { margin: 0; box-shadow: none; height: 296mm; break-after: avoid; zoom: 1 !important; }
}
</style>
</head>
<body>
{{NAV}}
<header>
<h1><img src="logo.svg" alt="" class="logo">Local poster</h1>
<p>A one-page A4 poster of the politics, community and advocacy events near you, with a map and a QR code for each event. Download it as a PDF to print or a PNG picture to share, or print it from here.</p>
</header>
<div class="controls">
  <label>Centre <select id="centre"></select></label>
  <label>or search a suburb or postcode <input id="search" list="found" size="18" maxlength="60" autocomplete="off" placeholder="Brunswick or 3056" aria-describedby="postnote"></label><datalist id="found"></datalist>
  <label>Distance <select id="radius">
    <option value="5">5 km (walk or ride)</option><option value="10">10 km</option>
    <option value="25" selected>25 km (a trip across town)</option><option value="50">50 km (a longer trip)</option></select></label>
  <label>Period <select id="weeks"><optgroup label="From today"><option value="2">Next 2 weeks</option><option value="4" selected>Next 4 weeks</option><option value="8">Next 8 weeks</option></optgroup><optgroup label="A calendar month" id="months"></optgroup></select></label>
  <button id="pdf" type="button">Download PDF</button>
  <button id="png" type="button">Download PNG</button>
  <button id="print" type="button">Print</button>
</div>
<p id="postnote" role="status" hidden></p>
<p id="pdfnote" role="status" hidden></p>
<details class="note" id="customiseBox"><summary>Customise the poster</summary>
<form id="custom"></form>
</details>
<details class="note"><summary>How this poster works</summary>
<p>The ready-made areas are a capital city (within 25 km of its CBD) and the rest of that state; if one has spare room, the other's events fill it under &ldquo;A trip to the city&rdquo; or &ldquo;Regional activity&rdquo;. Distances are in a straight line, not travel time. Suburbs and postcodes are placed roughly, from OpenStreetMap, and a large country postcode widens the distance to cover it. Council meetings show only near the council. Dots sit at the centre of each suburb, not at the venue. Online-only events are left out. Each event has a QR code for its own page. The map draws suburb outlines and the main passenger rail lines (dashed) from files on this site (OpenStreetMap data); if they can't load, it uses a few OpenStreetMap map tiles. In the print dialog, turn on "background graphics" if the dots look pale.</p></details>
<p id="previewnote" hidden>This is the whole A4 page, shrunk to fit your screen. Pinch to zoom in.</p>
<p id="maphint" hidden>Click or tap a suburb on the map to centre the poster there.</p>
<main class="sheet" id="sheet" aria-live="polite"></main>
<script>{{QR}}</script>
<script type="application/json" id="data">{{DATA}}</script>
<script>
const data = JSON.parse(document.getElementById("data").textContent);
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const MAXFIT = 24;  // the most we'd try to fit; the page takes as many as fit on one A4 sheet
const qrCache = new Map();
const LEANS = {left: "Left-leaning", right: "Right-leaning", unplaced: "Not placed left or right"};
// The Customise form: which kinds of group, which lean, which topics and activities, and any single group to leave out.
// Nothing ticked in a topic or activity row means "any". All choices are kept in the page address so a poster can be shared.
function buildCustom() {
  const box = (name, value, label, on) => `<label><input type="checkbox" name="${name}" value="${esc(value)}"${on ? " checked" : ""}> ${esc(label)}</label>`;
  const q = new URLSearchParams(location.search), list = k => q.has(k) ? q.get(k).split(",").filter(Boolean) : null;
  const kinds = list("kind"), leans = list("lean"), tags = new Set(list("tag") || []), off = new Set(list("off") || []);
  if (q.get("only")) for (const g of data.groups) if (g[0] !== q.get("only")) off.add(g[0]);  // ?only=<id>: just that one group
  const tagRows = data.tagGroups.filter(([, t]) => t.length).map(([label, t]) =>
    `<fieldset><legend>${esc(label === "What you'd do" ? "Only events you'd go to as a" : "Only events about")}</legend>${t.map(x => box("tag", x, "#" + x, tags.has(x))).join("")}</fieldset>`).join("");
  $("custom").innerHTML = `
    <fieldset><legend>Groups</legend>${Object.entries(data.kinds).map(([k, l]) => box("kind", k, l, !kinds || kinds.includes(k))).join("")}</fieldset>
    <fieldset><legend>Lean</legend>${Object.entries(LEANS).map(([k, l]) => box("lean", k, l, !leans || leans.includes(k))).join("")}</fieldset>
    ${tagRows}
    <div><span class="lab">Groups to include <button type="button" class="mini" data-set="1">All</button> <button type="button" class="mini" data-set="0">None</button></span><div class="groups">${data.groups.map(g => `<label data-kind="${g[2]}" data-lean="${g[3]}"><input type="checkbox" name="grp" value="${esc(g[0])}" data-keep="${off.has(g[0]) ? 0 : 1}"${off.has(g[0]) ? "" : " checked"}> ${esc(g[1])}</label>`).join("")}</div></div>
    <button type="button" id="resetCustom">Reset</button>`;
  $("resetCustom").addEventListener("click", () => {
    for (const i of $("custom").elements) if (i.type === "checkbox") { i.checked = i.name !== "tag"; i.dataset.keep = "1"; }
    syncGroups(); draw();
  });
  for (const b of document.querySelectorAll("#custom button.mini")) b.addEventListener("click", () => {
    for (const i of document.querySelectorAll("#custom input[name=grp]")) i.dataset.keep = b.dataset.set;
    syncGroups(); draw();
  });
  syncGroups();
}
// A group whose kind or lean is unticked is crossed out and left unticked; ticking that kind or lean again restores
// the person's own choice for the group.
function syncGroups() {
  const kinds = new Set(ticked("kind")), leans = new Set(ticked("lean"));
  for (const label of document.querySelectorAll("#custom .groups label")) {
    const box = label.querySelector("input"), out = !kinds.has(label.dataset.kind) || !leans.has(label.dataset.lean);
    label.classList.toggle("out", out);
    box.disabled = out;
    box.checked = out ? false : box.dataset.keep === "1";
  }
}
const ticked = name => [...document.querySelectorAll(`#custom input[name=${name}]:checked`)].map(i => i.value);
const allOf = name => [...document.querySelectorAll(`#custom input[name=${name}]`)].map(i => i.value);
function filters() {
  // Groups left out on purpose (not the ones crossed out because their kind or lean is unticked).
  const off = [...document.querySelectorAll("#custom input[name=grp]")].filter(i => i.dataset.keep === "0").map(i => i.value);
  return {kind: new Set(ticked("kind")), lean: new Set(ticked("lean")), tag: ticked("tag"), off: new Set(off)};
}
const passes = (f, e) => f.kind.has(e.kd) && f.lean.has(e.ln) && !f.off.has(e.g) && (!f.tag.length || f.tag.some(t => e.tg.includes(t)));
function saveUrl(pick, weeks) {
  const q = new URLSearchParams(), f = filters(), part = (k, all, now) => { if (now.length !== all.length) q.set(k, now.join(",")); };
  q.set("area", pick); q.set("weeks", weeks); if (!$("radius").disabled) q.set("radius", $("radius").value);
  part("kind", allOf("kind"), ticked("kind")); part("lean", allOf("lean"), ticked("lean"));
  if (f.tag.length) q.set("tag", f.tag.join(","));
  if (f.off.size) q.set("off", [...f.off].join(","));
  history.replaceState(null, "", "?" + q);
}
// A line for the printed poster saying what was left out, only when something was.
function filterNote(f) {
  const bits = [];
  if (f.tag.length) bits.push("only " + f.tag.map(t => "#" + t).join(", "));
  if (f.kind.size < Object.keys(data.kinds).length) bits.push("only " + [...f.kind].map(k => data.kinds[k].toLowerCase()).join(" and "));
  if (f.off.size) {
    // Few groups ticked: name them. Otherwise say how many were left out.
    const names = ticked("grp").map(id => (data.groups.find(g => g[0] === id) || [id, id])[1]);
    bits.push(!names.length ? "no groups ticked" : names.length <= 3 ? "only " + names.join(", ") : `${f.off.size} group${f.off.size > 1 ? "s" : ""} left out`);
  }
  return bits.join(" · ");
}
// What the poster is about, in words, for its subtitle.
function aboutFilters(f) {
  if (f.tag.length) { const t = f.tag.map(x => x.replace("-", " ")).join(" and ") + " events"; return t[0].toUpperCase() + t.slice(1); }
  if (f.kind.size === 1) return f.kind.has("party") ? "Political party events" : "Community and advocacy events";
  return "Politics, community and advocacy events";
}
const MW = 720, MH = 322;  // the map's size in CSS pixels (190 x 85 mm at 96 dpi)
const days = ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"], months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];

// Centres: the main cities, then the suburbs that have events (busiest first).
const unique = [], seenLabel = new Set();
for (const c of [...data.centres.map(c => ({label: c[0], state: c[1], lat: c[2], lon: c[3]})),
                 ...data.suburbs.map(s => ({label: `${s[0]} ${s[1]}`, name: s[0], state: s[1], lat: s[2], lon: s[3]}))]) {
  if (!seenLabel.has(c.label.toLowerCase())) { seenLabel.add(c.label.toLowerCase()); unique.push(c); }
}
$("centre").innerHTML = `<optgroup label="Ready-made areas">${data.areas.map((a, i) => `<option value="a${i}">${esc(a.label)}</option>`).join("")}</optgroup>`
  + `<optgroup label="Near a place">${unique.map((c, i) => `<option value="p${i}">${esc(c.label)}</option>`).join("")}</optgroup>`;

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
  return `${days[d.getDay()]} ${d.getDate()} ${months[d.getMonth()]} ${d.getFullYear()}${clock}`;
}

// Web Mercator: world pixel position at zoom z (tiles are 256 px).
const worldX = (lon, z) => (lon + 180) / 360 * 256 * 2 ** z;
const worldY = (lat, z) => { const s = Math.sin(lat * Math.PI / 180); return (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * 256 * 2 ** z; };

// The points a map must show: the centre if there is one, else the events (or Australia's middle if there are none).
let fallbackPoint = {lat: -28, lon: 134};  // set to the state's capital for a state poster with nothing of its own
const pointsFor = (c, shown) => c ? [c, ...shown] : shown.length ? shown : [fallbackPoint];
const topZoom = (c, shown) => c ? 13 : shown.length > 1 ? 12 : 8;  // never closer than a few suburbs across  // a lone dot, or none, shows the state, not a street

function mapHtml(c, shown, radius) {
  // Zoom in as far as keeps the centre and every dot inside the map, with a margin for the dots and labels.
  const pts = pointsFor(c, shown), pad = 36;
  let z = 5;
  const fits = t => {
    const xs = pts.map(p => worldX(p.lon, t)), ys = pts.map(p => worldY(p.lat, t));
    if (!c) return Math.max(...xs) - Math.min(...xs) <= MW - 2 * pad && Math.max(...ys) - Math.min(...ys) <= MH - 2 * pad;
    const mx = worldX(c.lon, t), my = worldY(c.lat, t);
    return xs.every(x => Math.abs(x - mx) <= MW / 2 - pad) && ys.every(y => Math.abs(y - my) <= MH / 2 - pad);
  };
  for (let t = topZoom(c, shown); t >= 5; t--) if (fits(t)) { z = t; break; }
  const xs = pts.map(p => worldX(p.lon, z)), ys = pts.map(p => worldY(p.lat, z));
  const cx = c ? worldX(c.lon, z) : (Math.max(...xs) + Math.min(...xs)) / 2, cy = c ? worldY(c.lat, z) : (Math.max(...ys) + Math.min(...ys)) / 2;
  const left = cx - MW / 2, top = cy - MH / 2;
  let tiles = "";
  for (let ty = Math.floor(top / 256); ty <= Math.floor((top + MH) / 256); ty++)
    for (let tx = Math.floor(left / 256); tx <= Math.floor((left + MW) / 256); tx++) {
      const n = 2 ** z;
      if (ty < 0 || ty >= n) continue;
      tiles += `<img class="tile" alt="" src="https://tile.openstreetmap.org/${z}/${((tx % n) + n) % n}/${ty}.png" style="left:${tx * 256 - left}px;top:${ty * 256 - top}px">`;
    }
  const px = p => [worldX(p.lon, z) - left, worldY(p.lat, z) - top];
  const groups = new Map();
  shown.forEach(e => { (groups.get(e.k) || groups.set(e.k, []).get(e.k)).push(e); });
  const dots = [...groups.values()].map(list => ({list, pos: px(list[0]), r: list.length > 1 ? 11 : 9}));
  for (let pass = 0; pass < 8; pass++)  // nudge dots apart if suburbs sit almost on top of each other
    for (const a of dots) for (const b of dots) if (a !== b) {
      const dx = b.pos[0] - a.pos[0], dy = b.pos[1] - a.pos[1], d = Math.hypot(dx, dy) || 0.1, min = a.r + b.r;
      if (d < min) { const k = (min - d) / 2 / d; a.pos[0] -= dx * k; a.pos[1] -= dy * k; b.pos[0] += dx * k; b.pos[1] += dy * k; }
    }
  let svg = `<svg width="${MW}" height="${MH}" viewBox="0 0 ${MW} ${MH}" role="img" aria-label="Map of events${c ? " near " + esc(c.label) : ""}">`;
  if (c) {
    const metresPerPx = 156543.03 * Math.cos(c.lat * Math.PI / 180) / 2 ** z;
    const [ox, oy] = px(c);
    svg += `<circle cx="${ox}" cy="${oy}" r="${radius * 1000 / metresPerPx}" fill="#1d1d1b10" stroke="#1d1d1b" stroke-width="1.5" stroke-dasharray="6 5"/>`;
    svg += `<rect x="${ox - 6}" y="${oy - 6}" width="12" height="12" fill="#1d1d1b" stroke="#fff" stroke-width="2"/>`;
    svg += `<text x="${ox + 10}" y="${oy + 4}" font-size="11" font-weight="700" fill="#1d1d1b" stroke="#fff" stroke-width="3" paint-order="stroke">${esc(c.name || c.label)}</text>`;
  }
  for (const {list, pos: [x, y], r} of dots) {
    svg += `<circle cx="${x}" cy="${y}" r="${r}" fill="#b3261e" stroke="#fff" stroke-width="2"/>`;
    svg += `<text x="${x}" y="${y + 3.8}" font-size="${list.length > 1 ? 9 : 11}" fill="#fff" font-weight="700" text-anchor="middle">${list.length > 1 ? list[0].n + "+" : list[0].n}</text>`;
  }
  svg += `</svg>`;
  return `<div class="stage" id="stage">${tiles}${svg}</div>
    <div class="credit">© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors</div>`;
}
// Suburb outlines (docs/suburbs/<state>.json, from OpenStreetMap): drawn when the files load, otherwise the tile map is used.
const outlines = {};
async function loadOutlines(states) {
  await Promise.all([...new Set(states)].filter(st => st && !(st in outlines)).map(async st => {
    try {
      const r = await fetch(`suburbs/${st.toLowerCase()}.json`);
      const j = r.ok ? await r.json() : null;
      if (j) for (const s of j.suburbs) {
        let a = 180, b = 90, c = -180, d = -90;
        for (const poly of s.p) for (const [x, y] of poly[0]) { a = Math.min(a, x); b = Math.min(b, y); c = Math.max(c, x); d = Math.max(d, y); }
        s.b = [a, b, c, d];
      }
      outlines[st] = j;
    } catch { outlines[st] = null; }
  }));
}
// Passenger rail lines (docs/rail.json, from OpenStreetMap): drawn on the suburb maps when the file loads.
let rail = null;
// The search box: a postcode ("z3056" in the Centre menu and the page address) or a suburb or town
// ("sBrunswick, VIC"). Both lists are only fetched when they are needed.
let searched = null;
const lists = {};
async function list(file) {
  if (!lists[file]) try { const r = await fetch(file); if (r.ok) lists[file] = await r.json(); } catch { /* said by the caller */ }
  return lists[file];
}
const stateOfPostcode = c => { const n = +c;
  if ((n >= 200 && n < 300) || (n >= 2600 && n <= 2618) || (n >= 2900 && n <= 2920)) return "ACT";
  return {0: "NT", 1: "NSW", 2: "NSW", 3: "VIC", 4: "QLD", 5: "SA", 6: "WA", 7: "TAS", 8: "VIC", 9: "QLD"}[c[0]]; };
const plain = t => t.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
let suburbs = null;
async function loadSuburbs() {
  const all = suburbs ? null : await list("places.json");
  if (all) suburbs = Object.entries(all).flatMap(([state, rows]) => rows.map(([name, lat, lon, code]) => {
    const label = `${name}, ${state}${code ? " " + code : ""}`;
    return {label, name, state, lat, lon, key: plain(label), short: plain(name)}; }));
  return suburbs;
}
const say = words => { $("postnote").textContent = words; $("postnote").hidden = !words; };
// Sets `searched` and the Centre menu from what was typed; false (with a note on the page) if it isn't one place.
async function useSearch(typed) {
  typed = typed.trim();
  if (!typed) { say(""); return false; }
  const sorry = "The list of places couldn't load. Choose one from the Centre menu instead.";
  let place, value, text;
  if (/^\d+$/.test(typed)) {
    if (typed.length !== 4) { say("A postcode has four digits."); return false; }
    const codes = await list("postcodes.json");
    if (!codes) { say(sorry); return false; }
    const at = codes[typed];
    if (!at) { say(`We don't have a location for ${typed}. Try a neighbouring postcode, or a suburb name.`); return false; }
    const name = at[3] || `postcode ${typed}`;
    place = {label: name, name, code: typed, state: stateOfPostcode(typed), lat: at[0], lon: at[1], size: at[2]};
    value = "z" + typed; text = at[3] ? `${at[3]} (${typed})` : typed;
  } else {
    if (!await loadSuburbs()) { say(sorry); return false; }
    const key = plain(typed), exact = suburbs.filter(s => s.key === key), named = exact.length ? exact : suburbs.filter(s => s.short === key);
    const hits = named.length ? named : suburbs.filter(s => s.key.startsWith(key));
    if (!hits.length) { say(`We couldn't find \u201c${typed}\u201d. Check the spelling, or try its postcode.`); return false; }
    if (hits.length > 1) {
      say(`Which one? ${hits.slice(0, 8).map(h => h.label).join("; ")}${hits.length > 8 ? "; and more" : ""}. Type the name with its state.`);
      suggest(typed); return false;
    }
    place = hits[0]; value = "s" + place.label; text = place.label;
  }
  say("");
  searched = place;
  $("mine")?.remove();
  $("centre").insertAdjacentHTML("afterbegin", `<optgroup label="Your search" id="mine"><option value="${esc(value)}">${esc(text)}</option></optgroup>`);
  $("centre").value = value; $("search").value = value.slice(1);
  return true;
}
// A click on a suburb (or an event's dot) on the map centres the poster there, as if it had been searched for.
$("sheet").addEventListener("click", async ev => {
  const hit = ev.target.closest(".mapbox [data-n]");
  if (!hit || !await loadSuburbs()) return;
  const [lat, lon] = hit.dataset.at.split(",").map(Number), key = plain(hit.dataset.n);
  const same = suburbs.filter(s => s.short === key && s.state === hit.dataset.s).sort((a, b) => km({lat, lon}, a) - km({lat, lon}, b));
  if (same.length && await useSearch(same[0].label)) draw();
});
function suggest(typed) {
  const key = plain(typed);
  const hits = key.length < 2 || /^\d/.test(key) || !suburbs ? [] : suburbs.filter(s => s.key.startsWith(key));
  hits.sort((a, b) => a.short.length - b.short.length || a.key.localeCompare(b.key));
  $("found").innerHTML = hits.slice(0, 12).map(h => `<option value="${esc(h.label)}"></option>`).join("");
}
$("search").addEventListener("input", async () => { await loadSuburbs(); suggest($("search").value); });
$("search").addEventListener("change", async () => { if (await useSearch($("search").value)) draw(); });
$("centre").addEventListener("change", () => { $("search").value = /^[zs]/.test($("centre").value) ? $("centre").value.slice(1) : ""; say(""); });
async function loadRail() {
  if (rail !== null) return;
  try { const r = await fetch("rail.json"); rail = r.ok ? (await r.json()).lines : []; } catch { rail = []; }
}
function outlineMap(c, shown, radius, states, ref) {
  // With a centre (a city) the map is centred on it. It zooms in as far as keeps every dot in view, but never
  // closer than a city's reference suburb needs (Sunshine for Melbourne), so city posters look alike each time.
  const pad = 40, all = pointsFor(c, shown), refPts = ref ? [c, {lat: ref[0], lon: ref[1]}] : [];
  let z = 5;
  const fits = (t, pts) => {
    const xs = pts.map(p => worldX(p.lon, t)), ys = pts.map(p => worldY(p.lat, t));
    if (!c) return Math.max(...xs) - Math.min(...xs) <= MW - 2 * pad && Math.max(...ys) - Math.min(...ys) <= MH - 2 * pad;
    const cx = worldX(c.lon, t), cy = worldY(c.lat, t);
    return pts.every((p, i) => Math.abs(xs[i] - cx) <= MW / 2 - pad && Math.abs(ys[i] - cy) <= MH / 2 - pad);
  };
  const zoomFor = pts => { for (let t = topZoom(c, shown); t >= (c ? 9 : 5); t -= 0.25) if (fits(t, pts)) return t; return c ? 9 : 5; };
  z = Math.min(zoomFor(all), ref ? zoomFor(refPts) : 99);
  const pts = all;
  const xs = pts.map(p => worldX(p.lon, z)), ys = pts.map(p => worldY(p.lat, z));
  const left = (c ? worldX(c.lon, z) : (Math.max(...xs) + Math.min(...xs)) / 2) - MW / 2, top = (c ? worldY(c.lat, z) : (Math.max(...ys) + Math.min(...ys)) / 2) - MH / 2;
  const P = (lon, lat) => [worldX(lon, z) - left, worldY(lat, z) - top];
  // A place named "Djilang / Geelong" matches the suburb called either part.
  let tracks = "";
  for (const line of rail || []) {
    const pts = line.p.map(([lon, lat]) => P(lon, lat));
    if (pts.every(([x, y]) => x < -20 || y < -20 || x > MW + 20 || y > MH + 20)) continue;
    tracks += `<polyline points="${pts.map(p => p.map(v => v.toFixed(1)).join(",")).join(" ")}" fill="none" stroke="#fff" stroke-width="3"/>`
      + `<polyline points="${pts.map(p => p.map(v => v.toFixed(1)).join(",")).join(" ")}" fill="none" stroke="#666" stroke-width="1.3" stroke-dasharray="4 3"/>`;
  }
  const wanted = new Set(shown.flatMap(e => { const [name, st] = e.k.split(", "); return [e.k, ...name.split(" / ").map(n => `${n.trim()}, ${st}`)]; }));
  let areas = "", names = [];
  for (const st of states) for (const s of (outlines[st] || {suburbs: []}).suburbs) {
    const [x0, y0] = P(s.b[0], s.b[3]), [x1, y1] = P(s.b[2], s.b[1]);
    if (x1 < -20 || y1 < -20 || x0 > MW + 20 || y0 > MH + 20) continue;
    const hot = wanted.has(s.k);
    let d = "";
    for (const poly of s.p) for (const ring of poly) d += "M" + ring.map(([lon, lat]) => P(lon, lat).map(v => v.toFixed(1)).join(",")).join("L") + "Z";
    areas += `<path data-n="${esc(s.n)}" data-s="${st}" data-at="${(s.b[1] + s.b[3]) / 2},${(s.b[0] + s.b[2]) / 2}" d="${d}" fill-rule="evenodd" fill="${hot ? "#f1d3cf" : "#f4f1ea"}" stroke="${hot ? "#b3261e" : "#b9b3a5"}" stroke-width="${hot ? 1.2 : 0.7}"/>`;
    if (c && s.n === c.name) continue;  // the centre has its own label
    names.push({name: s.n, x: (x0 + x1) / 2, y: (y0 + y1) / 2, w: x1 - x0, h: y1 - y0, hot});
  }
  const groups = new Map();
  shown.forEach(e => { (groups.get(e.k) || groups.set(e.k, []).get(e.k)).push(e); });
  const dots = [...groups.values()].map(list => ({list, pos: P(list[0].lon, list[0].lat), r: list.length > 1 ? 11 : 9}));
  // Events beyond the frame sit on its edge as hollow dots, on the line towards where they are.
  for (const d of dots) {
    const [x, y] = d.pos, m = 14;
    if (x < m || x > MW - m || y < m || y > MH - m) {
      d.out = true;
      const k = Math.min(1, ...[(MW / 2 - m) / Math.abs(x - MW / 2 || 1e-9), (MH / 2 - m) / Math.abs(y - MH / 2 || 1e-9)]);
      d.pos = [MW / 2 + (x - MW / 2) * k, MH / 2 + (y - MH / 2) * k];
    }
  }
  for (let pass = 0; pass < 8; pass++)
    for (const a of dots) for (const b of dots) if (a !== b) {
      const dx = b.pos[0] - a.pos[0], dy = b.pos[1] - a.pos[1], d = Math.hypot(dx, dy) || 0.1, min = a.r + b.r;
      if (d < min) { const k = (min - d) / 2 / d; a.pos[0] -= dx * k; a.pos[1] -= dy * k; b.pos[0] += dx * k; b.pos[1] += dy * k; }
    }
  const taken = dots.map(({pos: [x, y], r}) => [x - r, y - r, x + r, y + r]);
  const free = b => b[0] >= 2 && b[2] <= MW - 2 && b[1] >= 2 && b[3] <= MH - 2 && !taken.some(t => b[0] < t[2] && b[2] > t[0] && b[1] < t[3] && b[3] > t[1]);
  const [ox, oy] = c ? P(c.lon, c.lat) : [0, 0];
  let centreMark = "";
  if (c) {
    centreMark = `<rect x="${ox - 6}" y="${oy - 6}" width="12" height="12" fill="#1d1d1b" stroke="#fff" stroke-width="2"/>`;
    // The name goes on whichever side has room (right, left, below, above) without covering a dot.
    const name = c.name || c.label, w = name.length * 6.3 + 6;
    const spots = [[ox + 10, oy + 4, "start", ox + 10, ox + 10 + w], [ox - 10, oy + 4, "end", ox - 10 - w, ox - 10],
                   [ox - w / 2, oy + 22, "start", ox - w / 2, ox + w / 2], [ox - w / 2, oy - 12, "start", ox - w / 2, ox + w / 2]];
    const at = spots.find(([, y, , x0, x1]) => x0 > 2 && x1 < MW - 2 && free([x0, y - 11, x1, y + 3])) || spots[0];
    taken.push([at[3], at[1] - 11, at[4], at[1] + 3], [ox - 7, oy - 7, ox + 7, oy + 7]);
    centreMark += `<text x="${at[0]}" y="${at[1]}" text-anchor="${at[2]}" font-size="11" font-weight="700" fill="#1d1d1b" stroke="#fff" stroke-width="3" paint-order="stroke">${esc(name)}</text>`;
  }
  let labels = "";
  // Suburbs with events are named first, then the biggest others, wherever a name fits without covering a dot or another name.
  for (const n of names.sort((a, b) => b.hot - a.hot || b.w * b.h - a.w * a.h).slice(0, 60)) {
    if (!n.hot && (n.w < 55 || n.h < 22)) continue;
    const w = n.name.length * 5.2 + 4, box = [n.x - w / 2, n.y - 14, n.x + w / 2, n.y + 14 - 8 + 8];
    const hotDot = dots.some(({list}) => list[0].p === n.name);
    const tries = n.hot ? (hotDot ? [22, -14, 36, -26] : [4, 22, -14]) : [4];
    let at, b;
    for (const dy of tries) { at = [n.x, n.y + dy]; b = [at[0] - w / 2, at[1] - 9, at[0] + w / 2, at[1] + 3]; if (free(b)) break; b = null; }
    if (!b) continue;
    taken.push(b);
    labels += `<text x="${at[0]}" y="${at[1]}" font-size="${n.hot ? 10 : 9}" text-anchor="middle" fill="${n.hot ? "#7a1a14" : "#777"}" ${n.hot ? 'font-weight="700"' : ""} stroke="#fffc" stroke-width="2.5" paint-order="stroke">${esc(n.name)}</text>`;
  }
  let svg = `<svg width="${MW}" height="${MH}" viewBox="0 0 ${MW} ${MH}" role="img" aria-label="Map of events${c ? " near " + esc(c.label) : ""}">${areas}${tracks}${labels}`;
  for (const {list, pos: [x, y], r, out} of dots) {
    svg += `<circle data-n="${esc(list[0].p.split(" / ")[0])}" data-s="${list[0].st}" data-at="${list[0].lat},${list[0].lon}" cx="${x}" cy="${y}" r="${r}" fill="${out ? "#fff" : "#b3261e"}" stroke="${out ? "#b3261e" : "#fff"}" stroke-width="2"/>`;
    svg += `<text x="${x}" y="${y + 3.8}" font-size="${list.length > 1 ? 9 : 11}" fill="${out ? "#b3261e" : "#fff"}" font-weight="700" text-anchor="middle">${list.length > 1 ? list[0].n + "+" : list[0].n}</text>`;
  }
  if (c) svg += centreMark;
  svg += `</svg>`;
  return `<div class="stage" id="stage" style="background:#dfe7ec">${svg}</div>
    <div class="credit">Suburb boundaries and rail lines © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors</div>`;
}
// On a screen narrower than the page, show the whole A4 page smaller, so the preview is what prints.
function fitPreview() {
  const room = document.documentElement.clientWidth - 32, scale = Math.min(1, room / 794);
  $("sheet").style.zoom = scale;
  $("previewnote").hidden = scale === 1;
}

function fitMap() {  // scale the 720 px stage to the box (1:1 on paper)
  const box = document.querySelector(".mapbox"), stage = $("stage");
  if (box && stage) stage.style.transform = `scale(${box.clientWidth / MW})`;
}

function qrSvg(text) {
  if (qrCache.has(text)) return qrCache.get(text);
  const qr = qrcode(0, "L"); qr.addData(text); qr.make();  // low error correction: the smallest code for a long address
  const n = qr.getModuleCount(), q = 2;
  let path = "";
  for (let r = 0; r < n; r++) for (let k = 0; k < n; k++) if (qr.isDark(r, k)) path += `M${k + q},${r + q}h1v1h-1z`;
  const svg = `<svg viewBox="0 0 ${n + 2 * q} ${n + 2 * q}" role="img" aria-label="QR code for this event's page" shape-rendering="crispEdges"><path d="${path}" fill="#000"/></svg>`;
  qrCache.set(text, svg);
  return svg;
}

// One box for a run of the same meeting (same group, title, place and time of day on 2 or more dates).
function whenSeries(list) {
  const ds = list.map(e => dayOf(e.s)), t = list[0].s.length > 10 ? list[0].s.slice(11) : "";
  let clock = "";
  if (t) { const h = +t.slice(0, 2); clock = `${h % 12 || 12}${t.slice(3) === "00" ? "" : ":" + t.slice(3)}${h < 12 ? "am" : "pm"}`; }
  const sameDay = ds.every(d => d.getDay() === ds[0].getDay());
  const weekly = sameDay && ds.every((d, i) => i === 0 || Math.round((d - ds[i - 1]) / 864e5) === 7);
  const dateText = (d, last) => `${sameDay ? "" : days[d.getDay()] + " "}${d.getDate()} ${months[d.getMonth()]}${last ? " " + d.getFullYear() : ""}`;
  const shownDates = ds.slice(0, 5).map((d, i, a) => dateText(d, i === a.length - 1 && ds.length <= 5));  // the year, once, at the end
  const lead = sameDay ? (weekly ? "Every " : "") + days[ds[0].getDay()] + (weekly ? "" : "s") + " " + clock : clock;
  return `${lead.trim()}: ${shownDates.join(", ")}${ds.length > 5 ? ` and ${ds.length - 5} more` : ""}`;
}
function seriesOf(list) {
  const groups = new Map();
  for (const e of list) {
    const key = [e.w, e.t, e.p || "", e.s.length > 10 ? e.s.slice(11) : ""].join("|");
    (groups.get(key) || groups.set(key, []).get(key)).push(e);
  }
  return [...groups.values()].map(g => g.length > 2 ? {...g[0], series: g} : g).flat().sort((a, b) => a.s.localeCompare(b.s) || a.t.localeCompare(b.t));
}

// When more events qualify than fit, every organisation gets one before any gets a second, and within
// each round the more important events (key, then regular, then groundwork) and the earlier ones come first.
// An organisation's repeats of one meeting title come after its other events. The page then shows them by date.
const RANK = {key: 0, regular: 1, groundwork: 2};
const byImportance = (a, b) => (RANK[a.i] ?? 1) - (RANK[b.i] ?? 1) || a.s.localeCompare(b.s);
function choose(list, max) {
  if (list.length <= max) return list;
  const orgs = new Map();
  for (const e of list) { if (!orgs.has(e.w)) orgs.set(e.w, []); orgs.get(e.w).push(e); }
  for (const [org, events] of orgs) {
    events.sort(byImportance);
    const seen = new Set(), first = [], repeats = [];
    for (const e of events) { (seen.has(e.t) ? repeats : first).push(e); seen.add(e.t); }
    orgs.set(org, [...first, ...repeats]);
  }
  const picked = [];
  for (let round = 0; picked.length < max; round++) {
    const layer = [...orgs.values()].map(events => events[round]).filter(Boolean).sort(byImportance);
    if (!layer.length) break;
    picked.push(...layer.slice(0, max - picked.length));
  }
  return picked.sort((a, b) => a.s.localeCompare(b.s) || a.t.localeCompare(b.t));
}

const extentKm = pts => Math.max((Math.max(...pts.map(p => p.lat)) - Math.min(...pts.map(p => p.lat))) * 111,
                                  (Math.max(...pts.map(p => p.lon)) - Math.min(...pts.map(p => p.lon))) * 90);

async function draw() {
  const pick = $("centre").value, weeks = $("weeks").value;
  const area = pick[0] === "a" ? data.areas[+pick.slice(1)] : null;
  $("radius").disabled = !!area;
  const place = area ? null : /^[zs]/.test(pick) ? searched : unique[+pick.slice(1)];
  const radius = area ? area.radius : Math.max(+$("radius").value, place.size || 0);
  // The map's centre: the place, or the city for "Metro X"; none for the rest of a state.
  const c = area ? (area.kind === "regional" ? null : {label: area.city, name: area.city, state: area.state, lat: area.lat, lon: area.lon}) : place;
  const today = new Date(); today.setHours(0, 0, 0, 0);
  // "2", "4", "8": that many weeks from today. "m0", "m1", "m2": this month (the rest of it), next month, the month after.
  const monthly = weeks[0] === "m", offset = monthly ? +weeks.slice(1) : 0;
  const from = monthly && offset ? new Date(today.getFullYear(), today.getMonth() + offset, 1) : today;
  const until = monthly ? new Date(today.getFullYear(), today.getMonth() + offset + 1, 1) : new Date(today.getTime() + (+weeks) * 7 * 864e5);
  const inWindow = e => dayOf((e.e || e.s)) >= from && dayOf(e.s) < until;
  const filt = filters();
  // A council's meetings are for its own residents: only on a poster centred within 5 km, or one of that council alone.
  const alone = data.groups.length - filt.off.size === 1, local = e => !e.lo || alone || (place && km(place, e) <= 5);
  const all = data.events.filter(inWindow).filter(local).filter(e => passes(filt, e)).sort((a, b) => a.s.localeCompare(b.s) || a.t.localeCompare(b.t));
  // What the poster is about, and what can fill spare room: the other half of the state, under its own heading.
  let main, other = [], otherTitle = "", title, what;
  if (area) {
    const inState = all.filter(e => e.st === area.state), inside = e => km(area, e) <= area.radius;
    const metro = inState.filter(inside), rest = inState.filter(e => !inside(e));
    if (area.kind === "metro") { main = metro; other = rest; otherTitle = "Regional activity"; what = `in ${area.label} (within ${area.radius} km of ${area.city})`; }
    else if (area.kind === "regional") { main = rest; other = metro; otherTitle = "A trip to the city"; what = `across ${area.statename}, outside ${area.metro}`; }
    else { main = inState; what = `in ${area.statename}`; }
    title = `What's on in ${area.label}`;
  } else {
    main = all.filter(e => km(place, e) <= radius);
    title = `What's on near ${place.name || place.label}`; what = `within ${radius} km${place.code ? " of postcode " + place.code : ""}`;
  }
  saveUrl(pick, weeks);
  await Promise.all([loadOutlines([c ? c.state : area.state, ...main.map(e => e.st)]), loadRail()]);
  // Months only, so the poster doesn't say which day it was made.
  const fmt = d => d.toLocaleDateString("en-AU", {month: "long", year: "numeric"});
  const last = new Date(until); last.setDate(last.getDate() - 1);
  const meta = e => `<li class="meta"><span class="id"><span class="n x">+</span></span><span class="what"><span class="when">${esc(whenSeries(e.series.slice(1)))}</span> <b>More dates: ${esc(e.w)}</b>
      <small><span>The full list is on their events page (${esc(hostOf(e.ev || e.u))}). Scan the code.</span></small></span><span class="qr" data-u="${esc(e.ev || e.u)}">${qrSvg(e.ev || e.u)}</span></li>`;
  const hostOf = u => { try { const x = new URL(u); return (x.host + x.pathname).replace(/^www\./, "").replace(/\/$/, ""); } catch { return u; } };
  const li = (e, trip) => `<li${e.series ? ' class="first"' : ''}><span class="id"><span class="n${trip ? " x" : ""}">${trip ? "↗" : e.n}</span>${e.lg ? `<img src="${esc(e.lg)}" alt="">` : ""}</span><span class="what"><span class="when">${esc(when(e))}</span> <b>${esc(e.i === "key" ? "★ " + e.t : e.t)}</b>
      <small><span>${esc(e.v ? e.v + ", " : "")}${esc(e.p || "")}${e.p ? " · " : ""}${esc(e.w)}</span></small>${e.tg.length ? `<span class="tags">${e.tg.slice(0, 3).map(t => "#" + esc(t)).join(" ")}</span>` : ""}</span><span class="qr" data-u="${esc(e.u)}">${qrSvg(e.u)}</span></li>`;
  const note = filterNote(filt);
  const span = fmt(from) === fmt(last) ? fmt(from) : `${fmt(from)} to ${fmt(last)}`;
  const covers = monthly ? (offset ? "" : "the rest of ") + span : `${weeks} weeks: ${span}`;
  const sheetHtml = (shown, extras, map) => `
    <div><p class="kicker">Civic events · get involved</p><h1>${esc(title)}</h1>
    <p class="sub">${esc(aboutFilters(filt))} ${esc(what)}.<br><b>Covers ${covers}</b> · times can change: scan a code to check first${note ? `<br><i class="filt">Filtered: ${esc(note)}</i>` : ""}</p></div>
    <div class="mapbox">${map}</div>
    <div class="lists">
    ${shown.length ? `<ol class="list">${shown.map(e => li(e, false) + (e.series ? meta(e) : "")).join("")}</ol>` : `<p class="empty">No events found in this area in this time. Try a longer period.</p>`}
    ${extras.length ? `<h2 class="extras">${esc(otherTitle)}</h2><ol class="list">${extras.map(e => li(e, true) + (e.series ? meta(e) : "")).join("")}</ol>` : ""}
    </div>`;
  // Take as many events as fit on the sheet: this area's first, then the other half's if there is room.
  // (The map has a fixed size, so the lists can be tried without it.)
  const sheet = $("sheet");
  sheet.style.zoom = 1;  // measured at full size, so every screen picks the same events
  const fitSheet = (mainList, otherList) => {
    let shown = [], extras = [];
    for (let k = Math.min(mainList.length + otherList.length, MAXFIT); k >= 1; k--) {
      shown = choose(mainList, Math.min(k, mainList.length));
      extras = k > shown.length ? choose(otherList, k - shown.length) : [];
      shown.forEach((e, i) => e.n = i + 1);
      sheet.classList.add("measuring");  // a margin at the bottom, so print differences don't tip it over
      sheet.innerHTML = sheetHtml(shown, extras, "");
      if (sheet.scrollHeight <= sheet.clientHeight) break;
    }
    return {shown, extras};
  };
  let {shown, extras} = fitSheet(main, other);
  // Repeats of one meeting are combined into one box only when that lets more different events onto the sheet.
  if (shown.length + extras.length < main.length + other.length) {
    const kinds = list => new Set(list.map(e => [e.w, e.t, e.p || "", e.s.length > 10 ? e.s.slice(11) : ""].join("|"))).size;
    const plainVariety = kinds(shown) + kinds(extras);
    const combined = fitSheet(seriesOf(main), seriesOf(other));
    if (kinds(combined.shown) + kinds(combined.extras) > plainVariety) ({shown, extras} = combined);
    else { ({shown, extras} = fitSheet(main, other)); }
  }
  if (!main.length && !other.length) { shown = []; extras = []; }
  const states = [c ? c.state : area.state, ...shown.map(e => e.st)];
  // Suburb outlines suit a city; a whole state at once would be patches, so that uses the map tiles.
  fallbackPoint = area ? {lat: area.lat, lon: area.lon} : fallbackPoint;
  const wide = extentKm(pointsFor(c, shown)) > 90 || (!c && shown.length < 2);
  const haveOutlines = !wide && states.every(st => outlines[st]);
  sheet.classList.remove("measuring");
  sheet.innerHTML = sheetHtml(shown, extras, haveOutlines ? outlineMap(c, shown, radius, [...new Set(states)], area && area.ref) : mapHtml(c, shown, radius));
  $("maphint").hidden = !haveOutlines;
  fitPreview(); fitMap();
}
for (const id of ["centre", "radius", "weeks"]) $(id).addEventListener("change", draw);
$("custom").addEventListener("change", e => {
  if (e.target.name === "grp") e.target.dataset.keep = e.target.checked ? "1" : "0";
  syncGroups(); draw();
});
$("print").addEventListener("click", () => window.print());
// The PDF and PNG are made here in the browser: the sheet is laid out at A4 in a hidden frame (so a phone gets the same page as a
// desktop), drawn as a 300 dpi picture, and saved as it is (PNG) or wrapped in a one-page PDF with a link over each event.
const dataUrl = async src => {
  const res = await fetch(src);
  if (!res.ok) throw new Error(src);
  const blob = await res.blob();
  return new Promise((ok, no) => { const f = new FileReader(); f.onload = () => ok(f.result); f.onerror = no; f.readAsDataURL(blob); });
};
async function sheetPicture() {
  const W = 794, H = 1123, SCALE = 2480 / W;  // A4 in CSS pixels
  const css = [...document.styleSheets].flatMap(x => [...x.cssRules]).filter(x => !(x instanceof CSSMediaRule) && !(x instanceof CSSPageRule)).map(x => x.cssText).join("\n")
    + "\n:root { color-scheme: light; } .sheet { margin: 0; box-shadow: none; }";
  const copy = $("sheet").cloneNode(true);
  copy.removeAttribute("id"); copy.style.zoom = "";
  const stage = copy.querySelector(".stage");
  if (stage) stage.style.transform = "scale(calc(716 / 720))";
  await Promise.all([...copy.querySelectorAll("img")].map(async i => {
    try { i.src = await dataUrl(i.src); }
    catch (err) { if (i.classList.contains("tile")) throw err; i.remove(); }  // a missing logo is fine, a missing map isn't
  }));
  const frame = document.createElement("iframe");
  frame.style.cssText = `position:fixed;left:-9999px;top:0;width:${W + 40}px;height:${H}px;border:0`;
  document.body.append(frame);
  try {
    const doc = frame.contentDocument;
    const style = doc.createElement("style"); style.textContent = css; doc.head.append(style);
    doc.body.style.cssText = "margin:0;padding:0;max-width:none";
    const page = doc.importNode(copy, true); doc.body.append(page);
    const links = [...page.querySelectorAll("[data-u]")].map(q => { const b = q.closest("li").getBoundingClientRect(); return {u: q.dataset.u, x: b.left / W, y: b.top / H, w: b.width / W, h: b.height / H}; });
    const box = document.createElementNS("http://www.w3.org/1999/xhtml", "div");
    box.style.cssText = "font: 16px/1.45 system-ui, sans-serif";
    const inner = document.createElementNS("http://www.w3.org/1999/xhtml", "style"); inner.textContent = css;
    box.append(inner, copy);
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${W * SCALE}" height="${H * SCALE}" viewBox="0 0 ${W} ${H}"><foreignObject width="${W}" height="${H}">${new XMLSerializer().serializeToString(box)}</foreignObject></svg>`;
    const img = new Image();
    img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
    await img.decode();
    await new Promise(ok => setTimeout(ok, 300));  // some browsers finish the pictures inside a moment later
    const canvas = document.createElement("canvas"); canvas.width = 2480; canvas.height = 3508;
    const g = canvas.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, canvas.width, canvas.height);
    g.drawImage(img, 0, 0, canvas.width, canvas.height);
    return {canvas, links};
  } finally { frame.remove(); }
}
const encode = (canvas, type) => new Promise((ok, no) => canvas.toBlob(b => b ? ok(b) : no(new Error("no picture")), type, 0.92));
function onePagePdf({jpeg, w, h, links}, title) {
  const PW = 595.28, PH = 841.89, enc = new TextEncoder(), parts = [], at = [];
  let size = 0;
  const put = x => { const b = typeof x === "string" ? enc.encode(x) : x; parts.push(b); size += b.length; };
  const obj = (n, ...body) => { at[n] = size; put(`${n} 0 obj\n`); body.forEach(put); put("\nendobj\n"); };
  const str = t => "(" + t.replace(/[^ -~]/g, "-").replace(/[\\()]/g, "\\$&") + ")";
  const safe = links.flatMap(l => { try { const u = new URL(l.u); return /^https?:$/.test(u.protocol) ? [{...l, u: u.href}] : []; } catch { return []; } });
  const rect = l => [l.x * PW, PH - (l.y + l.h) * PH, (l.x + l.w) * PW, PH - l.y * PH].map(v => v.toFixed(2)).join(" ");
  const draw = `q ${PW} 0 0 ${PH} 0 0 cm /P Do Q`;
  put("%PDF-1.4\n");
  obj(1, "<< /Type /Catalog /Pages 2 0 R >>");
  obj(2, "<< /Type /Pages /Kids [3 0 R] /Count 1 >>");
  obj(3, `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${PW} ${PH}] /Resources << /XObject << /P 5 0 R >> >> /Contents 4 0 R /Annots [${safe.map(l =>
    `<< /Type /Annot /Subtype /Link /Border [0 0 0] /Rect [${rect(l)}] /A << /S /URI /URI ${str(l.u)} >> >>`).join(" ")}] >>`);
  obj(4, `<< /Length ${draw.length} >>\nstream\n${draw}\nendstream`);
  obj(5, `<< /Type /XObject /Subtype /Image /Width ${w} /Height ${h} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpeg.length} >>\nstream\n`, jpeg, "\nendstream");
  obj(6, `<< /Title ${str(title)} >>`);
  const start = size;
  put(`xref\n0 7\n0000000000 65535 f \n${at.slice(1).map(o => String(o).padStart(10, "0") + " 00000 n \n").join("")}trailer\n<< /Size 7 /Root 1 0 R /Info 6 0 R >>\nstartxref\n${start}\n%%EOF\n`);
  return new Blob(parts, {type: "application/pdf"});
}
async function download(button, kind) {
  const note = $("pdfnote"), label = button.textContent;
  $("pdf").disabled = $("png").disabled = true; button.textContent = `Making the ${kind}…`; note.hidden = true;
  try {
    const period = $("weeks").value.startsWith("m") ? $("weeks").selectedOptions[0].text.replace(/^.*\((.*)\)$/, "$1") : $("weeks").value + " weeks";
    const title = `Civic events, ${$("sheet").querySelector("h1").textContent}, ${period}`;
    const {canvas, links} = await sheetPicture();
    const file = kind === "PNG" ? await encode(canvas, "image/png")
      : onePagePdf({jpeg: new Uint8Array(await (await encode(canvas, "image/jpeg")).arrayBuffer()), w: canvas.width, h: canvas.height, links}, title);
    const a = document.createElement("a");
    a.href = URL.createObjectURL(file);
    a.download = title.toLowerCase().replace(/'/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") + "." + kind.toLowerCase();
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 60000);
  } catch (err) {
    console.warn(err);
    note.textContent = `The ${kind} couldn't be made in this browser. Use Print and choose \u201cSave as PDF\u201d instead.`;
    note.hidden = false;
  }
  $("pdf").disabled = $("png").disabled = false; button.textContent = label;
}
$("pdf").addEventListener("click", () => download($("pdf"), "PDF"));
$("png").addEventListener("click", () => download($("png"), "PNG"));
window.addEventListener("resize", () => { fitPreview(); fitMap(); });
window.addEventListener("beforeprint", fitMap);
{ const t = new Date(), name = k => new Date(t.getFullYear(), t.getMonth() + k, 1).toLocaleDateString("en-AU", {month: "long", year: "numeric"});
  $("months").innerHTML = [`<option value="m0">Rest of this month (${name(0)})</option>`, `<option value="m1">${name(1)}</option>`, `<option value="m2">${name(2)}</option>`].join(""); }
buildCustom();
{ const q = new URLSearchParams(location.search);
  if ([...$("centre").options].some(o => o.value === q.get("area"))) $("centre").value = q.get("area"); else $("centre").value = "a0";
  if (q.get("only") && !q.has("area")) {  // a single group: open on the area where most of its events are
    const mine = data.events.filter(e => e.g === q.get("only") && e.lat != null), score = a => mine.filter(e => a.kind === "regional" ? e.st === a.state && km(a, e) > a.radius : e.st === a.state && km(a, e) <= a.radius).length;
    let best = 0; data.areas.forEach((a, i) => { if (score(a) > score(data.areas[best])) best = i; });
    $("centre").value = "a" + best; if (!q.has("weeks")) $("weeks").value = "8";
  }
  if ([...$("weeks").options].some(o => o.value === q.get("weeks"))) $("weeks").value = q.get("weeks");
  if (["5", "10", "25", "50"].includes(q.get("radius"))) $("radius").value = q.get("radius");
  if (q.has("tag") || q.has("off") || q.has("kind") || q.has("lean")) $("customiseBox").open = true; }
{ const asked = new URLSearchParams(location.search).get("area") || "";
  (/^[zs]/.test(asked) ? useSearch(asked.slice(1)) : Promise.resolve()).then(draw); }
</script>
</body>
</html>
"""
