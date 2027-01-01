"""Named values for settings: "an apple" for 182 g, "wood on wood" for friction 0.4, "cracks an egg" for 45 N.

    python -m engine.presets [task] [robot]      what the page would offer

The figures and where they come from are in presets.json. This file puts each on the setting's own steps, leaves out
what lies outside the setting's range or the gripper's range, and marks what the engine refuses for a robot with
everything else as usual (a part wider than its hand opens), so nobody is offered a value the engine turns down.
The page gets it with the catalogue, as catalog.named (see named())."""
import functools
import json
import math
from pathlib import Path

RAW = json.loads((Path(__file__).parent / "presets.json").read_text())
LONGEST = 18        # letters in a label: it has to fit a small button
MOST = 6            # named values for one setting
PLAIN = ("shape", "look", "knock_push", "fill", "need", "count", "crumbs")       # a choice of two, or a count: nothing to picture


def _snap(exact, low, high, step):
    """The nearest value on the setting's steps, halves upward."""
    n = math.floor((exact - low) / step + 0.5 + 1e-9)
    return round(min(high, low + n * step), 6)


def _entries(rows, low, high, step, unit, usual):
    """value is the looked-up figure itself (an apple is 182 g, not 180): the engine takes any number inside the range.
    on_step is the nearest value on the setting's steps, for a slider that only stops there."""
    out = []
    for row in rows:
        value = round(row["exact"], 3)
        if not low <= value <= high or any(o["value"] == value for o in out):      # outside the range, or named twice
            continue
        entry = dict(label=row["label"], value=value, on_step=_snap(value, low, high, step), unit=unit, source=row["source"], ours=bool(row.get("ours")), usual=value == usual)
        if "range" in row:
            entry["range"] = row["range"]
        out.append(entry)
    out.sort(key=lambda e: e["value"])
    while len(out) > MOST:      # too many to choose from: of the two that lie closest together one goes, never the usual value
        gap = lambda i: abs(out[i + 1]["value"] - out[i]["value"]) / max(abs(out[i + 1]["value"]), abs(out[i]["value"]), 1e-9)
        i = min(range(len(out) - 1), key=gap)
        out.pop(i if out[i + 1]["usual"] or (i + 2 < len(out) and (i == 0 or gap(i + 1) > gap(i - 1))) else i + 1)
    return out


def _rows(spec, low, usual, high):
    """What presets.json says for one setting, written out: a list's name, an entry, or "ends"."""
    rows = []
    for part in spec if isinstance(spec, list) else [spec]:
        if isinstance(part, str):
            rows += RAW["lists"][part]
        elif "ends" in part:
            why = "our choice: the lowest, the usual and the highest this setting takes"
            rows += [dict(label=label, exact=value, ours=True, source=why) for label, value in zip(part["ends"], (low, usual, high))]
        else:
            rows.append(part)
    return rows


def for_task(task):
    """{setting: [named values]} for one task: its own settings, and those every task has."""
    from .run import fields
    named = dict(RAW["common"], **RAW["settings"].get(task, {}))
    return {key: found for key, label, default, low, high, step, unit in fields(task)
            if key in named and (found := _entries(_rows(named[key], low, default, high), low, high, step, unit, default))}


def for_force(body):
    """Named grip forces for one robot: only where its gripper can be set, and only inside what its maker allows."""
    from .bodies import grip_force
    grip = grip_force(body)
    if not grip or "low" not in grip:
        return []
    ends = [dict(label="Gentlest setting", exact=grip["low"], source=grip["source"]), dict(label="Usual", exact=grip["now"], source=grip["source"]),
            dict(label="Strongest setting", exact=grip["high"], source=grip["source"])]
    # the gripper's own three first, so a named value that lands on one of them does not replace it
    return _entries(ends + RAW["force"], grip["low"], grip["high"], 0.5, "N", grip["now"])


SIDES = ("shape", "size", "depth", "height")     # a part: the page shows these together, so they are named together


def refused(body, task, settings):
    """Would the engine turn this job down before the first step, with everything else as usual? (A part that does not
    fit the hand, a weight outside the part: its own tests, asked through the check.)"""
    from . import check_job, job as jobfile
    from .run import fields
    job = jobfile.read(jobfile.write(dict(body=body, brain="watch", task=task, settings=settings)))
    s = {f[0]: f[2] for f in fields(task)} | job.settings
    return bool(check_job.weight_outside(job, s) or check_job.no_fit(job, s))


def parts(task):
    """Whole things for a task that has a part, each inside what the task takes for every side."""
    from .run import fields
    limits = {f[0]: f for f in fields(task)}
    if not all(k in limits for k in SIDES):
        return []
    inside = lambda values: all(limits[k][3] <= v <= limits[k][4] for k, v in values.items())
    return [dict(name=row["label"], values=row["values"], about=row["source"]) for row in RAW["parts"] if inside(row["values"])]


