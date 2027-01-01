"""Measure, in the simulator, what changes when the part is not the cube the check's tables were made with.

    python -m engine.measure_shapes FOLDER --part tall --arm panda     one part for one arm: one process, a few minutes
    python -m engine.measure_shapes FOLDER                             what is in FOLDER so far
    python -m engine.measure_shapes --list                             the parts and how many runs each has
    python -m engine.measure_shapes FOLDER --collect COMMIT            what the check reads from them: measured_shapes.json

Each part writes FOLDER/PART-ARM.jsonl, one run per line, so the parts can run in any order and side by side.
Unless a part says otherwise the brain keeps looking, nothing is moved or knocked, and the part weighs 100 g.

- flat:     parts 1 to 30 mm high, box and cylinder, into the tray and onto the other block. Where do the fingers
            stop getting hold of it?
- thin:     boxes 1 to 18 mm across their narrow side, and the heaviest such box that is kept.
- tall:     parts 50 to 160 mm high, three widths, box and cylinder, tray and stack. Tall ones are held above their
            middle, because the palm meets the top first.
- tip:      the heaviest tall part that is kept, at three frictions.
- round:    the heaviest cylinder that is kept, at the seven diameters the cube table has.
- long:     the heaviest long box that is kept, written both ways (narrow side as width, and as depth, which
            makes the hand turn first).
- offset:   a cube with its weight off centre: the heaviest that is kept.
- lever:    a long box with its weight towards one end: the heaviest that is kept.
- aim:      the brain that never looks, tray job, the part moved 0 to 48 mm either way, for seven shapes.
- aimstack: the same for the stack job, 0 to 24 mm.
- shake:    the brain “Script, live tracking”, under a camera that jumps 5 to 30 mm on every look, four shapes.
- side:     the brain that looks once, with a camera error along the arm's reach, four shapes.
- askew:    a 40 mm cube taken 10 to 30 mm off its middle, sideways (the brain that never looks, the block moved that
            far) and along the fingers (the brain that looks once, with a camera error towards the arm or away from it):
            the heaviest that is still kept, at friction 0.3 and 0.8. A heavy block held off-centre can turn out of
            the fingers long before the squeeze runs out. Not part of --collect; kept in the same folder.
- stacked:  the stack job with what the check still leaves unchecked there: a weight off centre, a cylinder, a long
            box, each at 100 to 1000 g. Not part of --collect.
- edge20, edge40, edge65: the sweep behind "how far off the hand may be" (the brain that never looks, the cube moved
            12 to 45 mm either way), at friction 0.3, 0.5, 1.2 and 1.5 and at 100 g and 2 kg. It was measured at
            friction 0.8 and 100 g only, and a block taken by its edge holds or slips with its friction.
- hightray, highstack, highround: parts 80 to 220 mm high in 10 mm steps (90 to 160 mm until 29 December 2026, when tray
            and stack began to take a tall part near its top and their limit went up), 25, 40 and 65 mm wide, at 20 g to 2.5 kg,
            and slippery at two weights: boxes to the tray, boxes on the stack, cylinders to the tray.
- highlong25, highlong40, highlong65, highlongmoved: boxes as tall, two and three times as deep as wide, into the tray, two weights
            and two frictions (30 December 2026: on other rows the Gen3 failed 170 of 200 of these);
            highlongmoved: 40 mm wide, starting 60 mm either side of the usual spot.
- highlongmid25, 40, 65 and moved: the same at 300 and 600 g. With 100 g and 1 kg alone the table was wrong between them: on
            the xArm 7 of 40 fresh parts failed where every measured neighbour had passed.
- highmoved: the same heights, 40 mm wide, starting 60 mm either side of the usual spot.
- kept:     the heaviest box a little off square that is kept (25 by 30 to 65 by 72 mm), written both ways. Since
            29 December 2026 the hand keeps its usual grip on such a box, across the longer side if that is how it lies.
- low:      parts 5 to 12 mm high at six widths, tray and stack, 100 g and 1 kg. None of these is part of --collect.

"Kept" means the tray job passed, as in engine.measure: the heaviest weight is found by halving, to 20 g, and every
run on the way is written down with its tries and drops. If even 20 g is not kept, 100, 300 and 1000 g are tried
before giving up, because a very light tall part can fall over where a heavier one stands.

Everything here is simulated. These are raw runs: no rule of the check reads them yet.
"""
import argparse
import json
import os
import runpy
import sys
from contextlib import nullcontext
from collections import defaultdict
from pathlib import Path

