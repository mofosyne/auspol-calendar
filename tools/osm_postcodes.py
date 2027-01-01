"""Write docs/postcodes.json and docs/places.json: roughly where each Australian postcode, suburb and town is,
for the poster's search box.

    python tools/osm_postcodes.py [saved answer.json]

One request to the public Overpass API for the centre and bounding box of every postcode area mapped in
OpenStreetMap (no outlines), and the named towns and suburbs. Run by hand, rarely. The result is
{"3056": [lat, lon, km, "Brunswick"]}: km is half the area's longer side, and the name is the city or town
in it, else the suburb nearest its centre ("" if none is mapped there). places.json is
{"VIC": [["Brunswick", lat, lon], ...]}; a name used twice in a state has its postcode as a fourth item. It is approximate: fine for centring a poster, not for saying who lives where.

Data: © OpenStreetMap contributors, Open Database Licence (https://www.openstreetmap.org/copyright)."""
import json
import math
import re
import sys
from bisect import bisect_left, bisect_right
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parent.parent / "docs" / "postcodes.json"
API = "https://overpass-api.de/api/interpreter"
UA = "auspol-calendar/1.0 (one-off postcode centres; https://github.com/mofosyne/auspol-calendar)"
QUERY = ('[out:json][timeout:120];rel["boundary"="postal_code"](-44,112,-10,154);out tags bb;'
         'node["place"~"^(city|town|suburb|village|hamlet|locality)$"]["name"](-44,112,-10,154);out;')


RANK = {"city": 0, "town": 1, "suburb": 2, "village": 2, "hamlet": 3, "locality": 4}


def table(elements):
    found = {}
    spots = sorted((e["lat"], e["lon"], RANK[e["tags"]["place"]], e["tags"]["name"]) for e in elements if e["type"] == "node")
    lats = [s[0] for s in spots]
    for e in elements:
        tags, b = e.get("tags", {}), e.get("bounds")
        code = tags.get("postal_code") or tags.get("ref") or tags.get("name") or ""
        if not b or not re.fullmatch(r"\d{4}", code):
            continue
        lat, lon = (b["minlat"] + b["maxlat"]) / 2, (b["minlon"] + b["maxlon"]) / 2
        high = (b["maxlat"] - b["minlat"]) * 111.2
        wide = (b["maxlon"] - b["minlon"]) * 111.2 * math.cos(math.radians(lat))
        inside = [s for s in spots[bisect_left(lats, b["minlat"]):bisect_right(lats, b["maxlat"])] if b["minlon"] <= s[1] <= b["maxlon"]]
        best = min(inside, key=lambda s: (s[2], (s[0] - lat) ** 2 + ((s[1] - lon) * math.cos(math.radians(lat))) ** 2), default=None)
        found[code] = [round(lat, 3), round(lon, 3), math.ceil(max(high, wide) / 2), best[3] if best else ""]
    return dict(sorted(found.items()))


def state_of(code):
    n = int(code)
    if 200 <= n < 300 or 2600 <= n <= 2618 or 2900 <= n <= 2920:
        return "ACT"
    return {"0": "NT", "1": "NSW", "2": "NSW", "3": "VIC", "4": "QLD", "5": "SA", "6": "WA", "7": "TAS", "8": "VIC", "9": "QLD"}[code[0]]


def outlined():
    """(state, name, lat, lon) for the middle of every suburb on the poster's map, so that each can be clicked."""
    for path in sorted(OUT.parent.joinpath("suburbs").glob("*.json")):
        for s in json.loads(path.read_text(encoding="utf-8"))["suburbs"]:
            points = [p for poly in s["p"] for ring in poly for p in ring]
            lons, lats = [p[0] for p in points], [p[1] for p in points]
            yield path.stem.upper(), s["n"], (min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2


def places(elements, outlines=()):
    """Suburbs, towns and villages by state, then any outlined suburb not among them. The state comes from the
    smallest postcode area round each one, or from the outline's own file."""
    boxes = []
    for e in elements:
        b, code = e.get("bounds"), e.get("tags", {}).get("postal_code", "")
        if b and re.fullmatch(r"\d{4}", code):
            boxes.append(((b["maxlat"] - b["minlat"]) * (b["maxlon"] - b["minlon"]), b, code))
    boxes.sort(key=lambda x: x[0])

    def code_at(lat, lon):
        return next((c for _, b, c in boxes if b["minlat"] <= lat <= b["maxlat"] and b["minlon"] <= lon <= b["maxlon"]), None)

    found, spelling = {}, {}

    def named(state, name):  # "MacGregor" and "Macgregor" are one name, spelt as it was first seen
        key = state, " ".join(re.findall("[a-z0-9]+", name.lower()))
        return found.setdefault((state, spelling.setdefault(key, name)), {})

    for e in sorted((e for e in elements if e["type"] == "node"), key=lambda e: RANK[e["tags"]["place"]]):
        if RANK[e["tags"]["place"]] > 2:
            continue
        lat, lon, name = e["lat"], e["lon"], e["tags"]["name"]
        code = code_at(lat, lon)
        same = named(state_of(code), name) if code else {}
        if code and not any(abs(lat - a) < .05 and abs(lon - o) < .05 for a, o in same.values()):  # a town mapped as a suburb too
            same.setdefault(code, (lat, lon))
    for state, name, lat, lon in outlines:
        same = named(state, name)
        if not any(abs(lat - a) < .1 and abs(lon - o) < .1 for a, o in same.values()):
            same.setdefault(code_at(lat, lon) or "", (lat, lon))
    out = {}
    for (state, name), same in sorted(found.items()):
        for code, (lat, lon) in same.items():
            out.setdefault(state, []).append([name, round(lat, 3), round(lon, 3)] + ([code] if len(same) > 1 else []))
    return out


if __name__ == "__main__":
    if len(sys.argv) > 1:
        elements = json.loads(Path(sys.argv[1]).read_text())["elements"]
    else:
        answer = requests.post(API, data={"data": QUERY}, headers={"User-Agent": UA}, timeout=150)
        answer.raise_for_status()
        elements = answer.json()["elements"]
    codes = table(elements)
    if len(codes) < 2000:
        raise SystemExit(f"only {len(codes)} postcodes came back: not writing")
    OUT.write_text(json.dumps(codes, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")
    spots = places(elements, outlined())
    PLACES = OUT.with_name("places.json")
    PLACES.write_text(json.dumps(spots, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(codes)} postcodes, {OUT.stat().st_size // 1024} KB; {sum(map(len, spots.values()))} places, {PLACES.stat().st_size // 1024} KB")