def objects_for(task):
    """The library's objects for one task, in the shape of a whole thing (see _objects), with not_for where the engine
    refuses one for a robot. They stand in named()[task]["part"] after the plain things: the page's picker sets all of a
    thing's values at one click, shows the word from basis beside each, and greys out what has a why_not."""
    from .run import BODIES, TASKS, fields, lacks
    limits = {f[0]: f for f in fields(task)}
    if not all(k in limits for k in SIDES):
        return []
    able = [b for b in BODIES if task not in lacks(b) and BODIES[b].get("hands", 1) >= TASKS[task].HANDS and not refused(b, task, {})]
    out = _objects(limits)
    for thing in out:
        if "why_not" not in thing and (no := [b for b in able if refused(b, task, thing["values"])]):
            thing["not_for"] = no
    return out


WORDS = dict(size=("wide", "sizes"), depth=("deep", "sizes"), height=("tall", "sizes"), mass=("heavy", "weight"), grip=("", "friction"))


def _objects(limits, things=None):
    """The library's objects as whole things: every value the task has for the part, each with where it comes from
    (measured, published, guessed) and its low and high end. One that does not fit the task comes along with the reason
    (why_not), not as a cube with its name and not dropped: the page greys it out.
    things: somebody's own saved objects instead (objects.saved()). Such an entry has yours=True and the day it was
    saved, and a number given as one reading has no pair under range."""
    from . import objects
    out = []
    for o in [objects.thing(key) for key in objects.names()] if things is None else things:
        key = o["key"]
        f = {k: o["fields"][k] for k in ("size", "depth", "height", "mass", "grip") if k in o["fields"] and k in limits}
        values = dict({} if o["shape"] is None else dict(shape=o["shape"]), **{k: v["value"] for k, v in f.items()})
        by = {}
        for k, v in f.items():
            by.setdefault(objects.BASIS[v["kind"]], [])
            if WORDS[k][1] not in by[objects.BASIS[v["kind"]]]:
                by[objects.BASIS[v["kind"]]].append(WORDS[k][1])
        if o.get("yours"):      # each number by its own name: somebody who measured the width and guessed the height should read that
            by = {}
            for k, v in f.items():
                by.setdefault(v["kind"], []).append(objects.CALLED[k])
        sizes = " × ".join(f"{f[k]['value']:g}" for k in ("size", "depth", "height") if k in f)
        about = (f"{sizes} mm" + (f", {f['mass']['value']:g} g" if "mass" in f else "") + ". "
                 + "; ".join(f"{', '.join(what[:-1]) + ' and ' + what[-1] if len(what) > 1 else what[0]} {word}" for word, what in by.items()).capitalize() + "."
                 + ("" if "measured" in by or o.get("yours") else " None of it measured by us."))
        entry = dict(key=key, name=o["name"], values=values, about=about,
                     basis={k: objects.BASIS[v["kind"]] for k, v in f.items()},
                     range={k: [max(v["low"], limits[k][3]), min(v["high"], limits[k][4])] if limits[k][3] <= v["value"] <= limits[k][4] else [v["low"], v["high"]]
                            for k, v in f.items() if v.get("ranged", True)},
                     sources={k: v["source"] for k, v in f.items()}, **(dict(yours=True, saved=o["saved"]) if o.get("yours") else {}))
        if o["shape"] is None or not ({"depth", "height"} & o["fields"].keys()):
            entry["why_not"] = "Only its width, weight and friction are in the library; its shape, depth and height are not."
        else:
            for k, v in f.items():
                _, label, _, low, high, _, unit = limits[k]
                if not low <= v["value"] <= high:
                    much = f"{v['value']:g} {unit}{' ' + WORDS[k][0] if WORDS[k][0] else ''}".replace("  ", " ")
                    entry["why_not"] = f"{much.strip()}, this task " + (f"goes up to {high:g}" if v["value"] > high else f"starts at {low:g}") + "."
                    break
        out.append(entry)
    return out