from .measure import DRAWER_ARMS as ARMS, seed_for
from .run import clean, run

FLAT = (1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30)
THIN = (1, 2, 3, 4, 6, 8, 10, 12, 14, 16, 18)
TALL = (50, 60, 80, 100, 120, 140, 160)
ROUND = (20, 25, 30, 35, 40, 50, 65)
LONG = ((25, 60), (25, 110), (40, 80), (40, 120), (65, 120))       # narrow side, long side
KEPT = ((25, 30), (25, 36), (40, 44), (40, 50), (40, 58), (65, 72))       # narrow side, long side: a little off square
TOP = 4000


def plan(arm):
    """{part: [("run", what, config) or ("hold", what, settings)]}"""
    c = lambda task, brain="watch", seed=0, **s: dict(body=arm, brain=brain, task=task, seed=seed, settings=dict(dict(shift=0), **s))
    run_ = lambda what, *a, **s: ("run", what, c(*a, **s))
    hold = lambda what, **s: ("hold", what, s)
    name = ("box", "cylinder")
    p = defaultdict(list)
    for h in FLAT:
        for task, size in (("tray", 40), ("tray", 80), ("stack", 45)):
            for shape in (0, 1):
                p["flat"].append(run_(f"{task}: {name[shape]} {size} wide, {h} high", task, shape=shape, size=size, height=h))
    for d in THIN:
        for task, size in (("tray", 40), ("tray", 80), ("stack", 45)):
            p["thin"].append(run_(f"{task}: box {size} by {d}", task, size=size, depth=d))
    p["thin"] += [hold(f"box 40 by {d}, friction {mu}", size=40, depth=d, grip=mu) for d in (6, 10, 15) for mu in (0.1, 0.3)]
    for h in TALL:
        for shape in (0, 1):
            for task, sizes in (("tray", (25, 40, 65)), ("stack", (25, 45, 65))):
                p["tall"] += [run_(f"{task}: {name[shape]} {size} wide, {h} high", task, shape=shape, size=size, height=h) for size in sizes]
    # Friction 0.1 and 0.3: at more the strong grippers keep 4 kg whatever the shape, which tells nothing.
    p["tip"] = [hold(f"{name[shape]} 40 wide, {h} high, friction {mu}", shape=shape, size=40, height=h, grip=mu)
                for h in (80, 120, 160) for shape in (0, 1) for mu in (0.1, 0.3, 0.8)]
    p["round"] = ([hold(f"cylinder {d}, friction 0.1", shape=1, size=d, grip=0.1) for d in ROUND]
                  + [hold(f"cylinder {d}, friction 0.3", shape=1, size=d, grip=0.3) for d in (20, 40, 65)]
                  + [hold(f"cylinder {d}, friction {mu}", shape=1, size=d, grip=mu) for d in (40, 65) for mu in (0.8, 1.5)])
    for n, l in LONG:
        p["long"] += [hold(f"box {n} by {l}, friction 0.1", size=n, depth=l, grip=0.1), hold(f"box {l} by {n} (turned), friction 0.1", size=l, depth=n, grip=0.1)]
    p["long"] += [hold("box 40 by 120, friction 0.3", size=40, depth=120, grip=0.3), hold("box 120 by 40 (turned), friction 0.3", size=120, depth=40, grip=0.3)]
    # Boxes up to half as long again as wide: since 29 December 2026 the hand keeps its usual grip on them, which can be
    # across the longer side. Written both ways, so that one of the two is held that way on every arm.
    for n, l in KEPT:
        p["kept"] += [hold(f"box {n} by {l}, friction 0.1", size=n, depth=l, grip=0.1), hold(f"box {l} by {n}, friction 0.1", size=l, depth=n, grip=0.1)]
    p["kept"] += [hold("box 40 by 50, friction 0.3", size=40, depth=50, grip=0.3), hold("box 50 by 40, friction 0.3", size=50, depth=40, grip=0.3)]
    p["offset"] = ([hold(f"cube 40, weight {o} off centre, friction {mu}", size=40, offset=o, grip=mu) for o in (5, 10, 15, 19) for mu in (0.1, 0.3)]
                   + [hold(f"cube 40, weight {o} off centre, friction 0.1", size=40, offset=o, grip=0.1) for o in (-10, -19)]
                   + [run_(f"stack: cube 45, weight {o} off centre", "stack", offset=o) for o in (5, 10, 15, 20, 22, -10, -22)])
    p["lever"] = ([hold(f"box 40 by 120, weight {o} off centre, friction {mu}", size=40, depth=120, offset=o, grip=mu) for o in (12, 25, 37, 50) for mu in (0.1, 0.3)]
                  + [hold(f"box 40 by 120, weight {o} off centre, friction 0.1", size=40, depth=120, offset=o, grip=0.1) for o in (-25, -50)]
                  + [hold(f"box 120 by 40 (turned), weight {o} off centre, friction 0.1", size=120, depth=40, offset=o, grip=0.1) for o in (25, 50)])
    shapes = [("cylinder 25", dict(shape=1, size=25)), ("cylinder 40", dict(shape=1, size=40)), ("cylinder 65", dict(shape=1, size=65)),
              ("box 40 by 100", dict(size=40, depth=100)), ("box 100 by 40 (turned)", dict(size=100, depth=40)),
              ("box 40 wide, 120 high", dict(size=40, height=120)), ("box 40 wide, 15 high", dict(size=40, height=15))]
    for what, s in shapes:
        p["aim"] += [("run", f"tray: {what}, moved {x}", dict(body=arm, brain="routine", task="tray", seed=0, settings=dict(s, shift=x))) for x in range(-48, 49, 3)]
    stacks = [("cylinder 45", dict(shape=1)), ("box 45 wide, 100 high", dict(height=100)), ("box 45 by 90", dict(depth=90)),
              ("box 90 by 45 (turned)", dict(size=90, depth=45)), ("cylinder 45, allowed 3 off", dict(shape=1, tol=3)), ("cylinder 45, allowed 20 off", dict(shape=1, tol=20))]
    for what, s in stacks:
        p["aimstack"] += [("run", f"stack: {what}, moved {x}", dict(body=arm, brain="routine", task="stack", seed=0, settings=dict(s, shift=x))) for x in range(-24, 25, 3)]
    jumpy = [("cylinder", dict(shape=1)), ("box, 100 deep", dict(depth=100)), ("box, 120 high", dict(height=120)), ("box, 15 high", dict(height=15))]
    for task in ("tray", "stack"):
        p["shake"] += [run_(f"{task}: {what}, camera jumps {sh}", task, "watch", seed, shake=sh, **s) for what, s in jumpy for sh in (5, 10, 20, 30) for seed in (1, 2, 3)]
    for want, sign in ((0.0, "away"), (3.141592653589793, "towards")):
        seed = seed_for(2, 0, want)
        for what, s in shapes[0:1] + shapes[2:5]:
            p["side"] += [run_(f"tray: {what}, camera {e} off {sign}", "tray", "glance", seed, blur=e, **s) for e in range(0, 31, 3)]
    for mu in (0.3, 0.8):
        p["askew"] += [("hold", f"cube 40 taken {e} mm off its middle sideways, friction {mu}", dict(size=40, grip=mu, shift=e, brain="routine")) for e in (0, 10, -10, 20, -20)]
        for want, sign in ((0.0, "away"), (3.141592653589793, "towards")):
            p["askew"] += [("hold", f"cube 40 taken {e} mm off its middle, {sign}, friction {mu}", dict(size=40, grip=mu, blur=e, brain="glance", seed=seed_for(2, 0, want))) for e in (9, 18, 24, 30)]
    # What the check still leaves unchecked on the stack: a weight off centre, a cylinder, a long box, each with weight.
    heavy = (100, 300, 500, 700, 1000)
    p["stacked"] = ([run_(f"stack: cube 45, weight {o} off centre, {m} g", "stack", offset=o, mass=m) for o in (5, 10, 15, 20, -10, -20) for m in heavy]
                    + [run_(f"stack: cylinder {d}, {m} g", "stack", shape=1, size=d, mass=m) for d in (30, 45, 60) for m in heavy]
                    + [run_(f"stack: cylinder 45, {h} high, {m} g", "stack", shape=1, height=h, mass=m) for h in (30, 60) for m in (100, 500, 1000)]
                    + [run_(f"stack: box {w} by {d}, {m} g", "stack", size=w, depth=d, mass=m) for w, d in ((45, 100), (45, 120), (100, 45), (120, 45)) for m in (100, 500, 1000)])
    # How far off the hand may be was swept with the usual block (100 g, friction 0.8). Taken by its edge, a block with
    # more friction may hold where that one slipped, and one with less may slip sooner: the same sweep near both edges
    # at other frictions, light and heavy.
    for size in (20, 40, 65):
        p[f"edge{size}"] = [("run", f"tray: cube {size}, friction {mu}, {m} g, moved {x}", dict(body=arm, brain="routine", task="tray", seed=0, settings=dict(size=size, grip=mu, mass=m, shift=x)))
                            for mu in (0.3, 0.5, 1.2, 1.5) for m in (100, 2000) for x in range(-45, 46, 3) if abs(x) >= 12]
    # Parts taller than 80 mm, which the check leaves unchecked: every 10 mm from 80 to 220, three widths, five weights, and two
    # of the weights slippery. And parts lower than 15 mm at six widths.
    high = lambda task, **more: ([run_(f"{task}: {w} wide, {h} high, {m} g", task, size=w, height=h, mass=m, **more) for h in range(80, 221, 10) for w in (25, 40, 65) for m in (20, 100, 400, 1000, 2500)]
                                 + [run_(f"{task}: {w} wide, {h} high, {m} g, friction 0.3", task, size=w, height=h, mass=m, grip=0.3, **more) for h in range(80, 221, 10) for w in (25, 40, 65) for m in (100, 1000)])
    p["hightray"], p["highstack"], p["highround"] = high("tray"), high("stack"), high("tray", shape=1)
    # Tall and longer than wide: twice and three times as deep as wide (to the 160 mm the job takes), so every hand turns
    # and holds them across the narrow side. One part per width, so they can run beside each other.
    for w in (25, 40, 65):
        p[f"highlong{w}"] = [run_(f"tray: {w} by {d}, {h} high, {m} g, friction {g}", "tray", size=w, depth=d, height=h, mass=m, grip=g)
                             for h in range(80, 221, 10) for d in sorted({2 * w, min(3 * w, 160)}) for m in (100, 1000) for g in (0.3, 0.8)]
        p[f"highlongmid{w}"] = [run_(f"tray: {w} by {d}, {h} high, {m} g, friction {g}", "tray", size=w, depth=d, height=h, mass=m, grip=g)
                                for h in range(80, 221, 10) for d in sorted({2 * w, min(3 * w, 160)}) for m in (300, 600) for g in (0.3, 0.8)]
    # The tray is 162 mm wide inside, so the 65 by 160 mm box has 1 mm to spare at each end: whether it goes in is a matter of a hair.
    p["highlongfit"] = [run_(f"tray: 65 by 150, {h} high, {m} g, friction {g}", "tray", size=65, depth=150, height=h, mass=m, grip=g) for h in range(80, 221, 10) for m in (100, 300, 600, 1000) for g in (0.3, 0.8)]
    p["highlongmidmoved"] = [run_(f"tray: 40 by {d}, {h} high, {m} g, moved {x}", "tray", size=40, depth=d, height=h, mass=m, shift=x) for h in range(80, 221, 10) for d in (80, 120) for m in (300, 600) for x in (-60, 60)]
    p["highlongmoved"] = [run_(f"tray: 40 by {d}, {h} high, {m} g, moved {x}", "tray", size=40, depth=d, height=h, mass=m, shift=x) for h in range(80, 221, 10) for d in (80, 120) for m in (100, 1000) for x in (-60, 60)]
    p["highmoved"] = [run_(f"{task}: 40 wide, {h} high, {m} g, moved {x}", task, size=40, height=h, mass=m, shift=x) for task in ("tray", "stack") for h in range(80, 221, 10) for m in (100, 1000) for x in (-60, 60)]
    p["low"] = [run_(f"{task}: {w} wide, {h} high, {m} g", task, size=w, height=h, mass=m) for task in ("tray", "stack") for h in (5, 6, 8, 10, 12) for w in (25, 40, 50, 60, 80, 100) for m in (100, 1000)]
    return p


