"""Object settings for simulated grasps. Run python -m engine.objects [NAME].

The library is the folder objects/, one file per thing. Besides it there are the things people give themselves: in a
job file, as the lines under `object: NAME`, or saved from the page (own() checks both, the same way). Of each number
such a thing says where it is from, in one of three words: measured, published, guessed. A measured or published
number has to name its source. A low and a high end may stand beside it, or not: one reading has no range."""
import argparse
import datetime
import json
import os
import re
from math import isfinite
from pathlib import Path
import tomllib

_FOLDER = Path(__file__).with_name("objects")
_LABELS = {"size": "Grasp width (mm)", "mass": "Weight (g)", "grip": "Rubber friction"}
_SIDES = {"depth": "Depth (mm)", "height": "Height (mm)"}      # there when somebody has given them: then the object is a thing, not a width
_KINDS = {"published", "maker's sheet", "from the material", "guess", "measured"}
_SHAPES = {"box": 0, "cylinder": 1}
# The three words the page shows beside a number. A maker's sheet is published; a figure taken from the material is a guess about this item.
BASIS = {"measured": "measured", "published": "published", "maker's sheet": "published", "from the material": "guessed", "guess": "guessed", "guessed": "guessed"}
WORDS = ("measured", "published", "guessed")       # what somebody says of a number of their own
UNITS = dict(size="mm", depth="mm", height="mm", mass="g", grip="")
CALLED = dict(size="width", depth="depth", height="height", mass="weight", grip="friction")
ALSO = dict(width="size", diameter="size", weight="mass", friction="grip")      # other words a file may use for a line
# Things saved from the page live beside the runs, one file each; a deleted one goes to a folder next to them, like runs.
OWN = Path(os.environ.get("ENGINE_RUNS", Path(__file__).resolve().parents[1] / "runs")) / "objects"
NUMBER = r"[-+]?\d+(?:\.\d+)?"


def names():
    """Names a job can use, one per editable file."""
    return sorted(p.stem for p in _FOLDER.glob("*.toml"))


def get(name):
    """Return fresh settings and their sources. Unknown names raise KeyError."""
    if name not in names():
        raise KeyError(name)
    return thing(name)["fields"]


def thing(name):
    """The object whole: dict(key, name, shape, fields). shape is 0 for a box, 1 for a cylinder, None if nobody has said.
    fields has size, mass and grip, and depth and height where they are given."""
    if name not in names():
        raise KeyError(name)
    with (_FOLDER / f"{name}.toml").open("rb") as f:
        row = tomllib.load(f)
    called, shape = row.pop("name", name.replace("_", " ").capitalize()), row.pop("shape", None)
    if shape is not None and shape not in _SHAPES:
        raise ValueError(f"{name}: shape is box or cylinder")
    if not _LABELS.keys() <= row.keys() or not row.keys() <= _LABELS.keys() | _SIDES.keys():
        raise ValueError(f"{name} needs size, mass and grip, and may have depth and height")
    if shape == "cylinder" and "depth" in row:
        raise ValueError(f"{name}: a cylinder has a diameter (size) and a height, no depth")
    for key, field in row.items():
        if not isinstance(field, dict):
            raise ValueError(f"{name} needs a section for {key}")
        low, value, high = (field.get(k) for k in ("low", "value", "high"))
        if not all(type(v) in (int, float) and isfinite(v) for v in (low, value, high)):
            raise ValueError(f"{name} needs numbers for {key}, low and high")
        if not 0 < low <= value <= high:
            raise ValueError(f"{name} needs a positive {key} range containing the value")
        if not all(isinstance(field.get(k), str) and field[k].strip() for k in ("source", "sure", "kind")):
            raise ValueError(f"{name} needs a source, confidence and source type for {key}")
        measured = field["kind"] == "measured"
        if field["kind"] not in _KINDS or field.get("measured") is not measured:
            raise ValueError(f"Check the source type and measured flag for {name} {key}")
    return dict(key=name, name=called, shape=_SHAPES.get(shape), fields=row)


def find(word):
    """The library's key for what a job file writes after `object:`: the key itself (stepper_17) or the name people
    use (Stepper, 42 mm), in any case. None if the library has no such thing."""
    if word in names():
        return word
    low = " ".join(word.lower().split())
    return next((key for key in names() if thing(key)["name"].lower() == low), None)


def _amount(key, v):
    return f"{v:g} {UNITS[key]}".strip()


