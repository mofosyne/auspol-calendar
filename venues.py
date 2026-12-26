"""Venue names for events: only ones that are safe to print.

Two ways a venue name gets in, and nothing else:
  1. known_venue(): the location text matches a well-known public venue in venues.rec (a town hall, a library,
     Trades Hall...). Used for every source, since the venue is public whatever the group says.
  2. public_venue(): the venue part of a LOCATION a group put in its own public iCal feed. It is cut down to the
     venue's name: no street address, unit, postcode or meeting link, and nothing that reads as a home.
Street addresses are never kept (PHILOSOPHY.md): some events are at people's homes."""
import re
from functools import cache
from pathlib import Path

import recfile

STATE_CODE = r"\b(?:ACT|NSW|NT|QLD|SA|TAS|VIC|WA)\b"
STREET = (r"\b(?:St|Street|Rd|Road|Ave|Avenue|Dr|Drive|Pde|Parade|Hwy|Highway|Lane|Ln|Cres|Crescent|Court|Ct|Pl|Place|"
          r"Way|Tce|Terrace|Blvd|Boulevard|Close|Cl|Grove|Gr|Esplanade|Esp|Square|Sq)\.?$")
NOT_A_VENUE = re.compile(r"^(?:\d|level\b|suite\b|unit\b|floor\b|shop\b|po box\b|australia$|online$|zoom\b|teams\b|google meet\b|tbc$|tba$)"
                         r"|https?:|www\.|@|\bzoom\b|\bmeet\.|\bjitsi\b", re.I)
HOME = re.compile(r"\b(?:home|residence|my place|our place|house)\b|'s (?:place|house|home|flat|unit)\b", re.I)


@cache
def _known():
    return [(r["name"], re.compile(r["pattern"], re.I)) for r in recfile.read(Path(__file__).parent / "venues.rec")]


def known_venue(*texts):
    """The name of a well-known public venue found in any of the texts, or ''."""
    for text in texts:
        for name, pattern in _known():
            found = pattern.search(text or "")
            if found:
                return name or " ".join(found[0].split())
    return ""


def public_venue(where, suburb=""):
    """The venue name from a published LOCATION like 'Trades Hall, 54 Victoria St, Carlton VIC 3053', or ''."""
    if not where or HOME.search(where):
        return ""
    for part in (p.strip() for p in where.split(",")):
        if (not part or len(part) > 60 or NOT_A_VENUE.search(part) or re.search(STREET, part, re.I)
                or re.search(STATE_CODE, part) or part.lower() == suburb.lower() or not re.search(r"[A-Za-z]{3}", part)):
            continue
        return part
    return ""