MORE = ("askew", "stacked", "edge20", "edge40", "edge65", "hightray", "highstack", "highround", "highmoved", "highlong25", "highlong40", "highlong65", "highlongmoved", "highlongmid25", "highlongmid40", "highlongmid65", "highlongmidmoved", "highlongfit", "low", "kept")
PARTS = tuple(k for k in plan(ARMS[0]) if k not in MORE)       # the twelve parts --collect needs


def go(config):
    try:
        r = run(clean(config), False)
        return dict(config=r["config"], grippers=r.get("grippers"), passed=r["passed"], why=r["why"], cause=r.get("cause"), **(dict(box_as_mesh=True) if r.get("box_as_mesh") else {}), miss_mm=r.get("miss_mm"), tries=r.get("tries"), drops=r.get("drops"),
                    slid=r.get("slid"), seconds=r.get("seconds"), events=r.get("events"), checks=r["checks"])
    except Exception as e:
        return dict(config=config, error=str(e))


def heaviest(put, arm, what, base):
    """The heaviest such part (to 20 g) the hand takes to the tray, by halving. Every run on the way is put down."""
    base = dict(base)
    brain, seed = base.pop("brain", "watch"), base.pop("seed", 0)

    def holds(mass):
        r = go(dict(body=arm, brain=brain, task="tray", seed=seed, settings=dict(dict(shift=0), **base, mass=mass)))
        put(dict(what=what, **r))
        return bool(r.get("passed"))
    low, high, top, lightest = 20, TOP, False, 20
    if not holds(low):
        # A very light part can fail where a heavier one passes (a tall one is knocked over), so look a little further up.
        lightest = low = next((mass for mass in (100, 300, 1000) if holds(mass)), 0)
    if low and holds(high):
        low, top = high, True
    elif low:
        while high - low > 20:
            mid = round((low + high) / 40) * 20
            low, high = (mid, high) if holds(mid) else (low, mid)
    put(dict(kind="hold", what=what, body=arm, brain=brain, settings=base, heaviest=low, top=top, lightest=lightest))


