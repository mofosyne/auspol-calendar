"""parties.csv: every party listed on the page, with its lean (left, right or unplaced)."""
import csv
from pathlib import Path

ROOT = Path(__file__).parent

# Rough groupings for filtering, not verdicts. DEFAULT_LEANS show on the page and go in
# events.ics; every other lean sits behind a toggle and gets its own events-<lean>.ics.
LEANS = {"left": "Left-leaning", "right": "Right-leaning", "unplaced": "Unplaced"}
DEFAULT_LEANS = {"left", "unplaced"}

with open(ROOT / "parties.csv", newline="", encoding="utf-8") as f:
    PARTIES = {row["id"]: row for row in csv.DictReader(f)}

for _party in PARTIES.values():
    if _party["lean"] not in LEANS:
        raise ValueError(f"parties.csv: unknown lean {_party['lean']!r} for {_party['id']}")


def logo(party_id):
    """Logo path relative to docs/, or '' if there isn't one."""
    for ext in ("png", "jpg", "svg"):
        if (ROOT / "docs" / "logos" / f"{party_id}.{ext}").exists():
            return f"logos/{party_id}.{ext}"
    return ""
