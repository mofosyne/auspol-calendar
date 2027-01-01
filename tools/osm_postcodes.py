"""Write docs/postcodes.json: roughly where each Australian postcode is, for the poster's postcode box.

    python tools/osm_postcodes.py

One request to the public Overpass API for the centre and bounding box of every postcode area mapped in
OpenStreetMap (no outlines). Run by hand, rarely. The result is {"3056": [lat, lon, km]}, where km is half
the area's longer side. It is approximate: fine for centring a poster, not for saying who lives where.

Data: © OpenStreetMap contributors, Open Database Licence (https://www.openstreetmap.org/copyright)."""
import json
import math
import re
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parent.parent / "docs" / "postcodes.json"
API = "https://overpass-api.de/api/interpreter"
UA = "auspol-calendar/1.0 (one-off postcode centres; https://github.com/mofosyne/auspol-calendar)"
QUERY = '[out:json][timeout:120];rel["boundary"="postal_code"](-44,112,-10,154);out tags bb;'


def table(elements):
    found = {}
    for e in elements:
        tags, b = e.get("tags", {}), e.get("bounds")
        code = tags.get("postal_code") or tags.get("ref") or tags.get("name") or ""
        if not b or not re.fullmatch(r"\d{4}", code):
            continue
        lat, lon = (b["minlat"] + b["maxlat"]) / 2, (b["minlon"] + b["maxlon"]) / 2
        high = (b["maxlat"] - b["minlat"]) * 111.2
        wide = (b["maxlon"] - b["minlon"]) * 111.2 * math.cos(math.radians(lat))
        found[code] = [round(lat, 3), round(lon, 3), math.ceil(max(high, wide) / 2)]
    return dict(sorted(found.items()))


if __name__ == "__main__":
    answer = requests.post(API, data={"data": QUERY}, headers={"User-Agent": UA}, timeout=150)
    answer.raise_for_status()
    codes = table(answer.json()["elements"])
    if len(codes) < 2000:
        raise SystemExit(f"only {len(codes)} postcodes came back: not writing")
    OUT.write_text(json.dumps(codes, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(codes)} postcodes, {OUT.stat().st_size // 1024} KB")
