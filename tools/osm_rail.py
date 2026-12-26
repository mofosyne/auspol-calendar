"""Download passenger rail lines for the big cities from OpenStreetMap, as one small file for the poster maps.

Run by hand, rarely:

    python -m venv /tmp/geo && /tmp/geo/bin/pip install shapely requests
    /tmp/geo/bin/python tools/osm_rail.py [cache folder]

For each capital it asks the public Overpass API once for the ways that belong to train or subway routes
inside a box round the city (about 60 km each way), with a user agent that names this repo. The answers are
kept in the cache folder, so a re-run asks for nothing it already has. The lines are simplified hard (this is
for finding your way, not for surveying) and written to docs/rail.json as
{"source", "lines": [{"c": "Melbourne", "p": [[lon, lat], ...]}, ...]}.

Data: © OpenStreetMap contributors, Open Database Licence (https://www.openstreetmap.org/copyright)."""
import json
import sys
import time
from pathlib import Path

import requests
from shapely.geometry import LineString
from shapely.ops import linemerge, unary_union

ROOT = Path(__file__).resolve().parent.parent
API = "https://overpass-api.de/api/interpreter"
UA = "auspol-calendar/1.0 (one-off rail line extract; https://github.com/mofosyne/auspol-calendar)"
PAUSE = 8
CITIES = {"Melbourne": (-37.8136, 144.9631), "Sydney": (-33.8688, 151.2093), "Brisbane": (-27.4698, 153.0251),
          "Adelaide": (-34.9285, 138.6007), "Perth": (-31.9505, 115.8605)}
HALF = 0.55        # degrees, about 60 km
TOLERANCE = 0.002  # degrees, about 200 m: the lines are only a guide
SOURCE = "© OpenStreetMap contributors (ODbL)"


def ask(name, box, cache):
    f = cache / f"rail-{name}.json"
    if f.exists():
        return json.loads(f.read_text())
    s, w, n, e = box
    q = (f'[out:json][timeout:180];rel["route"~"^(train|subway)$"]({s},{w},{n},{e});way(r)({s},{w},{n},{e});out geom;')
    time.sleep(PAUSE)
    r = requests.post(API, data={"data": q}, headers={"User-Agent": UA}, timeout=240)
    r.raise_for_status()
    f.write_text(r.text)
    return r.json()


def main(cache):
    cache.mkdir(parents=True, exist_ok=True)
    out = []
    for name, (lat, lon) in CITIES.items():
        data = ask(name, (lat - HALF, lon - HALF, lat + HALF, lon + HALF), cache)
        lines = [LineString([(p["lon"], p["lat"]) for p in el["geometry"]]) for el in data["elements"]
                 if el.get("type") == "way" and len(el.get("geometry", [])) > 1]
        merged = linemerge(unary_union(lines))
        parts = list(merged.geoms) if hasattr(merged, "geoms") else [merged]
        n = 0
        for part in parts:
            part = part.simplify(TOLERANCE)
            if part.length < 0.01:  # under a kilometre or so: stubs and sidings
                continue
            out.append({"c": name, "p": [[round(x, 3), round(y, 3)] for x, y in part.coords]})
            n += 1
        print(f"{name}: {len(lines)} ways -> {n} lines")
    dest = ROOT / "docs" / "rail.json"
    dest.write_text(json.dumps({"source": SOURCE, "lines": out}, separators=(",", ":")))
    print(f"wrote {dest} ({dest.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".osm-cache")
