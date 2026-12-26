"""Download suburb boundaries from OpenStreetMap for the areas our events are in, as small per-state files.

A stopgap until the Geoscape/ABS boundary files can be used (see tools/suburbs.py). Run by hand, rarely:

    python -m venv /tmp/geo && /tmp/geo/bin/pip install pyshp shapely requests
    /tmp/geo/bin/python tools/osm_suburbs.py [cache folder]

It reads the places in localities.rec, groups them into regions (a city and its surroundings), and asks the
public Overpass API for each region's suburbs (admin_level 9, which is how Australian suburbs and
localities are tagged) in half-degree tiles, one request every few seconds, with a user agent that names this
repo. Every answer is kept in the cache folder, so a re-run asks for nothing it already has. Then it writes
docs/suburbs/<state>.json in the format described in tools/suburbs.py.

Data: © OpenStreetMap contributors, Open Database Licence (https://www.openstreetmap.org/copyright)."""
import json
import sys
import time
from pathlib import Path

import requests
from shapely.geometry import LineString, MultiPolygon, Polygon
from shapely.ops import linemerge, polygonize, unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))
import suburbs as shared  # noqa: E402

ROOT = shared.ROOT
sys.path.insert(0, str(ROOT))
import recfile  # noqa: E402

API = "https://overpass-api.de/api/interpreter"
UA = "auspol-calendar/1.0 (one-off suburb boundary extract; https://github.com/mofosyne/auspol-calendar)"
PAUSE = 8          # seconds between requests
MARGIN = 0.3       # degrees (about 30 km) kept round every place, for the map's surroundings
TILE = 0.5         # degrees: size of one request
# Rough boxes (south, west, north, east) used only to decide which state's area to ask in.
STATE_BOXES = {"VIC": (-39.2, 140.9, -33.98, 150.05), "NSW": (-37.51, 140.99, -28.15, 153.64), "QLD": (-29.18, 138.0, -9.1, 153.55),
               "SA": (-38.06, 129.0, -26.0, 141.0), "WA": (-35.2, 112.9, -13.7, 129.0), "TAS": (-43.7, 143.8, -39.5, 148.5),
               "NT": (-26.0, 129.0, -10.9, 138.0), "ACT": (-35.93, 148.76, -35.12, 149.4)}


def regions():
    """Boxes (south, west, north, east) round groups of nearby event places."""
    spots = [(float(r["lat"]), float(r["lon"])) for r in recfile.read(ROOT / "localities.rec") if r["lat"]]
    groups = []
    for lat, lon in spots:
        for g in groups:
            if abs(g["lat"] - lat) < 0.7 and abs(g["lon"] - lon) < 0.7:
                g["pts"].append((lat, lon))
                break
        else:
            groups.append({"lat": lat, "lon": lon, "pts": [(lat, lon)]})
    return [(min(p[0] for p in g["pts"]) - MARGIN, min(p[1] for p in g["pts"]) - MARGIN,
             max(p[0] for p in g["pts"]) + MARGIN, max(p[1] for p in g["pts"]) + MARGIN) for g in groups]


def tiles(box):
    s, w, n, e = box
    lat = s
    while lat < n:
        lon = w
        while lon < e:
            yield (round(lat, 4), round(lon, 4), round(min(lat + TILE, n), 4), round(min(lon + TILE, e), 4))
            lon += TILE
        lat += TILE


def overlaps(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def ask(state, tile, cache):
    name = cache / f"{state}_{tile[0]}_{tile[1]}_{tile[2]}_{tile[3]}.json"
    if name.exists():
        return json.loads(name.read_text())
    query = (f'[out:json][timeout:120];area["ISO3166-2"="AU-{state}"]->.a;'
             f'rel(area.a)["boundary"="administrative"]["admin_level"="9"]["name"]({tile[0]},{tile[1]},{tile[2]},{tile[3]});out geom qt;')
    for attempt in range(3):
        time.sleep(PAUSE * (attempt + 1))
        r = requests.post(API, data={"data": query}, headers={"User-Agent": UA}, timeout=200)
        if r.status_code == 200:
            name.write_text(r.text)
            print(f"{state} {tile}: {len(r.json()['elements'])} suburbs")
            return r.json()
        print(f"{state} {tile}: HTTP {r.status_code}, waiting")
    raise SystemExit(f"giving up on {state} {tile}")


def shape_of(rel):
    """A relation's polygon: its outer ways joined up, less its inner ways."""
    def lines(role):
        return [LineString([(p["lon"], p["lat"]) for p in m["geometry"]]) for m in rel.get("members", [])
                if m.get("type") == "way" and m.get("role") == role and len(m.get("geometry", [])) >= 2]
    outer = list(polygonize(linemerge(lines("outer"))))
    if not outer:
        return None
    shape = unary_union(outer)
    inner = list(polygonize(linemerge(lines("inner"))))
    if inner:
        shape = shape.difference(unary_union(inner))
    return shape.buffer(0)


def main():
    cache = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".osm-cache"
    cache.mkdir(parents=True, exist_ok=True)
    found = {}   # (state, osm id) -> record
    for box in regions():
        for tile in tiles(box):
            for state, sbox in STATE_BOXES.items():
                if overlaps(tile, sbox):
                    data = ask(state, tile, cache)
                    for rel in data["elements"]:
                        found.setdefault((state, rel["id"]), rel)
    by_state = {}
    for (state, _), rel in found.items():
        geom = shape_of(rel)
        if geom is None or geom.is_empty:
            continue
        geom = geom.simplify(shared.TOLERANCE, preserve_topology=True)
        name = rel["tags"]["name"].strip()
        polys = shared.polygons(geom)
        if polys:
            by_state.setdefault(state, {})[f"{' '.join(name.lower().split())}, {state.lower()}"] = {
                "n": name, "k": f"{' '.join(name.lower().split())}, {state.lower()}", "p": polys}
    out = ROOT / "docs" / "suburbs"
    out.mkdir(parents=True, exist_ok=True)
    for state, rows in by_state.items():
        path = out / f"{state.lower()}.json"
        ordered = [rows[k] for k in sorted(rows)]
        path.write_text(json.dumps({"state": state, "source": "© OpenStreetMap contributors (ODbL)", "suburbs": ordered},
                                   separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
        print(f"{state}: {len(ordered)} suburbs, {path.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