@functools.lru_cache(maxsize=256)
def _own_entries(key, text):
    """One saved thing as the menu's entry for every task with a part: {task: entry}, with why_not and not_for as the
    library's things have them. text is the thing as saved, so the answer is worked out once."""
    from .run import BODIES, TASKS, fields, lacks
    whole, out = json.loads(text), {}
    for task in TASKS:
        limits = {f[0]: f for f in fields(task)}
        if not all(k in limits for k in SIDES):
            continue
        (entry,) = _objects(limits, [whole])
        if "why_not" not in entry:
            able = [b for b in BODIES if task not in lacks(b) and BODIES[b].get("hands", 1) >= TASKS[task].HANDS and not refused(b, task, {})]
            if whole.get("scan"):       # a scanned shape is taken where the shape says: asked of the shape, for every two-finger hand (engine/scans.py)
                from . import scans
                if whole["scan"] in scans.names() and task in scans.JOBS:
                    can = set(scans.who(whole["scan"], task, entry["values"].get("grip", 1.0)))
                    no = [b for b in able if b not in can and (b not in scans.FINGERED or refused(b, task, entry["values"]))]
                else:
                    no = [b for b in able if refused(b, task, entry["values"])]
            else:
                no = [b for b in able if refused(b, task, entry["values"])]
            if no:
                entry["not_for"] = no
        if whole.get("scan"):
            entry["scan"] = whole["scan"]       # a scanned shape: the page sends it along as config.scan
        out[task] = entry
    return out


def own_things():
    """What the page asks for at /api/objects: the things people saved as their own. things: each as it was saved (key,
    name, shape, fields with value, low, high, kind, source, and the day). named: {task: [entry]}, the same entries the
    catalogue has under named[task].part for the library's things, to stand in the same menu."""
    from . import objects
    things, by_task = objects.saved(), {}
    for whole in things:
        for task, entry in _own_entries(whole["key"], json.dumps(whole, sort_keys=True)).items():
            by_task.setdefault(task, []).append(entry)
    return dict(things=things, named=by_task)


def own_request(path, ask):
    """Save a thing of one's own, delete it, bring it back: (status, answer) for the server.
    POST /api/objects          {name, shape: "box" or "cylinder", fields: {size: {value, low, high, basis, source}, depth, height, mass, grip}}
                               answers like own_things() with the new thing as `thing`; or 400 with `fields`: {field: sentence}
    POST /api/objects/delete   {ids: [key]}, and /api/objects/restore the same: the keys that moved, like runs and batches"""
    from . import objects
    if path in ("/api/objects/delete", "/api/objects/restore"):
        return 200, objects.move(ask["ids"], back=path.endswith("restore"))
    if path != "/api/objects":
        raise KeyError(path)
    whole, errors = objects.save(ask.get("name"), ask.get("shape"), ask.get("fields"), ask.get("scan"))
    if errors:
        return 400, dict(error=next(iter(errors.values())), fields=errors)
    return 200, dict(own_things(), thing=whole)


@functools.lru_cache(maxsize=None)
def named():
    """What the page gets with the catalogue, as catalog.named: {"force": {robot: [values]}, task: {setting: [values],
    "part": [things]}}. A value is dict(name, value, about): the name on the button, the number it sets, and one sentence
    on where the number comes from. A thing has values (several settings at once) in place of value. Two more where they apply:
    ours=True for a value we chose ourselves, and not_for, the robots for which the engine refuses the job because of
    this value: with everything else as usual it turns the job down, and without the value it does not. Sorted from low to high."""
    from .run import BODIES, COMMON, TASKS, lacks
    common = {f[0] for f in COMMON}
    short = lambda v: dict(name=v["label"], value=v["value"], about=v["source"], **(dict(ours=True) if v["ours"] else {}))
    out = dict(force={b: [short(v) for v in found] for b in BODIES if (found := for_force(b))})
    for task in TASKS:
        able = [b for b in BODIES if task not in lacks(b) and BODIES[b].get("hands", 1) >= TASKS[task].HANDS]
        able = [b for b in able if not refused(b, task, {})]       # a robot the engine refuses the usual job for is not this value's doing
        things = parts(task)
        out[task] = {}
        for key, values in for_task(task).items():
            if things and key in SIDES:
                continue        # named as whole things below
            out[task][key] = [short(v) for v in values]
            if key not in common:       # where the thing stands or what the camera does is never refused
                for v in out[task][key]:
                    if no := [b for b in able if refused(b, task, {key: v["value"]})]:
                        v["not_for"] = no
        for thing in things:
            if no := [b for b in able if refused(b, task, thing["values"])]:
                thing["not_for"] = no
        if things:
            out[task]["part"] = things + objects_for(task)
    return out


catalog = named       # the name run.py's catalog() calls it by


if __name__ == "__main__":
    import sys
    task, body = (sys.argv[1:] + ["tray", "panda"])[:2]
    every = named()
    for key, values in every[task].items():
        print(key)
        for v in values:
            no = "   (the engine refuses it for this robot)" if body in v.get("not_for", ()) else ""
            what = f"{v['value']:>8g}" if "value" in v else " ".join(f"{k} {x:g}" for k, x in v["values"].items())
            print(f"   {what}  {v['name']:<{LONGEST + 2}}  {v['about']}{no}")
    print("grip force,", body)
    for v in every["force"].get(body, []):
        print(f"   {v['value']:>8g} N   {v['name']:<{LONGEST + 2}}  {v['about']}")