def part(folder, name, arm):
    folder.mkdir(parents=True, exist_ok=True)
    slots = os.environ.get("ENGINE_SLOTS")      # a slot.py that shares this computer; the work queue holds one already
    slot = runpy.run_path(slots)["slot"] if slots and not os.environ.get("ENGINE_SLOT_HELD") else nullcontext
    with slot(), open(folder / f"{name}-{arm}.jsonl", "w") as f:
        put = lambda r: print(json.dumps(r), file=f, flush=True)
        for kind, what, x in plan(arm)[name]:
            if kind == "hold":
                heaviest(put, arm, what, x)
            else:
                put(dict(what=what, **go(x)))


def report(folder):
    """Per part and arm: how many runs, how many passed, how many broke; and the heaviest weights found."""
    for name in PARTS + MORE:
        for arm in ARMS:
            path = folder / f"{name}-{arm}.jsonl"
            if not path.exists():
                continue
            rows = [json.loads(x) for x in path.read_text().splitlines()]
            runs, holds = [r for r in rows if "config" in r], [r for r in rows if r.get("kind") == "hold"]
            want = sum(1 for k, *_ in plan(arm)[name] if k == "run"), sum(1 for k, *_ in plan(arm)[name] if k == "hold")
            done = len(holds) == want[1] and len(runs) >= want[0]
            broke = [r for r in runs if "error" in r]
            unclean = sum(1 for r in runs if r.get("passed") and (r.get("drops") or (r.get("tries") or 1) > 1))
            print(f"{name:<9}{arm:<6} {'done' if done else 'part'}  {len(runs)} runs, {sum(1 for r in runs if r.get('passed'))} passed ({unclean} of them with a drop or a second try), {len(broke)} broke"
                  + (f", {len(holds)} of {want[1]} weights" if want[1] else ""))
            for r in holds:
                most = "%d g or more" % r["heaviest"] if r["top"] else "%d g" % r["heaviest"] if r["heaviest"] else "none of 20, 100, 300 and 1000 g"
                print(f"    {r['what']}: {most}" + (f", but not 20 g: the lightest kept of those tried was {r['lightest']} g" if r["heaviest"] and r.get("lightest", 20) > 20 else ""))
            for text in sorted({r["error"] for r in broke}):
                print("    broke:", text)


