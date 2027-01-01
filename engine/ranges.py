"""Variations drawn from the ranges a job says it has to survive.

    survive:
      mass: 600 to 900 g
      grip: 0.1 to 0.3

draw() turns that into the runs of one batch. The corner the check likes least comes first, then the
other corners, then draws spread evenly over every range (each range cut into as many slices as there
are draws, one draw per slice, paired up by a shuffle that depends only on the job's seed). The same
job gives the same runs every time. told() says what came of it: how many passed, over which ranges,
and at which values it failed.

    python -m engine.ranges engine/jobs/tray.job          the runs it would make, nothing is run
"""
import copy
import math
import re
import random
import sys

from . import inside, job as jobfile
from .run import clean, fields

STRETCH = (1, 1.5, 2, 3, 5)       # how far past a corner to look when the check has nothing against any of them


AXES, WAY = ("right", "up", "back"), ("to the right", "upwards", "backwards")      # a camera out of place, along its own picture
# The camera above the table looks straight down, so "back" in its picture is away from the table: what one sees is a
# camera that hangs too high, and the page calls it that (a stranger's test, 30 December 2026).
WAYS = dict(top=("to the right", "upwards", "too high"), top_close=("to the right", "upwards", "too high"))


def way(name, axis):
    """How a camera is out of place along one direction of its own picture, in words."""
    return WAYS.get(name, WAY)[axis]


def camera(key):
    """(camera, 0 to 2) for a range over a camera out of place, written misplaced.top.right; None for a setting."""
    m = re.fullmatch(r"misplaced\.([a-z_]+)\.(right|up|back)", key) if isinstance(key, str) else None
    return (m[1], AXES.index(m[2])) if m else None


def put(config, point):
    """The run with these values in it: a setting under settings, a camera out of place under misplaced."""
    settings, off = dict(config["settings"]), {k: list(v) for k, v in (config.get("misplaced") or {}).items()}
    for key, value in point.items():
        if at := camera(key):
            off.setdefault(at[0], [0, 0, 0])[at[1]] = value
        else:
            settings[key] = value
    return dict({k: v for k, v in config.items() if k != "misplaced"}, settings=settings, **(dict(misplaced=off) if off else {}))


def got(config, key):
    """What a run had for this range: the setting, or how far that camera sat that way (0 if it was not moved)."""
    if at := camera(key):
        return (config.get("misplaced") or {}).get(at[0], [0, 0, 0])[at[1]]
    return config["settings"][key]


def ranges(task, survive, brain=None):
    """What was asked for, checked: [dict(key, label, low, high, unit)] in the job's own order of settings, a camera out
    of place after them. Raises ValueError with words for a person if a range can't be used. brain: then a camera this
    brain does not look through is refused, because moving it changes nothing."""
    known = {f[0]: f for f in fields(task)}
    if not isinstance(survive, dict):
        raise ValueError("The ranges have to be given per setting, each with a low and a high")
    out = []
    for key, pair in survive.items():
        if at := camera(key):
            from . import uses
            from .eyes import REACH
            if at[0] not in REACH:
                raise ValueError(f"There is no camera called {at[0]}. There are: {', '.join(REACH)}.")
            if brain is not None and not uses.looks(brain, at[0]):
                raise ValueError(f"This brain does not look through the {at[0].replace('_', ' ')} camera, so moving it changes nothing")
            known[key] = (key, f"{at[0].replace('_', ' ').capitalize()} camera out of place, {way(*at)}", 0, -REACH[at[0]], REACH[at[0]], 1, "mm")
        if key not in known:
            raise ValueError(f"This job has no setting called {key} to vary")
        _, label, _, low, high, step, unit = known[key]
        u = f" {unit}" if unit else ""
        if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in pair)):
            raise ValueError(f"{label} needs a low and a high")
        a, b = pair
        if a > b:
            raise ValueError(f"The range for {label.lower()} runs backwards: {a:g} to {b:g}")
        if a < low or b > high:
            raise ValueError(f"{label} can go from {low:g} to {high:g}{u}, and the range asked for is {a:g} to {b:g}{u}")
        # a switch (0 or 1) is drawn whole; anything else to a tenth of the step its slider moves in, and finer in a narrow range,
        # or 0.1 to 0.104 would come out as 0.1 nearly every time. A run keeps four decimals.
        fine = step if (low, high, step, unit) == (0, 1, 1, "") else step / 10
        if fine < step and 0 < (b - a) / fine < 16:
            fine = max(1e-4, 10 ** math.floor(math.log10((b - a) / 40)))
        out.append(dict(key=key, label=label, low=a, high=b, unit=unit, step=step, fine=fine))
    out.sort(key=lambda r: list(known).index(r["key"]))
    return out


