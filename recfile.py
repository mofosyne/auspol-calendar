"""Read and write GNU recutils "recfiles": plain text, one `Field: value` per line, a blank line
between records, and a `%rec:` header that declares the schema. The format is described at
https://www.gnu.org/software/recutils/manual/ and the `recutils` tools (recsel, recfix) work on
these files, but nothing here needs them installed.

Only the part of the format this project uses is supported:
  %rec: Name         the record type
  %key: field        a field that must be present and unique
  %mandatory: a b    fields that must be present
  %allowed: a b      the only fields a record may have (anything else is a typo)
  %type: f enum A B  a field limited to listed words (enum is the only type checked)
  # comment          ignored
  + continuation     a value that runs over several lines
Empty fields are left out when writing, and read back as "".
"""
from pathlib import Path


class RecError(ValueError):
    pass


def _split_fields(line):
    name, _, value = line.partition(":")
    return name.strip(), value[1:] if value.startswith(" ") else value


def parse(text, path="<text>"):
    """Return (schema, records). schema = {"rec", "key", "mandatory", "allowed", "enum"}."""
    schema = {"rec": "", "key": "", "mandatory": [], "allowed": [], "enum": {}}
    records, current, in_header = [], None, True
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith("#"):
            continue
        if not line.strip():
            if current:
                records.append(current)
            current, in_header = None, False
            continue
        if line.startswith("+"):
            if not current:
                raise RecError(f"{path}:{number}: a '+' line must continue a field")
            name, value = current["_last"], line[2:] if line.startswith("+ ") else line[1:]
            current[name] += "\n" + value
            continue
        name, value = _split_fields(line)
        if not name:
            raise RecError(f"{path}:{number}: expected 'Field: value', got {line!r}")
        if name.startswith("%") and in_header:
            if name == "%rec":
                schema["rec"] = value
            elif name == "%key":
                schema["key"] = value.strip()
            elif name in ("%mandatory", "%allowed"):
                schema[name[1:]] += value.split()
            elif name == "%type":
                field, kind, *words = value.split()
                if kind == "enum":
                    schema["enum"][field] = set(words)
            continue
        if current is None:
            current = {"_last": name}
        if name in current and name != "_last":
            raise RecError(f"{path}:{number}: field {name!r} appears twice in one record")
        current[name], current["_last"] = value, name
    if current:
        records.append(current)
    for record in records:
        record.pop("_last", None)
    return schema, records


def validate(schema, records, path="<text>"):
    seen = set()
    for i, record in enumerate(records, 1):
        where = f"{path}: record {i}" + (f" ({record.get(schema['key'])})" if schema["key"] else "")
        for field in schema["mandatory"]:
            if not record.get(field):
                raise RecError(f"{where}: {field} is required")
        if schema["allowed"]:
            for field in record:
                if field not in schema["allowed"]:
                    raise RecError(f"{where}: {field} is not an allowed field")
        for field, words in schema["enum"].items():
            if record.get(field, "") and record[field] not in words:
                raise RecError(f"{where}: {field} must be one of {', '.join(sorted(words))}, not {record[field]!r}")
        if schema["key"]:
            key = record.get(schema["key"], "")
            if not key:
                raise RecError(f"{where}: {schema['key']} is required")
            if key in seen:
                raise RecError(f"{where}: {schema['key']} {key!r} is used twice")
            seen.add(key)


def read(path, fields=None):
    """Records as dicts, each with every field of the file's header (or of `fields`) and "" where left out."""
    path = Path(path)
    if not path.exists():
        return []
    schema, records = parse(path.read_text(encoding="utf-8"), path.name)
    validate(schema, records, path.name)
    fields = fields or schema["allowed"]
    return [{f: r.get(f, "") for f in fields} for r in records] if fields else records


def header(rec, fields, key="", mandatory=(), enum=None):
    lines = [f"%rec: {rec}"]
    if key:
        lines.append(f"%key: {key}")
    if mandatory:
        lines.append(f"%mandatory: {' '.join(mandatory)}")
    lines.append(f"%allowed: {' '.join(fields)}")
    for field, words in (enum or {}).items():
        lines.append(f"%type: {field} enum {' '.join(words)}")
    return "\n".join(lines)


def dumps(head, rows, fields):
    """`head` is the %rec block from header(); `rows` are dicts; `fields` fixes the field order."""
    blocks = [head]
    for row in rows:
        lines = []
        for field in fields:
            value = str(row.get(field, "") or "")
            if value:
                first, *more = value.split("\n")
                lines.append(f"{field}: {first}")
                lines += [f"+ {line}" for line in more]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + "\n"


def write(path, head, rows, fields):
    Path(path).write_text(dumps(head, rows, fields), encoding="utf-8")