OUT = Path(__file__).with_name("measured_shapes.json")
G = 9.81


def collect(folder, commit=""):
    """What the check reads, from the part files: measured_shapes.json. Every part of every arm must be there.
    Squeeze figures are newtons per finger, worked out from the heaviest part kept at friction 0.1, as in measure.py."""
    missing = [f"{name}-{arm}" for name in PARTS for arm in ARMS if not (folder / f"{name}-{arm}.jsonl").exists()]
    if missing:
        raise SystemExit("Not measured yet: " + ", ".join(missing))
    cube = json.loads(Path(__file__).with_name("measured.json").read_text())["squeeze"]
    newtons = lambda grams: round(grams / 1000 * G / (2 * 0.1), 1)
    out = dict(commit=commit, round={}, thin={}, long={}, offset={}, low={}, high={})
    for arm in ARMS:
        rows = {name: [json.loads(x) for x in (folder / f"{name}-{arm}.jsonl").read_text().splitlines()] for name in PARTS}
        kept = {name: {r["what"]: r for r in rows[name] if r.get("kind") == "hold"} for name in PARTS}
        grippers = {r.get("grippers") for name in PARTS for r in rows[name] if "config" in r and "error" not in r}
        out.setdefault("grippers", min(grippers))
        out["round"][arm] = [[d, newtons(kept["round"][f"cylinder {d}, friction 0.1"]["heaviest"])] for d in ROUND]
        out["thin"][arm] = [[d, newtons(kept["thin"][f"box 40 by {d}, friction 0.1"]["heaviest"])] for d in (6, 10, 15)]
        # A long box against a cube as wide as its narrow side, both ways of writing it: the lowest and the highest ratio.
        base = {w: n for w, n in cube[arm]}
        ratios = [newtons(kept["long"][what]["heaviest"]) / base[n] for n, l in LONG for what in (f"box {n} by {l}, friction 0.1", f"box {l} by {n} (turned), friction 0.1")]
        out["long"][arm] = [round(min(ratios), 3), round(max(ratios), 3)]
        # A weight off centre against the same part with its weight in the middle.
        ratios = [newtons(r["heaviest"]) / base[40] for what, r in kept["offset"].items() if "friction 0.1" in what]
        middle = newtons(kept["long"]["box 40 by 120, friction 0.1"]["heaviest"])
        ratios += [newtons(r["heaviest"]) / middle for what, r in kept["lever"].items() if "friction 0.1" in what]
        out["offset"][arm] = [round(min(ratios), 3), round(max(ratios), 3)]
        out["low"][arm], out["high"][arm] = {}, {}
        for task in ("tray", "stack"):
            # the lowest height from which every flat part up to 45 mm wide passed, all the way up to 30 mm
            flat = sorted({(r["config"]["settings"]["height"], r["passed"]) for r in rows["flat"] if "error" not in r and r["config"]["task"] == task and r["config"]["settings"]["size"] <= 45
                           and (task == "tray" or not r["config"]["settings"]["shape"])})
            heights = sorted({h for h, _ in flat})
            bad = [h for h, ok in flat if not ok]
            out["low"][arm][task] = min(h for h in heights if h > max(bad, default=0))
            # the tallest height up to which every part passed, box and cylinder (boxes only on the stack), all three widths
            tall = [(r["config"]["settings"]["height"], r["passed"]) for r in rows["tall"] if "error" not in r and r["config"]["task"] == task and (task == "tray" or not r["config"]["settings"]["shape"])]
            bad = [h for h, ok in tall if not ok]
            out["high"][arm][task] = max([h for h in TALL if h < min(bad, default=999)], default=0)
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    return out