def own(name, shape, fields, scan=None):
    """Somebody's own object, checked: (thing, errors). thing is what thing() gives for a library object, with yours=True;
    errors is {field: sentence}, the field being name, shape or one of size, depth, height, mass, grip, and thing is None
    if there are any. fields: {size: dict(value, low, high, basis, source), ...}; low, high and source may be missing or
    empty. Refused: a low end above the value or a high end below it, a number without one of the three words, a
    measured or published number without its source.
    scan: the key of a scanned shape (engine/scans.py), if the thing is one. It is then written as a
    box, the box around it, and carries scan=key; the check before a run answers differently for it."""
    errors, out = {}, {}
    if scan not in (None, ""):
        if not isinstance(scan, str) or not re.fullmatch(r"[a-z0-9_]{1,40}", scan):
            errors["scan"] = "A scan is named by its key: small letters, digits and _, 40 at most."
        elif shape != "box":
            errors["shape"] = "A scanned shape is written as a box, the box around it."
    name = " ".join(name.split()) if isinstance(name, str) else ""
    if not 0 < len(name) <= 40 or not name.isprintable():
        errors["name"] = "Give it a name of 1 to 40 letters, on one line."
    if shape not in _SHAPES:
        errors["shape"] = "Say whether it is a box or a cylinder."
    fields = fields if isinstance(fields, dict) else {}
    for key in fields.keys() - UNITS.keys():
        errors[str(key)] = f"An object has no number called {key}. It has: " + ", ".join(UNITS) + "."
    for key in UNITS:
        f = fields.get(key)
        if f is None or f == {} or isinstance(f, dict) and f.get("value") in (None, ""):
            if key != "depth" or shape == "box":     # a thing of one's own is given whole; a cylinder has no depth
                errors[key] = f"Give its {CALLED[key]}."
            continue
        if not isinstance(f, dict):
            errors[key] = f"Give the {CALLED[key]} as a number, where it is from and its source."
            continue
        number = lambda v: type(v) in (int, float) and isfinite(v)
        value, low, high = f.get("value"), f.get("low"), f.get("high")
        low, high = (None if v in ("", None) else v for v in (low, high))
        basis, source = f.get("basis"), " ".join(str(f.get("source") or "").split())
        if not number(value) or value <= 0:
            errors[key] = f"The {CALLED[key]} has to be a number above 0."
        elif low is not None and (not number(low) or low <= 0) or high is not None and not number(high):
            errors[key] = f"The low and the high end of the {CALLED[key]} are numbers above 0, or left empty."
        elif low is not None and low > value:
            errors[key] = f"The low end, {_amount(key, low)}, is above the value, {_amount(key, value)}."
        elif high is not None and high < value:
            errors[key] = f"The high end, {_amount(key, high)}, is below the value, {_amount(key, value)}."
        elif basis not in WORDS:
            errors[key] = f"Say where the {CALLED[key]} is from: measured, published or guessed."
        elif basis != "guessed" and not source:
            errors[key] = (f"A measured {CALLED[key]} has to say who measured it, with what or when." if basis == "measured"
                           else f"A published {CALLED[key]} has to say where it is published.")
        elif key == "depth" and shape == "cylinder":
            errors[key] = "A cylinder has a diameter (size) and a height, no depth."
        else:
            # ranged: whether somebody gave an end at all. Without one the value stands for both, and nothing is varied.
            out[key] = dict(value=value, low=value if low is None else low, high=value if high is None else high, ranged=low is not None or high is not None,
                            kind=basis, measured=basis == "measured", source=source)
    if errors:
        return None, errors
    return dict(key=None, name=name, shape=_SHAPES[shape], fields=out, yours=True, **(dict(scan=scan) if scan else {})), {}


def read_line(key, text):
    """One line under `object:` in a job file, `38 mm, 36 to 40, measured, calipers on the bench`, as own() wants it:
    dict(value, low, high, basis, source). A string instead if the line can't be read: what is wrong with it."""
    parts = [p.strip() for p in text.split(",")]
    m = re.fullmatch(rf"({NUMBER})\s*(.*)", parts[0])
    if not m:
        return f"The {CALLED[key]} starts with a number, like `{key}: {dict(mass='210 g', grip='0.5').get(key, '38 mm')}, measured, where it is from`."
    if m[2] and m[2] != UNITS[key]:
        return f"The {CALLED[key]} is given in {UNITS[key]}, not in {m[2]}." if UNITS[key] else f"Friction has no unit: write `{key}: {m[1]}`."
    out, rest = dict(value=float(m[1])), parts[1:]
    if rest and (r := re.fullmatch(rf"({NUMBER})\s*(?:to|-|–)\s*({NUMBER})\s*(\S*)", rest[0])) and r[3] in ("", UNITS[key]):
        out["low"], out["high"], rest = float(r[1]), float(r[2]), rest[1:]
    out["basis"] = rest[0].lower() if rest else None
    out["source"] = ", ".join(rest[1:])
    return out


