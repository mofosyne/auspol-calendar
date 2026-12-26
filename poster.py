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


def poster_events(rows):
    """Events a poster could show: every lean, hand-added ones included, only those with a known
    suburb (so no online-only events), past ones left to the browser to drop."""
    places = site_builder.localities()
    out = []
    for r in rows:
        spot = places.get(place_key(r["place"], r["state"]))
        if not spot:
            continue
        out.append({"t": r["title"], "s": r["start"], "e": r["end"], "p": r["place"], "k": place_key(r["place"], r["state"]),
                    "w": who(r), "u": r["url"], "st": r["state"], "i": site_builder.importance(r),
                    "lg": logo(r["party"]) or "", "lat": spot[0], "lon": spot[1]})
    return out


def poster_page(rows, now):
    events = poster_events(rows)
    seen = {}
    for e in events:
        seen.setdefault(e["k"], [e["p"] or e["k"], e["st"], e["lat"], e["lon"], 0])[4] += 1
    suburbs = sorted(seen.values(), key=lambda v: -v[4])
    data = {"events": events, "suburbs": suburbs, "centres": CENTRES, "site": SITE_URL, "name": SITE_NAME,
            "generated": now.date().isoformat()}
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    qr = (Path(__file__).parent / "vendor" / "qrcode.js").read_text(encoding="utf-8")
    return TEMPLATE.replace("{{NAME}}", SITE_NAME).replace("{{DATA}}", blob).replace("{{QR}}", qr)


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en-AU">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Civic events poster - {{NAME}}</title>
<style>
:root { color-scheme: light; --ink: #1d1d1b; --accent: #b3261e; }
* { box-sizing: border-box; }
body { margin: 0; font: 15px/1.4 system-ui, sans-serif; color: var(--ink); background: #eee; }
.controls { max-width: 210mm; margin: 0 auto; padding: .75rem 1rem; display: flex; flex-wrap: wrap; gap: .75rem; align-items: end; }
.controls label { display: flex; flex-direction: column; font-size: .8rem; gap: .2rem; }
.controls select, .controls button { font: inherit; padding: .35rem .5rem; }
.note { max-width: 210mm; margin: 0 auto .5rem; padding: 0 1rem; font-size: .85rem; color: #444; }
.sheet { width: 210mm; height: 297mm; margin: 0 auto 1rem; padding: 10mm; background: #fff; box-shadow: 0 0 6px #0003;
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
ol.list { margin: 0; padding: 0; list-style: none; columns: 2; column-gap: 7mm; flex: 1; }
ol.list li { display: grid; grid-template-columns: 7mm 1fr 17mm; gap: 2mm; align-items: start; font-size: 9.5pt; line-height: 1.2; margin: 0 0 2.6mm; break-inside: avoid; }
ol.list .n { width: 6.5mm; height: 6.5mm; border-radius: 50%; background: var(--accent); color: #fff; font-weight: 700; font-size: 8.5pt;
  display: flex; align-items: center; justify-content: center; }
ol.list .when { font-weight: 700; display: block; }
ol.list b { font-weight: 700; }
ol.list small { color: #444; display: flex; align-items: center; gap: 1.2mm; margin-top: .6mm; }
ol.list small img { width: 4.5mm; height: 4.5mm; object-fit: contain; flex: none; }
ol.list .qr svg { width: 17mm; height: 17mm; display: block; }
.measuring ol.list { padding-bottom: 4mm; }
.month { flex: none; text-align: right; font-size: 8pt; color: #666; }
.empty { padding: 1rem; border: 1px dashed #aaa; color: #444; }
@page { size: A4; margin: 0; }
@media print {
  body { background: #fff; }
  .controls, .note { display: none; }
  .sheet { margin: 0; box-shadow: none; }
}
@media (max-width: 800px) { .sheet { width: auto; height: auto; } .mapbox { width: 100%; height: 45vw; min-height: 180px; } ol.list { columns: 1; } }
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
<p class="note">Distances are in a straight line, not travel time. Dots sit at the centre of each suburb, not at the venue. Online-only events are left out. Each event has a QR code for its own page. The map draws suburb outlines from files on this site (OpenStreetMap data); if they can't load, it uses a few OpenStreetMap map tiles. In the print dialog, turn on "background graphics" if the dots look pale.</p>
<main class="sheet" id="sheet" aria-live="polite"></main>
<script>{{QR}}</script>
<script type="application/json" id="data">{{DATA}}</script>
<script>
const data = JSON.parse(document.getElementById("data").textContent);
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const MAXFIT = 24;  // the most we'd try to fit; the page takes as many as fit on one A4 sheet
const qrCache = new Map();
const MW = 720, MH = 322;  // the map's size in CSS pixels (190 x 85 mm at 96 dpi)
const days = ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"], months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];

// Centres: the main cities, then the suburbs that have events (busiest first).
const unique = [], seenLabel = new Set();
for (const c of [...data.centres.map(c => ({label: c[0], state: c[1], lat: c[2], lon: c[3]})),
                 ...data.suburbs.map(s => ({label: `${s[0]} ${s[1]}`, name: s[0], state: s[1], lat: s[2], lon: s[3]}))]) {
  if (!seenLabel.has(c.label.toLowerCase())) { seenLabel.add(c.label.toLowerCase()); unique.push(c); }
}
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
  return `${days[d.getDay()]} ${d.getDate()} ${months[d.getMonth()]} ${d.getFullYear()}${clock}`;
}

// Web Mercator: world pixel position at zoom z (tiles are 256 px).
const worldX = (lon, z) => (lon + 180) / 360 * 256 * 2 ** z;
const worldY = (lat, z) => { const s = Math.sin(lat * Math.PI / 180); return (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * 256 * 2 ** z; };

function mapHtml(c, shown, radius) {
  // Zoom in as far as keeps the centre and every dot inside the map, with a margin for the dots and labels.
  const pts = [c, ...shown], pad = 36;
  let z = 8;
  for (let t = 15; t >= 8; t--) {
    const xs = pts.map(p => worldX(p.lon, t)), ys = pts.map(p => worldY(p.lat, t));
    if (Math.max(...xs) - Math.min(...xs) <= MW - 2 * pad && Math.max(...ys) - Math.min(...ys) <= MH - 2 * pad) { z = t; break; }
  }
  const xs = pts.map(p => worldX(p.lon, z)), ys = pts.map(p => worldY(p.lat, z));
  const cx = (Math.max(...xs) + Math.min(...xs)) / 2, cy = (Math.max(...ys) + Math.min(...ys)) / 2;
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
  const metresPerPx = 156543.03 * Math.cos(c.lat * Math.PI / 180) / 2 ** z;
  const [ox, oy] = px(c);
  let svg = `<svg width="${MW}" height="${MH}" viewBox="0 0 ${MW} ${MH}" role="img" aria-label="Map of events near ${esc(c.label)}">`;
  svg += `<circle cx="${ox}" cy="${oy}" r="${radius * 1000 / metresPerPx}" fill="#1d1d1b10" stroke="#1d1d1b" stroke-width="1.5" stroke-dasharray="6 5"/>`;
  svg += `<rect x="${ox - 6}" y="${oy - 6}" width="12" height="12" fill="#1d1d1b" stroke="#fff" stroke-width="2"/>`;
  svg += `<text x="${ox + 10}" y="${oy + 4}" font-size="11" font-weight="700" fill="#1d1d1b" stroke="#fff" stroke-width="3" paint-order="stroke">${esc(c.name || c.label)}</text>`;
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
function outlineMap(c, shown, radius, states) {
  const pts = [c, ...shown], pad = 40;
  let z = 7;
  for (let t = 15; t >= 7; t -= 0.25) {
    const xs = pts.map(p => worldX(p.lon, t)), ys = pts.map(p => worldY(p.lat, t));
    if (Math.max(...xs) - Math.min(...xs) <= MW - 2 * pad && Math.max(...ys) - Math.min(...ys) <= MH - 2 * pad) { z = t; break; }
  }
  const xs = pts.map(p => worldX(p.lon, z)), ys = pts.map(p => worldY(p.lat, z));
  const left = (Math.max(...xs) + Math.min(...xs)) / 2 - MW / 2, top = (Math.max(...ys) + Math.min(...ys)) / 2 - MH / 2;
  const P = (lon, lat) => [worldX(lon, z) - left, worldY(lat, z) - top];
  const wanted = new Set(shown.map(e => e.k));
  let areas = "", names = [];
  for (const st of states) for (const s of (outlines[st] || {suburbs: []}).suburbs) {
    const [x0, y0] = P(s.b[0], s.b[3]), [x1, y1] = P(s.b[2], s.b[1]);
    if (x1 < -20 || y1 < -20 || x0 > MW + 20 || y0 > MH + 20) continue;
    const hot = wanted.has(s.k);
    let d = "";
    for (const poly of s.p) for (const ring of poly) d += "M" + ring.map(([lon, lat]) => P(lon, lat).map(v => v.toFixed(1)).join(",")).join("L") + "Z";
    areas += `<path d="${d}" fill-rule="evenodd" fill="${hot ? "#f1d3cf" : "#f4f1ea"}" stroke="${hot ? "#b3261e" : "#b9b3a5"}" stroke-width="${hot ? 1.2 : 0.7}"/>`;
    names.push({name: s.n, x: (x0 + x1) / 2, y: (y0 + y1) / 2, w: x1 - x0, h: y1 - y0, hot});
  }
  const groups = new Map();
  shown.forEach(e => { (groups.get(e.k) || groups.set(e.k, []).get(e.k)).push(e); });
  const dots = [...groups.values()].map(list => ({list, pos: P(list[0].lon, list[0].lat), r: list.length > 1 ? 11 : 9}));
  for (let pass = 0; pass < 8; pass++)
    for (const a of dots) for (const b of dots) if (a !== b) {
      const dx = b.pos[0] - a.pos[0], dy = b.pos[1] - a.pos[1], d = Math.hypot(dx, dy) || 0.1, min = a.r + b.r;
      if (d < min) { const k = (min - d) / 2 / d; a.pos[0] -= dx * k; a.pos[1] -= dy * k; b.pos[0] += dx * k; b.pos[1] += dy * k; }
    }
  const taken = dots.map(({pos: [x, y], r}) => [x - r, y - r, x + r, y + r]);
  const free = b => b[0] >= 2 && b[2] <= MW - 2 && b[1] >= 2 && b[3] <= MH - 2 && !taken.some(t => b[0] < t[2] && b[2] > t[0] && b[1] < t[3] && b[3] > t[1]);
  let labels = "";
  // Suburbs with events are named first, then the biggest others, wherever a name fits without covering a dot or another name.
  for (const n of names.sort((a, b) => b.hot - a.hot || b.w * b.h - a.w * a.h).slice(0, 60)) {
    if (!n.hot && (n.w < 55 || n.h < 22)) continue;
    const w = n.name.length * 5.2 + 4, box = [n.x - w / 2, n.y - 14, n.x + w / 2, n.y + 14 - 8 + 8];
    const hotDot = dots.some(({list}) => list[0].p === n.name);
    const at = n.hot ? [n.x, n.y + (hotDot ? 22 : 4)] : [n.x, n.y + 4];
    const b = [at[0] - w / 2, at[1] - 9, at[0] + w / 2, at[1] + 3];
    if (!free(b)) continue;
    taken.push(b);
    labels += `<text x="${at[0]}" y="${at[1]}" font-size="${n.hot ? 10 : 9}" text-anchor="middle" fill="${n.hot ? "#7a1a14" : "#777"}" ${n.hot ? 'font-weight="700"' : ""} stroke="#fffc" stroke-width="2.5" paint-order="stroke">${esc(n.name)}</text>`;
  }
  const [ox, oy] = P(c.lon, c.lat);
  let svg = `<svg width="${MW}" height="${MH}" viewBox="0 0 ${MW} ${MH}" role="img" aria-label="Map of events near ${esc(c.label)}">${areas}${labels}`;
  for (const {list, pos: [x, y], r} of dots) {
    svg += `<circle cx="${x}" cy="${y}" r="${r}" fill="#b3261e" stroke="#fff" stroke-width="2"/>`;
    svg += `<text x="${x}" y="${y + 3.8}" font-size="${list.length > 1 ? 9 : 11}" fill="#fff" font-weight="700" text-anchor="middle">${list.length > 1 ? list[0].n + "+" : list[0].n}</text>`;
  }
  svg += `<rect x="${ox - 5}" y="${oy - 5}" width="10" height="10" fill="#1d1d1b" stroke="#fff" stroke-width="2"/></svg>`;
  return `<div class="stage" id="stage" style="background:#dfe7ec">${svg}</div>
    <div class="credit">Suburb boundaries © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors</div>`;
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

async function draw() {
  const c = unique[+$("centre").value], radius = +$("radius").value, weeks = +$("weeks").value;
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const until = new Date(today); until.setDate(until.getDate() + weeks * 7);
  const inWindow = e => dayOf((e.e || e.s)) >= today && dayOf(e.s) < until;
  const all = data.events.filter(inWindow).sort((a, b) => a.s.localeCompare(b.s) || a.t.localeCompare(b.t));
  const near = all.filter(e => km(c, e) <= radius);
  await loadOutlines([c.state, ...near.map(e => e.st)]);
  const fmt = d => `${d.getDate()} ${months[d.getMonth()]}`;
  const last = new Date(until); last.setDate(last.getDate() - 1);
  const sheetHtml = (shown, map) => {
    const items = shown.map(e => `<li><span class="n">${e.n}</span><span class="what"><span class="when">${esc(when(e))}</span> <b>${esc(e.i === "key" ? "★ " + e.t : e.t)}</b>
      <small>${e.lg ? `<img src="${esc(e.lg)}" alt="">` : ""}<span>${esc(e.p || "")}${e.p ? " · " : ""}${esc(e.w)}</span></small></span><span class="qr">${qrSvg(e.u)}</span></li>`).join("");
    return `
    <div><p class="kicker">Civic events · get involved</p><h1>What's on near ${esc(c.name || c.label)}</h1>
    <p class="sub">Politics, community and advocacy events within ${radius} km, ${fmt(today)} to ${fmt(last)}.</p></div>
    <div class="mapbox">${map}</div>
    ${shown.length ? `<ol class="list">${items}</ol>` : `<p class="empty">No events found near here in this time. Try a bigger distance or more weeks.</p>`}
    <div class="month">${new Date().toLocaleDateString("en-AU", {month: "long", year: "numeric"})}</div>`;
  };
  // Take as many events as fit on the sheet (the map has a fixed size, so the list can be tried without it).
  const sheet = $("sheet");
  let shown = [];
  for (let k = Math.min(near.length, MAXFIT); k >= 1; k--) {
    shown = choose(near, k);
    shown.forEach((e, i) => e.n = i + 1);
    sheet.classList.add("measuring");  // a margin at the bottom of the list, so print differences don't tip it over
    sheet.innerHTML = sheetHtml(shown, "");
    const list = sheet.querySelector("ol.list");
    // Too many entries spill into a third column (sideways) or push the sheet taller than A4.
    if (sheet.scrollHeight <= sheet.clientHeight && list.scrollWidth <= list.clientWidth + 1) break;
  }
  if (!near.length) shown = [];
  const states = [c.state, ...shown.map(e => e.st)];
  const haveOutlines = states.every(st => outlines[st]);
  sheet.classList.remove("measuring");
  sheet.innerHTML = sheetHtml(shown, haveOutlines ? outlineMap(c, shown, radius, [...new Set(states)]) : mapHtml(c, shown, radius));
  fitMap();
}
for (const id of ["centre", "radius", "weeks"]) $(id).addEventListener("change", draw);
$("print").addEventListener("click", () => window.print());
window.addEventListener("resize", fitMap);
window.addEventListener("beforeprint", fitMap);
$("centre").value = String(unique.findIndex(c => c.label === "Melbourne CBD"));
draw();
</script>
</body>
</html>
"""