TALL_OUT = Path(__file__).with_name("measured_tall.json")
HIGH = tuple(range(80, 221, 10))
# Measured, and left out of the table: on fresh runs the nearest runs did not tell these apart (30 December 2026, the
# KUKA's stack: where all nearest runs had passed 4 of 40 fresh ones failed, where one had failed 4 of 20, where two or
# more had failed 7 of 20). For them the check goes on saying "not measured yet".
TALL_LEFT_OUT = (("iiwa", "stack"),)


def collect_tall(folder, commit="", repaired=False):
    """Parts taller than the fingers, on tray and stack, taken near the top: every run's verdict, as measured_tall.json.
    arm -> kind -> rows of [width mm, weight g, friction, moved mm, letters], one letter per height of `heights`:
    o passed, x failed, - not run. The kinds: "tray" boxes into the tray, "round" cylinders into the tray, "stack"
    boxes onto the other block (it has no friction setting: null), "long" boxes deeper than wide into the tray, whose rows
    have one number more in front: how many times as deep as wide. Lines the job cannot build are left out."""
    out = dict(commit=commit, heights=list(HIGH), grippers=None, repaired=repaired, arms={})       # repaired: the tray's boxes were counted with an engine that does a run again in which the simulator threw one over
    for arm in ARMS:
        rows = {}
        for name in ("hightray", "highstack", "highround", "highmoved", "highlong25", "highlong40", "highlong65", "highlongmoved", "highlongmid25", "highlongmid40", "highlongmid65", "highlongmidmoved", "highlongfit", "again"):       # again: runs made later, in place of the older ones
            f = folder / f"{name}-{arm}.jsonl"
            for r in map(json.loads, f.read_text().splitlines() if f.exists() else ()):
                if "error" in r or r.get("passed") is None or r.get("cause") == "not_possible":
                    continue
                out["grippers"] = out["grippers"] or r.get("grippers")
                s = r["config"]["settings"]
                if (s.get("depth") or 0) > 150 and r["config"]["task"] == "tray":      # no room in the tray: check_job.no_room speaks for these
                    continue
                kind = "stack" if r["config"]["task"] == "stack" else "round" if s.get("shape") else "long" if (s.get("depth") or s["size"]) != s["size"] else "tray"
                if (arm, kind) in TALL_LEFT_OUT:
                    continue
                key = (kind, *((round(s["depth"] / s["size"], 3),) if kind == "long" else ()), s["size"], s["mass"], s.get("grip"), s.get("shift", 0))
                rows.setdefault(key, {})[s["height"]] = bool(r["passed"])
        if rows:
            out["arms"][arm] = {}
            for (kind, *line), seen in sorted(rows.items(), key=lambda x: (x[0][0], *(v or 0 for v in x[0][1:]))):
                out["arms"][arm].setdefault(kind, []).append([*line, "".join("-" if h not in seen else "ox"[not seen[h]] for h in HIGH)])
    TALL_OUT.write_text(json.dumps(out, indent=None, separators=(",", ":")).replace('"arms":{', '"arms":{\n').replace("]],", "]],\n").replace('],[', '],\n   [').replace('":{"', '":{\n  "') + "\n")
    return out