def lines(whole):
    """The lines of a job file for somebody's own object: the name, then each number with its ends, its word and its source."""
    out = [f"object: {whole['name']}", f"  shape: {'cylinder' if whole['shape'] else 'box'}"] + ([f"  scan: {whole['scan']}"] if whole.get("scan") else [])
    for key in UNITS:
        if f := whole["fields"].get(key):
            ends = f", {f['low']:g} to {f['high']:g}" if f.get("ranged", True) else ""
            out.append(f"  {key}: {_amount(key, f['value'])}{ends}, {BASIS[f['kind']]}" + (f", {f['source']}" if f["source"] else ""))
    return out


def saved(deleted=False):
    """The things saved from the page, oldest first: each as own() gives it, with its key and the day it was saved."""
    folder = OWN / "deleted" if deleted else OWN
    found = [json.loads(p.read_text()) for p in folder.glob("*.json")] if folder.is_dir() else []
    return sorted(found, key=lambda t: (t["saved"], t["key"]))


def save(name, shape, fields, scan=None):
    """Keep somebody's own object: (thing, errors) as own() gives them. A name the library or another saved thing has
    is refused, so a saved thing never changes: runs that name it keep meaning the same numbers."""
    whole, errors = own(name, shape, fields, scan)
    return keep(whole) if whole else (None, errors)


def keep(whole):
    """Save a thing own() has checked: (thing, errors). Also for one read from a job file, so it stands in the list."""
    low, errors = whole["name"].lower(), {}
    if find(whole["name"]):
        errors["name"] = f"The library already has a thing called {thing(find(whole['name']))['name']}. Pick another name."
    elif same := next((t for t in saved() if t["name"].lower() == low), None):
        errors["name"] = f"There is a saved thing called {same['name']} already. A saved thing is not changed: pick another name."
    if errors:
        return None, errors
    whole = dict(whole)
    now = datetime.datetime.now(datetime.timezone.utc)
    slug = re.sub(r"[^a-z0-9]+", "-", whole["name"].lower()).strip("-") or "thing"
    whole["key"], whole["saved"] = f"own-{slug}-{now:%y%m%d%H%M%S}", f"{now:%Y-%m-%d}"
    OWN.mkdir(parents=True, exist_ok=True)
    (OWN / f"{whole['key']}.json").write_text(json.dumps(whole, indent=1))
    return whole, {}


def move(ids, back=False):
    """Deleted things go to a folder next to the others, so they can be brought back, as runs and batches do. Returns
    the keys that moved. One whose name has been taken again in the meantime stays where it is."""
    bin = OWN / "deleted"
    here, there = (bin, OWN) if back else (OWN, bin)
    there.mkdir(parents=True, exist_ok=True)
    gone = []
    for key in dict.fromkeys(i for i in ids if isinstance(i, str) and re.fullmatch(r"own-[a-z0-9-]{1,80}", i)):
        file = here / f"{key}.json"
        if not file.exists():
            continue
        if back and (name := json.loads(file.read_text())["name"]) and (find(name) or any(t["name"].lower() == name.lower() for t in saved())):
            raise ValueError(f"There is a thing called {name} again. Delete that one first, or leave this one deleted.")
        os.replace(file, there / file.name)
        gone.append(key)
    return gone


def _number(field):
    return f"{field['value']:g}" + ("*" if field["measured"] else "")


def _detail(name):
    print(f"{name} — simulation settings")
    whole = thing(name)
    print(f"{whole['name']}: " + ({0: "a box", 1: "a cylinder"}.get(whole["shape"], "shape not given")) + ("" if _SIDES.keys() & whole["fields"].keys() else ", depth and height not given"))
    for key, field in whole["fields"].items():
        print(f"\n{(_LABELS | _SIDES)[key]}  {_number(field)}  (range {field['low']:g} to {field['high']:g})")
        print(f"  {field['kind']} · {field['sure']} confidence")
        print(f"  {field['source']}")


def _table():
    rows = {name: get(name) for name in names()}
    width = max(map(len, ["Object", *rows]))
    print(f"{'Object':<{width}}" + "".join(f"  {label:<21}" for label in _LABELS.values()).rstrip())
    for name, row in rows.items():
        cells = [f"{_number(row[k]):>5} {row[k]['kind']:<15}" for k in _LABELS]
        print(f"{name:<{width}}  " + "  ".join(cells).rstrip())
    count = sum(row[k]["measured"] for row in rows.values() for k in _LABELS)
    print(f"\n{count} of {len(rows) * len(_LABELS)} simulation inputs measured directly (*).")
    print(f"{sum(bool(_SIDES.keys() & row.keys()) for row in rows.values())} of {len(rows)} have a depth or height as well.")
    print("Run python -m engine.objects NAME for ranges and sources.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", metavar="NAME", nargs="?", choices=names())
    args = parser.parse_args()
    try:
        if args.name:
            _detail(args.name)
        else:
            _table()
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
