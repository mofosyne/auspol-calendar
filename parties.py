"""parties.csv and orgs.csv: every party and advocacy group listed on the page.

Both go into PARTIES (one id space), each with a lean (left, right or unplaced)
and a kind: "party" or "org". Advocacy groups also have a topic, used as a tag.
"""
import csv
from pathlib import Path

ROOT = Path(__file__).parent

# Rough groupings for filtering, not verdicts. DEFAULT_LEANS show on the page and go in
# events.ics; every other lean sits behind a toggle and gets its own events-<lean>.ics.
LEANS = {"left": "Left-leaning", "right": "Right-leaning", "unplaced": "Unplaced"}
DEFAULT_LEANS = {"left", "unplaced"}

PARTIES = {}
for _file, _kind in (("parties.csv", "party"), ("orgs.csv", "org")):
    with open(ROOT / _file, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["id"] in PARTIES:
                raise ValueError(f"{_file}: id {row['id']!r} is used twice")
            PARTIES[row["id"]] = {"topic": "", "registered": "", **row, "kind": _kind}

for _party in PARTIES.values():
    if _party["lean"] not in LEANS:
        raise ValueError(f"parties.csv: unknown lean {_party['lean']!r} for {_party['id']}")


def logo(party_id):
    """Logo path relative to docs/, or '' if there isn't one."""
    for ext in ("png", "jpg", "svg", "webp"):
        if (ROOT / "docs" / "logos" / f"{party_id}.{ext}").exists():
            return f"logos/{party_id}.{ext}"
    return ""
