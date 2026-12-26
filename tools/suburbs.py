"""Turn the ABS Suburbs and Localities shapefile into small per-state files for the poster map.

Run once (and again when the ABS publishes new boundaries); the weekly update never runs it:

    python -m venv /tmp/geo && /tmp/geo/bin/pip install pyshp shapely
    /tmp/geo/bin/python tools/suburbs.py path/to/SAL_2021_AUST_GDA2020.shp      (or the .zip)

Writes docs/suburbs/<state>.json, e.g. docs/suburbs/vic.json:

    {"state": "VIC", "suburbs": [{"n": "Fitzroy", "k": "fitzroy, vic", "p": [[[lon, lat], ...ring...], ...polygons...]}]}

`k` is the key used for places in events (lower case name, comma, state), so the poster can match a
suburb to its events. Shapes are simplified to about 60 m and rounded to 4 decimal places (about 11 m),
which is plenty for a poster map and keeps a state to a few MB.

Boundaries: Australian Bureau of Statistics, Suburbs and Localities (ASGS Edition 3, 2021), licensed
CC BY 4.0. Coordinates are GDA2020, which differs from the WGS84 used by maps by under two metres."""
import json
import sys
import zipfile
from pathlib import Path

import shapefile  # pyshp
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parent.parent
STATES = {"1": "NSW", "2": "VIC", "3": "QLD", "4": "SA", "5": "WA", "6": "TAS", "7": "NT", "8": "ACT"}
TOLERANCE = 0.0006   # degrees, about 60 m
SKIP = ("Unincorporated", "No usual address", "Migratory", "Offshore")  # areas that are not places people go to


def field(record, *names):
    for n in names:
        if n in record:
            return record[n]
    return ""


def polygons(geom):
    """A (multi)polygon as [[ring, ring...], ...]: each polygon an outer ring then holes, rings as [lon, lat]."""
    parts = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
    out = []
    for poly in parts:
        if poly.is_empty or poly.geom_type != "Polygon":
            continue
        rings = [[[round(x, 4), round(y, 4)] for x, y in ring.coords] for ring in [poly.exterior, *poly.interiors]]
        out.append([r for r in rings if len(r) >= 4])
    return [p for p in out if p]


def convert(source, out_dir):
    source = Path(source)
    if source.suffix == ".zip":
        work = out_dir.parent / ".suburbs-unzipped"
        with zipfile.ZipFile(source) as z:
            z.extractall(work)
        found = list(work.rglob("*.shp"))
        if not found:
            raise SystemExit("no .shp file inside the zip")
        source = found[0]
    reader = shapefile.Reader(str(source))
    names = [f[0] for f in reader.fields[1:]]
    by_state = {}
    for sr in reader.iterShapeRecords():
        rec = dict(zip(names, sr.record))
        name = str(field(rec, "SAL_NAME21", "SAL_NAME_2021", "SAL_NAME")).strip()
        code = str(field(rec, "STE_CODE21", "STE_CODE_2021", "STE_CODE")).strip()
        state = STATES.get(code[:1])
        if not name or not state or name.startswith(SKIP) or not sr.shape.points:
            continue
        geom = shape(sr.shape.__geo_interface__).simplify(TOLERANCE, preserve_topology=True)
        name = name.split(" (")[0]  # "Richmond (Vic.)" -> "Richmond"
        polys = polygons(geom)
        if polys:
            by_state.setdefault(state, []).append({"n": name, "k": f"{' '.join(name.lower().split())}, {state.lower()}", "p": polys})
    out_dir.mkdir(parents=True, exist_ok=True)
    for state, rows in by_state.items():
        rows.sort(key=lambda r: r["k"])
        path = out_dir / f"{state.lower()}.json"
        path.write_text(json.dumps({"state": state, "suburbs": rows}, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
        print(f"{state}: {len(rows)} suburbs, {path.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    convert(sys.argv[1], ROOT / "docs" / "suburbs")
