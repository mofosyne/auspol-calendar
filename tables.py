"""The schema of every recfile in the project. The first block of each file is its header, written
from here; code reads the schema back from the file, so a hand edit is checked against it."""
import recfile

STATES = ["ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA"]
LEANS = ["left", "right", "unplaced"]
LEVELS = ["key", "regular", "groundwork"]
BUCKETS = ["tend", "learn", "decide", "push", "social"]  # see EDITORIAL.md
_PARTY = ["id", "name", "lean", "registered", "lean_basis", "website", "events_url", "empty_text",
          "checked", "about", "policies_url"]

# file name: (record type, fields in order, key, mandatory fields, {field: allowed words})
TABLES = {
    "events.rec": ("Event", ["uid", "source", "party", "lean", "title", "start", "end", "place", "venue", "state", "url",
                             "importance", "found_at", "first_seen", "last_seen"], "uid",
                   ["uid", "source", "party", "title", "start", "url"],
                   {"state": [*STATES, "online"], "importance": LEVELS, "lean": LEANS}),
    "manual.rec": ("Manual", ["party", "title", "start", "end", "place", "venue", "url", "state", "importance", "found_at"], "",
                   ["party", "title", "start", "url", "found_at"], {"state": [*STATES, "online"], "importance": LEVELS}),
    "parties.rec": ("Party", [*_PARTY, "wikipedia"], "id", ["id", "name", "lean"], {"lean": LEANS}),
    "orgs.rec": ("Org", [*_PARTY, "topic", "bucket", "wikipedia"], "id", ["id", "name", "lean"], {"lean": LEANS, "bucket": BUCKETS}),
    "tags.rec": ("Tag", ["tag", "group", "pattern"], "tag", ["tag", "group", "pattern"],
                {"group": ["activity", "topic", "kind"]}),
    "buckets.rec": ("Bucket", ["bucket", "pattern"], "", ["bucket", "pattern"], {"bucket": BUCKETS}),
    "importance.rec": ("Importance", ["level", "pattern"], "", ["level", "pattern"], {"level": LEVELS}),
    "dates.rec": ("Date", ["start", "end", "kind", "state", "label", "source", "about", "more"], "",
                  ["start", "kind", "label", "source"],
                  {"kind": ["holiday", "sitting", "election", "observance"], "state": STATES}),
    "status.rec": ("Status", ["source", "last_ok", "error"], "source", ["source"], {}),
    "watched.rec": ("Watched", ["party", "status"], "party", ["party", "status"], {}),
    "browser.rec": ("Browser", ["party", "result", "date"], "party", ["party", "result"],
                    {"result": ["works", "blocked", "error"]}),
    "venues.rec": ("Venue", ["name", "pattern"], "", ["pattern"], {}),  # a name (or blank: use the text matched) and a regex
    "localities.rec": ("Locality", ["place", "lat", "lon"], "place", ["place"], {}),
    "event_places.rec": ("EventPlace", ["uid", "place", "state", "found_at"], "uid", ["uid", "state", "found_at"],
                         {"state": [*STATES, "online"]}),  # no place: only the state is known
    "suburb_states.rec": ("SuburbState", ["place", "state"], "place", ["place"], {"state": STATES}),  # no state: not sure
}


def head(name):
    rec, fields, key, mandatory, enum = TABLES[name]
    return recfile.header(rec, fields, key=key, mandatory=mandatory, enum=enum)


def fields(name):
    return TABLES[name][1]


def write(path, rows):
    """Write `rows` (dicts) as the table called path.name, header and field order from TABLES."""
    recfile.write(path, head(path.name), rows, fields(path.name))