def _corners(config, wide):
    """Every corner of the ranges (sixteen of them if there are more), the one the check likes least first.
    A corner is worse the more the check says against it; among corners it has nothing against, the one where
    it starts to complain soonest when pushed further out the same way."""
    from .check_job import _trial
    spec = jobfile.read(jobfile.write({k: v for k, v in config.items() if k != "misplaced"}, survive={}, seeds=1))
    known = {f[0]: f for f in fields(config["task"])}
    count = 2 ** len(wide)
    masks = range(count) if count <= 16 else sorted({i * (count - 1) // 15 for i in range(16)})
    corners = [{r["key"]: (r["high"] if (mask >> j) & 1 else r["low"]) for j, r in enumerate(wide)} for mask in masks]
    corners = [c for i, c in enumerate(corners) if c not in corners[:i]]       # a range from 5 to 5 has one end
    if spec.bad():
        return corners

    def said(corner, far):
        at = {}
        for r in wide:
            if camera(r["key"]):
                continue        # the check before a run says nothing about a camera out of place
            mid = (r["low"] + r["high"]) / 2
            at[r["key"]] = min(known[r["key"]][4], max(known[r["key"]][3], mid + far * (corner[r["key"]] - mid)))
        try:
            found = _trial(copy.copy(spec), False, settings=at)
        except Exception:        # a rule that can't answer out there says nothing about the corner
            return 0, 0
        return sum(p.level == "error" for p in found), sum(p.level == "warning" for p in found)

    def rank(corner):
        errors, warnings = said(corner, 1)
        if errors or warnings:
            return (-errors, -warnings, 0, 0, 0, 0)
        first = [next((far for far in STRETCH[1:] if said(corner, far)[level]), 99) for level in (0, 1)]
        # Two corners that start to complain equally soon: the worse one has more against it furthest out (the widest
        # block is as wide light or heavy, but the heavy one also runs out of squeeze).
        errors, warnings = said(corner, STRETCH[-1])
        return (0, 0, min(first), first[0], -errors, -warnings)

    ranked = sorted(((rank(c), i) for i, c in enumerate(corners)))
    return [corners[i] for _, i in ranked]


def draw(config, survive, count=20, ends=False):
    """count runs of this choice over its ranges, as configs ready to run. config: body, brain, task, settings, seed
    (and whatever else a run takes). Each run gets its own seed, counted up from the job's.
    ends: only the ends of the ranges, for a comparison with few starts each: the corner the check likes least, then the
    one opposite it, then the next worst and its opposite. The ranking is the check's for the robot the page shows, so
    with the opposite corner both extremes are there for the others too. Only when the corners run out does the middle follow."""
    wide = ranges(config["task"], survive, config.get("brain"))
    if not wide:
        raise ValueError("There are no ranges to draw from")
    config = clean(config)
    if ends:
        points = []
        for corner in _corners(config, wide):
            across = {r["key"]: (r["low"] if corner[r["key"]] == r["high"] else r["high"]) for r in wide}
            points += [c for c in (corner, across) if c not in points]
        points = (points + [{r["key"]: round((r["low"] + r["high"]) / 2 / r["fine"]) * r["fine"] for r in wide}])[:count]
        return [clean(dict(put(config, point), seed=(config["seed"] + i) % 10 ** 6)) for i, point in enumerate(points)]
    corners = _corners(config, wide)[:max(1, count // 2)]
    spread = count - len(corners)
    rng = random.Random(f"{config['seed']} " + " ".join(f"{r['key']} {r['low']:g} {r['high']:g}" for r in wide))
    columns = {}
    for r in wide:
        fine = r["fine"]
        slices = [r["low"] + (r["high"] - r["low"]) * (i + 0.5) / spread for i in range(spread)]
        rng.shuffle(slices)
        columns[r["key"]] = [min(r["high"], max(r["low"], round(round(v / fine) * fine, 6))) for v in slices]
    points = corners + [{key: column[i] for key, column in columns.items()} for i in range(spread)]
    return [clean(dict(put(config, point), seed=(config["seed"] + i) % 10 ** 6))
            for i, point in enumerate(points)]


def one_at_a_time(config, survive, tell, count=20):
    """Runs that tell numbers apart which failed only together. tell: {key: [the end where the failures sat, the other
    end]}, as inside.judge gives it for a batch whose failures all had several numbers at one end at once.
    First all of them at the bad end, as it failed. Then each one taken off its bad end in steps while the others stay
    there: does that alone save it? Then each one alone at its bad end and near it, the others at their good ends: does
    that alone fail it? Last all at their good ends. Every other number stays at the job's own value."""
    wide = {r["key"]: r for r in ranges(config["task"], survive)}
    if not isinstance(tell, dict) or len(tell) < 2 or any(k not in wide or not isinstance(v, (list, tuple)) or len(v) != 2 or sorted(v) != [wide[k]["low"], wide[k]["high"]] for k, v in tell.items()):
        raise ValueError("The numbers to tell apart have to be two or more of the job's ranges, each with the end that failed and its other end")
    config, keys = clean(config), list(tell)
    off = max(1, (count - 2) // len(keys) - (count - 2) // (2 * len(keys)))      # steps off the bad end, the others bad
    on = max(1, (count - 2) // (2 * len(keys)))                                   # steps at and near the bad end, the others good
    grid = lambda key, share: round(round((tell[key][0] + share * (tell[key][1] - tell[key][0])) / wide[key]["fine"]) * wide[key]["fine"], 6)      # share 0: the bad end
    points = [{k: tell[k][0] for k in keys}]
    for key in keys:
        points += [dict({k: tell[k][0] for k in keys}, **{key: tell[key][1] if i == off else grid(key, i / off)}) for i in range(1, off + 1)]
    for key in keys:
        points += [dict({k: tell[k][1] for k in keys}, **{key: tell[key][0] if i == 0 else grid(key, i / (on + 1))}) for i in range(on)]
    points.append({k: tell[k][1] for k in keys})
    points = [p for i, p in enumerate(points) if p not in points[:i]][:count]
    return [clean(dict(put(config, point), seed=(config["seed"] + i) % 10 ** 6)) for i, point in enumerate(points)]


def _amount(value, unit):
    return f"{value:g} {unit}".strip()


def over(wide):
    """The ranges in words: block weight 600 to 900 g, block friction 0.1 to 0.3."""
    return ", ".join(f"{r['label'].lower()} {r['low']:g} to {_amount(r['high'], r['unit'])}" for r in wide)


def _likely(n, z=1.96):
    """Wilson's 95 percent range for a share, in whole percent, widened outwards."""
    if not n["total"]:
        return dict(low=0, high=100)
    p, t = n["passed"] / n["total"], n["total"]
    mid, half = (p + z * z / (2 * t)) / (1 + z * z / t), z * math.sqrt(p * (1 - p) / t + z * z / (4 * t * t)) / (1 + z * z / t)
    return dict(low=max(0, math.floor(100 * (mid - half) + 1e-9)), high=min(100, math.ceil(100 * (mid + half) - 1e-9)))


def told(config, survive, runs):
    """What a batch drawn from ranges came to. runs: [dict(config, passed, why ...)]; the ones without `passed`
    (not run yet, broke, no answer) are not counted.
        line     17 of 20 passed, block weight 600 to 900 g, block friction 0.1 to 0.3
        failed   [dict(text="block weight 900 g, block friction 0.1", values=dict(mass=900, grip=0.1), seed=0, corner=True, why=...)]
        where    what the failures have in common, if one range alone separates them from the passes
        corners  dict(passed, total): the runs at the ends of the ranges. They were picked to be hard, so they say
                 nothing about how often the job passes
        spread   dict(passed, total, low, high): the runs spread evenly, and the share of the range that likely passes,
                 in percent (Wilson, 95 percent). Only these describe the range as a whole.
        inside   only for a job that names an object whose ranges were run: dict(holds, line, more, decides ...), the
                 sentence "Passes anywhere inside what was measured of the ..." or which number decides (inside.judge).
                 Where the failures all had several numbers at one end at once, it has `next`: dict(runs, body), the
                 request for /api/batch that runs those numbers one at a time. Of such a batch (its config has `tell`)
                 `more` says what those runs showed (inside.apart) and `apart` is True."""
    wide = ranges(config["task"], survive)
    done = [r for r in runs if "passed" in r]
    bad = [r for r in done if not r["passed"]]
    words = lambda r: ", ".join(f"{w['label'].lower()} {_amount(got(r['config'], w['key']), w['unit'])}" for w in wide)
    corner = lambda r: all(got(r["config"], w["key"]) in (w["low"], w["high"]) for w in wide)
    count = lambda some: dict(passed=sum(r["passed"] for r in some), total=len(some))
    even = [r for r in done if not corner(r)]
    designed = config.get("tell")       # runs picked one number at a time: none of them describes the range as a whole
    if designed:
        corner, even = (lambda r: True), []
    out = dict(line=f"{len(done) - len(bad)} of {len(done)} passed, {over(wide)}", ranges=wide, where=[],
               corners=count([r for r in done if corner(r)]), spread=dict(count(even), **_likely(count(even))),
               failed=[dict(text=words(r), values={w["key"]: got(r["config"], w["key"]) for w in wide},
                            seed=r["config"]["seed"], corner=corner(r), why=r.get("why", "")) for r in bad])
    # A job that names an object: does it pass anywhere inside what is known of it, and if not, which number decides (inside.py)
    # Only of a batch that is through: "passes anywhere" after 3 of 20 runs would be said too soon, and a batch that was
    # stopped or lost runs has not been everywhere.
    whole = inside.find(config.get("object"))
    if whole and done and len(done) == len(runs):
        found = inside.judge(whole, {w["key"]: (w["low"], w["high"]) for w in wide}, [(r["config"]["settings"], r["passed"]) for r in done],
                             [w["label"].lower() for w in wide if w["key"] not in whole["fields"]], [f[0] for f in fields(config["task"])])
        if found and designed:
            # What runs one number at a time show, under the same first sentence (inside.apart).
            shown = inside.apart(designed, [(r["config"]["settings"], r["passed"]) for r in done])
            found = dict(found, more=[shown["line"]] + shown["more"], decides=shown["decides"], apart=True, **(dict(together=shown["together"]) if shown["together"] else {}))
            found = {k: v for k, v in found.items() if k not in ("either", "tell") and (k != "together" or shown["together"])}
            found["shown"] = ["show"] * len(found["more"])
        elif found and found.get("tell"):
            # "Run 20 that would tell": the ready request for a batch that changes those numbers one at a time, and how many runs it is
            body = dict({k: v for k, v in config.items() if k not in ("survive", "tell")}, survive=survive, tell=found["tell"], count=20)
            found["next"] = dict(runs=len(one_at_a_time(body, survive, found["tell"], 20)), body=body)
        if found:
            out["inside"] = found
    good = [r for r in done if r["passed"]]
    if bad and good:
        for w in wide:
            fails = [got(r["config"], w["key"]) for r in bad]
            passes = [got(r["config"], w["key"]) for r in good]
            name = w["label"].lower()
            if min(fails) > max(passes):
                out["where"].append(f"Every failure is at {name} {_amount(min(fails), w['unit'])} or more, and every run at {_amount(max(passes), w['unit'])} or less passed.")
            elif max(fails) < min(passes):
                out["where"].append(f"Every failure is at {name} {_amount(max(fails), w['unit'])} or less, and every run at {_amount(min(passes), w['unit'])} or more passed.")
    return out


# For the page's server. Three calls, so the batch itself stays as it was:
#     todo = ranges.batch(ask, count, variations)            the runs, from the ranges if the page sent any
#     start(kind, ranges.record(ask, clean(ask)), todo ...)   the batch remembers its ranges
#     reply(200, ranges.result(batch))                       a batch read back says what came of them

def batch(ask, count, usual):
    """The runs for "Run 20 variations": drawn from ask["survive"] if there is one, else usual(ask, count).
    For "Compare all arms and brains" (ask["compare"]) only the ends of the ranges: see draw."""
    if ask.get("survive") and ask.get("tell"):      # "Run 20 that would tell": numbers that failed only together, one at a time
        return one_at_a_time(ask, ask["survive"], ask["tell"], count)
    return draw(ask, ask["survive"], count, ends=bool(ask.get("compare"))) if ask.get("survive") else usual(ask, count)


def record(ask, config):
    """The batch's own config, with the ranges it was drawn from."""
    if not ask.get("survive"):
        return config
    return dict(config, survive={r["key"]: [r["low"], r["high"]] for r in ranges(config["task"], ask["survive"])}, **(dict(tell=ask["tell"]) if ask.get("tell") else {}))


def result(b):
    """A batch as the page gets it: with `told` (see told above) if it was drawn from ranges."""
    survive = b.get("config", {}).get("survive")
    if not survive or b.get("kind") != "many":
        return b
    try:
        return dict(b, told=told(b["config"], survive, b["runs"]))
    except (ValueError, KeyError):      # a job whose settings have changed since: the runs still show
        return b


def main():
    for path in sys.argv[1:]:
        spec = jobfile.read(open(path).read())
        if spec.bad():
            print(f"{path}: the file has to be put right first.")
            continue
        if not spec.survive:
            print(f"{path}: nothing is listed under survive, so there is nothing to draw from.")
            continue
        config = clean(spec.config())
        survive = {k: list(v) for k, v in spec.survive.items()}
        wide = ranges(spec.task, survive)
        print(f"{path}: 20 runs over {over(wide)}")
        for i, c in enumerate(draw(config, survive)):
            print(f"  {i + 1:2}  " + ", ".join(f"{w['key']} {_amount(c['settings'][w['key']], w['unit'])}" for w in wide) + f", seed {c['seed']}")


if __name__ == "__main__":
    main()