KEPT_OUT = Path(__file__).with_name("measured_kept.json")


def collect_kept(folder, commit=""):
    """Boxes a little off square, held with the hand as it is: measured_kept.json. For each arm the heaviest box kept at
    friction 0.1, as newtons per finger, against the cube table at the side the fingers close on (which the job's own
    steps say: check_job.closes_on): the lowest and the highest ratio over the boxes held across their longer side."""
    from types import SimpleNamespace

    import numpy as np

    from .check_job import closes_on
    cube = json.loads(Path(__file__).with_name("measured.json").read_text())["squeeze"]
    newtons = lambda grams: grams / 1000 * G / (2 * 0.1)
    out = dict(commit=commit, grippers=None, narrow=[min(n for n, _ in KEPT), max(n for n, _ in KEPT)], arms={})
    for arm in ARMS:
        f = folder / f"kept-{arm}.jsonl"
        if not f.exists():
            continue
        rows = [json.loads(x) for x in f.read_text().splitlines()]
        out["grippers"] = out["grippers"] or next((r["grippers"] for r in rows if r.get("grippers")), None)
        xs, ys = zip(*sorted(cube[arm]))
        ratios = []
        for r in rows:
            if r.get("kind") != "hold" or r["settings"]["grip"] != 0.1 or r["top"]:
                continue
            side = closes_on(SimpleNamespace(body=arm, task="tray"), r["settings"])
            if side > min(r["settings"]["size"], r["settings"]["depth"]):       # the other way of writing each box is held as before
                ratios.append(newtons(r["heaviest"]) / float(np.interp(side, xs, ys)))
        out["arms"][arm] = dict(ratio=[round(min(ratios), 3), round(max(ratios), 3)], boxes=len(ratios))
    KEPT_OUT.write_text(json.dumps(out, indent=1) + "\n")
    return out


