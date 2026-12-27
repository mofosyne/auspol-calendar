"""parties.rec and orgs.rec: every party and advocacy group listed on the page.

Both go into PARTIES (one id space), each with a lean (left, right or unplaced)
and a kind: "party" or "org". Advocacy groups also have a topic, used as a tag.
"""
from pathlib import Path

import recfile

ROOT = Path(__file__).parent

# Rough groupings for filtering, not verdicts. DEFAULT_LEANS show on the page and go in
# events.ics; every other lean sits behind a toggle and gets its own events-<lean>.ics.
LEANS = {"left": "Left-leaning", "right": "Right-leaning", "unplaced": "Unplaced"}
DEFAULT_LEANS = {"left", "unplaced"}

PARTIES = {}
for _file, _kind in (("parties.rec", "party"), ("orgs.rec", "org")):
    for row in recfile.read(ROOT / _file):  # checked against the header: unique ids, known leans
        if row["id"] in PARTIES:
            raise ValueError(f"{_file}: id {row['id']!r} is used twice")
        PARTIES[row["id"]] = {"topic": "", "bucket": "", "registered": "", **row, "kind": _kind}

for _party in PARTIES.values():
    if _party["lean"] not in LEANS:
        raise ValueError(f"parties.rec: unknown lean {_party['lean']!r} for {_party['id']}")


def logo(party_id):
    """Logo path relative to docs/, or '' if there isn't one. A state branch ("labor-nsw") shares
    its party's logo."""
    base = party_id.rsplit("-", 1)[0] if party_id.rsplit("-", 1)[-1] in {"act", "nsw", "nt", "qld", "sa", "tas", "wa"} else party_id
    for name in (party_id, base):
        for ext in ("png", "jpg", "svg", "webp"):
            if (ROOT / "docs" / "logos" / f"{name}.{ext}").exists():
                return f"logos/{name}.{ext}"
    return ""