EDGE = Path(__file__).with_name("measured_edge.json")


def collect_edge(folder, commit=""):
    """What the check reads from the edge parts: measured_edge.json. Per arm and cube width, how far the edge of "how
    far off the hand may be" moved at other frictions and weights than the sweep's 0.8 and 100 g:
    [width, inwards on the low side, outwards on the low side, inwards on the high side, outwards on the high side], mm.
    Inwards: the first failure came that much nearer than the usual edge at some friction or weight. Outwards: the
    last pass came that much further out. A friction and weight at which it took the cube nowhere is left out: that
    is the squeeze running out, not the aim. Errors under 12 mm were not swept again, so inwards stops there."""
    from .check_job import MEASURED
    out = dict(commit=commit, frictions=[0.3, 0.5, 1.2, 1.5], weights=[100, 2000], edge={})
    for arm in ARMS:
        for size in (20, 40, 65):
            path = folder / f"edge{size}-{arm}.jsonl"
            if not path.exists():
                continue
            rows = [json.loads(x) for x in path.read_text().splitlines()]
            out.setdefault("grippers", min(r["grippers"] for r in rows if "error" not in r))
            lo, hi = next(r[1:] for r in MEASURED["aim"]["grasp"][arm] if r[0] == size)
            by = defaultdict(dict)
            for r in rows:
                s = r["config"]["settings"]
                by[s["grip"], s["mass"]][-s["shift"]] = bool(r.get("passed"))     # the error is minus the move
            marks = [m for m in by.values() if any(m.values())]
            row = [size]
            for side, edge in ((-1, -lo), (1, hi)):
                inwards = outwards = 0.0
                for m in marks:
                    mine = sorted((abs(e), ok) for e, ok in m.items() if e * side > 0)
                    passed = [e for e, ok in mine if ok]
                    first_bad = next((e for e, ok in mine if not ok), None)
                    if passed:
                        outwards = max(outwards, max(passed) + 1.5 - edge)
                    if first_bad is not None and first_bad - 1.5 < edge:
                        inwards = max(inwards, edge - (first_bad - 1.5))
                row += [round(inwards, 1), round(outwards, 1)]
            out["edge"].setdefault(arm, []).append(row)
    EDGE.write_text(json.dumps(out, indent=1) + "\n")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("--part", choices=PARTS + MORE)
    parser.add_argument("--arm", choices=ARMS)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--collect", metavar="COMMIT", help="put the part files together as measured_shapes.json; COMMIT is the engine they ran on")
    parser.add_argument("--collect-edge", metavar="COMMIT", help="put the edge parts together as measured_edge.json")
    parser.add_argument("--collect-kept", metavar="COMMIT", help="put the kept boxes together as measured_kept.json")
    parser.add_argument("--collect-tall", metavar="COMMIT", help="put the high parts together as measured_tall.json")
    parser.add_argument("--repaired", action="store_true", help="with --collect-tall: every box for the tray was run since the engine repeats a run in which the simulator threw one over")
    args = parser.parse_args()
    if args.collect_kept:
        print(json.dumps(collect_kept(args.folder, args.collect_kept), indent=1))
    elif args.collect_tall:
        made = collect_tall(args.folder, args.collect_tall, args.repaired)
        print({arm: {kind: len(rows) for kind, rows in kinds.items()} for arm, kinds in made["arms"].items()})
    elif args.collect_edge:
        print(json.dumps(collect_edge(args.folder, args.collect_edge)))
    elif args.collect:
        print(json.dumps(collect(args.folder, args.collect), indent=1))
    elif args.list:
        for name, todo in plan(ARMS[0]).items():
            runs, holds = sum(1 for k, *_ in todo if k == "run"), sum(1 for k, *_ in todo if k == "hold")
            print(f"{name:<9} {runs} runs" + (f" and {holds} weights by halving (about {holds * 10} runs)" if holds else ""))
    elif not args.folder:
        sys.exit("Name the folder the runs go to.")
    elif args.part:
        if not args.arm:
            sys.exit("Name the arm with --arm.")
        part(args.folder, args.part, args.arm)
    else:
        report(args.folder)
