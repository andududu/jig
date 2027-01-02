"""Measure, in the simulator, what each arm can do, so check_job can say no before a run.

    python -m engine.measure RAW_FOLDER          do the runs (about 1,900, an hour one at a time) and write measured.json
    python -m engine.measure RAW_FOLDER --task drawer   replace just the drawer measurements for the five arms
    python -m engine.measure RAW_FOLDER --grip          while a full measurement is still running in RAW_FOLDER: take
                                                        over the squeeze of each hand as soon as those runs are in
    python -m engine.measure RAW_FOLDER --part sweep --arm xarm7     one part for one arm, a few minutes, one process:
                                                        hold, cal, sweep, shake, side or place. Each writes its own file,
                                                        so the 30 parts can run in any order and side by side.
    python -m engine.measure RAW_FOLDER --collect       put the 30 part files together and write measured.json
    python -m engine.measure RAW_FOLDER --again  only rework measured.json from runs already there

Everything here is simulated. Nothing is tuned on the runs that check_job is scored on.
- hold: the heaviest block each gripper keeps while carrying it, found by halving, at friction 0.1 and 0.3.
- press: how far in each arm gets the button against springs of 0.6 to 3 N/mm, and how hard it pushes there.
- pull: how far the drawer stays open after a fixed pull and one guided by watching the drawer front,
  asked for 120 mm and, on a coarser grid of drag and load, for 40, 80 and 140 mm.
- far: try the runner stop and the heaviest drag with the drawer in five places.
- heavy: the heaviest block each gripper keeps, up to 4 kg, when friction is too high for it to slide.
- shake: every job with the watching brain under a camera that jumps 2 to 30 mm on every look, three lucks each.
- side: tray, button and drawer with the look-once brain and a camera error pointing along the arm's reach.
- place: the peg job with the brain “Script, live tracking”, the hole 2 to 8 mm wider than the peg and in nine places.
- aim: the fixed-routine brain never looks, so moving the object a known distance gives a known
  error. Each job is run with the object moved a little further each time until it fails.
"""
import argparse
import importlib.util
import json
import os
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

from .share import worker
from pathlib import Path

from .bodies import GRIPPERS
from .run import BODIES, run
from .tasks.button import USE, aim

MEASURED = Path(__file__).with_name("measured.json")
DRAWER_ARMS = ("panda", "ur5e", "xarm7", "gen3", "iiwa")
DRAGS, LOADS = range(0, 41, 5), (0, 500, 1500, 3000, 5000)
GOALS = (40, 80, 140)       # mm: openings other than the usual 120 the pull is tried at
G = 9.81
SLOTS = os.environ.get("ENGINE_SLOTS")      # a slot.py that shares this computer with other jobs


def one(config, watch=None):
    def go():
        try:
            r = run(config, False, watch=watch)
            return dict(config=r["config"], grippers=r.get("grippers"), passed=r["passed"], why=r["why"], cause=r.get("cause"), miss_mm=r.get("miss_mm"),
                        tries=r.get("tries"), drops=r.get("drops"), events=r.get("events"), checks=r["checks"])
        except Exception as e:
            return dict(config=config, error=str(e))
    if not SLOTS:
        return go()
    spec = importlib.util.spec_from_file_location("slot", SLOTS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with module.slot():
        return go()


HEAVY = [(size, mu) for size in (40, 65) for mu in (0.8, 1.5)]     # blocks that cannot slide: what else gives?
PLACES = dict(gaps=(4, 3, 6, 2, 8, 1), spots=(60, -60, 0, 100, -100, 30, -30, 80, -80))


SHAKES, JOBS = (2, 5, 10, 15, 20, 30), ("tray", "stack", "button", "drawer", "peg")


def seed_for(names, index, want):
    """A seed whose fixed camera error for one of a job's things points along x (want 0) or against it (want pi)."""
    import numpy as np
    for seed in range(1000):
        angle = np.random.default_rng(seed).uniform(0, 2 * np.pi, names)[index]
        if abs((angle - want + np.pi) % (2 * np.pi) - np.pi) < np.radians(5):
            return seed


def extra(arms=DRAWER_ARMS):
    """Two things the never-looking brain cannot show: a camera that jumps about (the watching brain, three
    different lucks each), and an error towards or away from the arm instead of sideways (the look-once brain
    with a fixed camera error whose direction, for that seed, is along x)."""
    import numpy as np
    shake, side = [], []
    for b in arms:
        c = lambda brain, task, seed, **s: dict(body=b, brain=brain, task=task, seed=seed, settings=dict(shift=0, **s))
        shake += [dict(c("watch", t, seed, shake=sh), what="shake") for t in JOBS for sh in SHAKES for seed in (1, 2, 3)]
        for want, sign in ((0.0, 1), (np.pi, -1)):
            # (job, how many things it has, which of them matters, its own settings to try)
            for task, names, index, own in (("tray", 2, 0, [dict(size=x) for x in (20, 40, 65)]), ("button", 1, 0, [{}]), ("drawer", 2, 1, [{}])):
                seed = seed_for(names, index, want)
                side += [dict(c("glance", task, seed, blur=e, **o), what="side", sign=sign) for o in own for e in range(0, 31, 3)]
    return shake, side


def heavy(args):
    """The heaviest block kept when friction is high enough that sliding is not the limit, up to 4 kg."""
    return dict(hold(args + (1500, 4000)), kind="heavy")


def hold(args):
    body, size, mu, low, high = args if len(args) == 5 else args + (20, 1500)
    choice = lambda mass: dict(body=body, brain="watch", task="tray", settings=dict(size=size, mass=mass, grip=mu, shift=0))
    if not one(choice(low)).get("passed") and len(args) == 5:
        return dict(kind="hold", body=body, size=size, mu=mu, heaviest=0, top=False)
    if one(choice(high)).get("passed"):
        if len(args) == 3 and mu == 0.1:        # a strong hand keeps the heaviest slippery block of the job: go on to 4 kg
            return hold(args + (high, 4000))
        return dict(kind="hold", body=body, size=size, mu=mu, heaviest=high, top=True)
    while high - low > 20:
        mid = round((low + high) / 40) * 20
        low, high = (mid, high) if one(choice(mid)).get("passed") else (low, mid)
    return dict(kind="hold", body=body, size=size, mu=mu, heaviest=low, top=False)


def todo(task=None):
    press, pull, far, sweep = [], [], [], []
    for b in DRAWER_ARMS:        # the five arms the rules are for
        c = lambda brain, task, **s: dict(body=b, brain=brain, task=task, settings=s)
        press += [c("watch", "button", spring=s, travel=t, most=60, shift=0) for s in (0.6, 2.0, 2.5, 3.0) for t in (1, 2.2)]
        # Only watch extends the pull. With perfect aim, glance and routine make the same fixed pull.
        pull += [c("watch", "drawer", drag=d, load=l, shift=0) for d in DRAGS for l in LOADS]
        pull += [c("routine", "drawer", drag=d, load=l, shift=0) for d in DRAGS[::2] for l in LOADS[::2]]
        # A short pull can finish where a long one runs out of time, so how far short it stops is tried per opening.
        pull += [c("watch", "drawer", open=o, drag=d, load=l, shift=0) for o in GOALS for d in DRAGS[::2] for l in LOADS]
        pull += [c("routine", "drawer", open=o, drag=d, load=l, shift=0) for o in GOALS for d in DRAGS[::2] for l in LOADS[::2]]
        for sh in (-100, -60, 0, 60, 100):
            far += [c("watch", "drawer", open=o, shift=sh) for o in (140, 150)]
            far += [c("watch", "drawer", drag=40, load=5000, shift=sh)]
        sweep += [c("routine", "drawer", shift=sh) for sh in (-40, *range(-28, 29, 2), 40)]
        sweep += [c("routine", "tray", size=size, shift=sh) for size in (20, 40, 65) for sh in range(-48, 49, 3)]
        sweep += [c("routine", "peg", gap=g, shift=sh) for g in (1, 2, 4, 8, 12) for sh in range(-8, 9)]
        sweep += [c("routine", "button", shift=sh) for sh in range(-60, 61, 3)]
        sweep += [c("routine", "stack", tol=t, shift=sh) for t in (3, 12, 20) for sh in range(-24, 25, 3)]
    if task == "drawer":
        return [], [], pull, far, [c for c in sweep if c["task"] == task]
    return [(b, size, mu) for b in DRAWER_ARMS for size in (20, 40, 65) for mu in (0.1, 0.3)], press, pull, far, sweep


def measure(folder, task=None):
    holds, press, pull, far, sweep = todo(task)
    if task is None:
        (folder / "grippers").write_text(f"{GRIPPERS}\n")      # which gripper settings these runs were made with (bodies.py)
    with ProcessPoolExecutor(int(os.environ.get("ENGINE_WORKERS", 1)), initializer=worker) as pool, open(folder / "cal.jsonl", "w") as a, open(folder / "sweep.jsonl", "w") as b:
        for r in pool.map(hold, holds):
            print(json.dumps(r), file=a, flush=True)
        if task is None:        # the squeeze first, heavy end included: it is what people ask about most
            with open(folder / "heavy.jsonl", "w") as c:
                for r in pool.map(heavy, [(b, size, mu) for b in DRAWER_ARMS for size, mu in HEAVY]):
                    print(json.dumps(r), file=c, flush=True)
        for kind, rows in (("press", press), ("pull", pull), ("far", far)):
            for r in pool.map(one, rows):
                print(json.dumps(dict(kind=kind, **r)), file=a, flush=True)
        for r in pool.map(one, sweep):
            print(json.dumps(r), file=b, flush=True)
        if task is None:
            shake, side = extra()
            for name, rows in (("shake", shake), ("side", side)):
                with open(folder / f"{name}.jsonl", "w") as c:
                    strip = [{k: r[k] for k in ("body", "brain", "task", "seed", "settings")} for r in rows]
                    for row, r in zip(rows, pool.map(one, strip)):
                        print(json.dumps(dict(r, what=row["what"], sign=row.get("sign"))), file=c, flush=True)
            with open(folder / "place.jsonl", "w") as c:
                rows = [dict(body=b, brain="watch", task="peg", seed=0, settings=dict(gap=g, shift=x)) for g in PLACES["gaps"] for b in DRAWER_ARMS for x in PLACES["spots"]]
                for r in pool.map(one, rows):
                    print(json.dumps(r), file=c, flush=True)


PARTS = ("hold", "cal", "sweep", "shake", "side", "place")
# More block widths for the squeeze: between 20 and 40 mm it is not on a straight line, so the check only commits to the
# weaker or stronger neighbour there. An extra part per arm (--part widths); collect takes it in if it is there.
WIDTHS = (25, 30, 35, 50)


def part(folder, name, arm):
    """One slice of measure() for one arm, into FOLDER/NAME-ARM.jsonl. The same runs, cut so that each slice is one
    process for a few minutes."""
    holds, press, pull, far, sweep = todo()
    mine = lambda rows: [c for c in rows if c["body"] == arm]
    (folder / "grippers").write_text(f"{GRIPPERS}\n")
    with open(folder / f"{name}-{arm}.jsonl", "w") as f:
        put = lambda r: print(json.dumps(r), file=f, flush=True)
        if name == "hold":
            for args in holds:
                if args[0] == arm:
                    put(hold(args))
            for size, mu in HEAVY:
                put(heavy((arm, size, mu)))
        elif name == "widths":
            for size in WIDTHS:
                put(hold((arm, size, 0.1)))
        elif name == "cal":
            for kind, rows in (("press", press), ("pull", pull), ("far", far)):
                for c in mine(rows):
                    put(dict(kind=kind, **one(c)))
        elif name == "sweep":
            for c in mine(sweep):
                put(one(c))
        elif name in ("shake", "side"):
            for row in extra((arm,))[name == "side"]:
                put(dict(one({k: row[k] for k in ("body", "brain", "task", "seed", "settings")}), what=row["what"], sign=row.get("sign")))
        elif name == "place":
            for g in PLACES["gaps"]:
                for x in PLACES["spots"]:
                    put(one(dict(body=arm, brain="watch", task="peg", seed=0, settings=dict(gap=g, shift=x))))


def collect(folder):
    """Put the part files together as measure() would have written them. Every part of every arm must be there."""
    missing = [f"{name}-{arm}" for name in PARTS for arm in DRAWER_ARMS if not (folder / f"{name}-{arm}.jsonl").exists()]
    if missing:
        raise SystemExit("Not measured yet: " + ", ".join(missing))
    rows = {name: [json.loads(x) for arm in DRAWER_ARMS for x in (folder / f"{name}-{arm}.jsonl").read_text().splitlines()] for name in PARTS}
    write = lambda name, some: (folder / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in some))
    more = [json.loads(x) for arm in DRAWER_ARMS if (folder / f"widths-{arm}.jsonl").exists() for x in (folder / f"widths-{arm}.jsonl").read_text().splitlines()]
    write("cal", [r for r in rows["hold"] if r["kind"] == "hold"] + more + rows["cal"])
    write("heavy", [r for r in rows["hold"] if r["kind"] == "heavy"])
    for name in ("sweep", "shake", "side", "place"):
        write(name, rows[name])


def _span(marks):
    """The unbroken stretch of passes around zero error: (lowest, highest) error that passed, and the
    nearest failures either side. marks: [(error, passed)]."""
    marks = sorted(marks)
    errors = [e for e, _ in marks]
    start = min(range(len(marks)), key=lambda i: (not marks[i][1], abs(errors[i])))
    if not marks[start][1] or abs(errors[start]) > 1.5:
        return None      # it fails even with no error to speak of
    lo = hi = start
    while lo > 0 and marks[lo - 1][1]:
        lo -= 1
    while hi < len(marks) - 1 and marks[hi + 1][1]:
        hi += 1
    edge = lambda i, j: (errors[i] + errors[j]) / 2 if 0 <= j < len(marks) else errors[i]
    return [edge(lo, lo - 1), edge(hi, hi + 1)]


def drawer(out, cal, sweep):
    """Use the settled opening and the verdict. A rounded 150 mm can still fail the stop check."""
    for b in DRAWER_ARMS:
        pulls = dict(watch=[], routine=[])
        other = dict(watch=[], routine=[])       # [opening asked for, drag, load, settled opening, passed]
        far = []
        for r in cal:
            if r["kind"] not in ("pull", "far") or r["config"]["body"] != b:
                continue
            c = r["config"]
            s = c["settings"]
            opened = next(check["got"] for check in r["checks"] if check["key"] == "open")
            if r["kind"] == "pull" and s["open"] != 120:
                other[c["brain"]].append([s["open"], s["drag"], s["load"], opened, r["passed"]])
            elif r["kind"] == "pull":
                pulls[c["brain"]].append([s["drag"], s["load"], opened, r["passed"]])
            else:
                far.append([s["shift"], s["open"], s["drag"], s["load"], opened, r["passed"]])
        out["pull"][b], out["far"][b] = pulls, far
        if other["watch"]:
            out.setdefault("pull_at", {})[b] = other
        marks = [(-r["config"]["settings"]["shift"], r["passed"]) for r in sweep
                 if r["config"]["body"] == b and r["config"]["task"] == "drawer"]
        # Beyond the unbroken span a fingertip can sometimes still catch the end.
        passed = [x for x, ok in marks if ok]
        out["aim"]["drawer"][b] = dict(span=_span(marks), outer=[min(passed), max(passed)] if passed else None)


def _squeeze(cal, b):
    """N per finger that holds the heaviest block it kept (10 g above it: halfway to the first it dropped)."""
    return [[r["size"], round((r["heaviest"] + 10) / 1000 * G / (2 * r["mu"]), 1)]
            for r in cal if r["kind"] == "hold" and r["body"] == b and not r["top"] and r["mu"] == 0.1]


def _stronger(cal, heavy, b):
    """A hand can press harder on a heavier block than the slippery ones show. The largest such ratio seen for
    this arm, from the blocks at higher friction that it did drop: the check says 'will fail' only beyond it."""
    base = dict(_squeeze(cal, b))
    rows = [(r["size"], r["mu"], r["heaviest"]) for r in cal if r["kind"] == "hold" and r["body"] == b and not r["top"] and r["mu"] != 0.1]
    rows += [(size, mu, heaviest) for size, mu, heaviest, top in heavy.get(b, []) if not top]
    return round(max([1.0] + [(heaviest + 10) / 1000 * G / (2 * mu) / base[size] for size, mu, heaviest in rows if base.get(size)]), 2)


def _heavy(folder, arms):
    """The heaviest block kept when it cannot slide: [[width, friction, grams, True if it kept the heaviest tried]]."""
    rows = [json.loads(x) for x in (folder / "heavy.jsonl").read_text().splitlines()]
    return {b: [[r["size"], r["mu"], r["heaviest"], r["top"]] for r in rows if r["body"] == b] for b in arms}


def _grippers(folder):
    mark = folder / "grippers"
    return int(mark.read_text()) if mark.exists() else 1


def grip(folder):
    """Only the squeeze, from a measurement that may still be running: every hold and heavy run must be in."""
    cal = [r for r in map(json.loads, (folder / "cal.jsonl").read_text().splitlines()) if r["kind"] == "hold"]
    holds = todo()[0]
    heavy = _heavy(folder, DRAWER_ARMS)
    if len(cal) != len(holds) or any(len(heavy[b]) != len(HEAVY) for b in DRAWER_ARMS):
        raise ValueError(f"The squeeze runs are not all in yet: {len(cal)} of {len(holds)} holds, {sum(map(len, heavy.values()))} of {len(HEAVY) * len(DRAWER_ARMS)} heavy.")
    out = json.loads(MEASURED.read_text())
    for b in DRAWER_ARMS:
        out["squeeze"][b] = _squeeze(cal, b)
    out["heavy"], out["grippers"] = heavy, _grippers(folder)
    out["squeeze_up"] = {b: _stronger(cal, heavy, b) for b in DRAWER_ARMS}
    MEASURED.write_text(json.dumps(out, indent=1) + "\n")
    return dict(squeeze=out["squeeze"], squeeze_up=out["squeeze_up"], heavy=out["heavy"], grippers=out["grippers"])


def rework(folder, task=None):
    cal = [json.loads(x) for x in (folder / "cal.jsonl").read_text().splitlines()]
    sweep = [json.loads(x) for x in (folder / "sweep.jsonl").read_text().splitlines()]
    if task == "drawer":
        _, _, pulls, far, swept = todo(task)       # not `aim`: that is the button's function, used further down
        if len(cal) != len(pulls) + len(far) or len(sweep) != len(swept):
            raise ValueError("The drawer measurements are incomplete.")
        out = json.loads(MEASURED.read_text())
        drawer(out, cal, sweep)
        MEASURED.write_text(json.dumps(out, indent=1) + "\n")
        return out
    got = lambda r, key: next(c["got"] for c in r["checks"] if c["key"] == key)
    out = dict(about="Measured in the simulator by engine/measure.py. Not measurements of real arms.",
               squeeze={}, press={}, press_peak={}, pull={}, far={}, opening={},
               aim=dict(grasp={}, button={}, drawer={}, peg={}, stack={}),
               squeeze_slack=0.12, press_slack=0.4, pull_slack=1.5)
    arms = [b for b in BODIES if any(r["kind"] == "hold" and r["body"] == b for r in cal)]      # only the arms measured so far
    for b in arms:
        out["squeeze"][b] = _squeeze(cal, b)
        # The arm is told to go a little further in than asked (tasks/button.py, aim). Where the spring holds it short of that and of the stop, both push equally hard: that gives the
        # arm's stiffness. The hardest push is then read against what that stiffness gives at the place it got to, at the stop too.
        rows = [r for r in cal if r["kind"] == "press" and r["config"]["body"] == b]
        aimed, stop = lambda r: 1000 * aim(r["config"]["settings"]["travel"]), 1000 * USE["max_travel"]
        give = sorted(r["config"]["settings"]["spring"] * got(r, "depth") / (aimed(r) - got(r, "depth")) for r in rows if got(r, "depth") < min(stop, aimed(r)) - 0.05)
        out["press"][b] = round(give[len(give) // 2], 2)
        peak = sorted(got(r, "force") / (out["press"][b] * (aimed(r) - got(r, "depth"))) for r in rows if got(r, "depth") < aimed(r) - 0.05)
        out["press_peak"][b] = round(peak[len(peak) // 2], 3)
        by = defaultdict(list)
        for r in sweep:
            c, s = r["config"], r["config"]["settings"]
            if c["body"] == b:
                by[c["task"], s.get(dict(tray="size", peg="gap", stack="tol").get(c["task"]), 0)].append((-s["shift"], bool(r.get("passed"))))
        # the error is where the brain thinks it is minus where it is: minus the move
        # [width, lowest, highest error forgiven]. None, None: it did not take that block even where it expected it
        out["aim"]["grasp"][b] = [[size, *(_span(by["tray", size]) or (None, None))] for size in (20, 40, 65)]
        out["aim"]["peg"][b] = [[gap, *(_span(by["peg", gap]) or (0, 0))] for gap in (1, 2, 4, 8, 12)]
        out["aim"]["stack"][b] = [[tol, *(_span(by["stack", tol]) or (0, 0))] for tol in (3, 12, 20)]
        out["aim"]["button"][b] = _span(by["button", 0])
        # the widest block it could close around: where the forgiven error shrinks to nothing
        (s1, a1, b1), (s2, a2, b2) = out["aim"]["grasp"][b][1:]
        out["opening"][b] = round(s2 + (b2 - a2) * (s2 - s1) / ((b1 - a1) - (b2 - a2)))
    drawer(out, cal, sweep)
    # Peg, with the brain “Script, live tracking” and knows exactly where the hole is: did it go in, by how much
    # wider the hole is and where the hole stands. [[wider by, [[moved by, went in], ...]], ...]
    if (folder / "shake.jsonl").exists():
        # the watching brain under a camera that jumps: per arm and job, the largest jump at which all three
        # lucks still passed, and the smallest at which all three failed (None if never)
        rows = [json.loads(x) for x in (folder / "shake.jsonl").read_text().splitlines()]
        out["aim"]["shake"] = {}
        for b in arms:
            for t in JOBS:
                by = defaultdict(list)
                for r in rows:
                    if r["config"]["body"] == b and r["config"]["task"] == t:
                        by[r["config"]["settings"]["shake"]].append(bool(r.get("passed")))
                if by:
                    fine = 0
                    for sh in sorted(by):
                        if not all(by[sh]):
                            break
                        fine = sh
                    lost = next((sh for sh in sorted(by) if not any(by[sh]) and not any(any(by[x]) for x in by if x > sh)), None)
                    if lost == max(by):
                        lost = None     # three failed tries at the largest jump alone do not make it hopeless: a fourth has passed
                    out["aim"]["shake"].setdefault(b, {})[t] = [fine, lost]
    if (folder / "side.jsonl").exists():
        # how far off towards (+) or away from (-) the arm's far side the look-once brain can be: [[own setting, low, high]]
        rows = [json.loads(x) for x in (folder / "side.jsonl").read_text().splitlines()]
        out["aim"]["side"] = {}
        for b in arms:
            for t in ("tray", "button", "drawer"):
                by = defaultdict(list)
                for r in rows:
                    c = r["config"]
                    if c["body"] == b and c["task"] == t:
                        by[c["settings"].get("size", 0)].append((r["sign"] * c["settings"]["blur"], bool(r.get("passed"))))
                spans = [[size, *span] for size, marks in sorted(by.items()) for span in [_span(marks)] if span]
                if spans:
                    out["aim"]["side"].setdefault(b, {})[t] = spans
            # Drawer: a fixed pull from where the brain believes the handle is ends short or long by that error.
            # The unbroken stretch of errors around zero over which the opening followed that within 2 mm.
            ends = {r["sign"] * r["config"]["settings"]["blur"]: got(r, "open") for r in rows
                    if r["config"]["body"] == b and r["config"]["task"] == "drawer" and not r.get("error")}
            if 0 in ends:
                straight = lambda x: x in ends and abs(ends[x] - (ends[0] - x)) <= 2
                low = high = 0
                while straight(low - 3):
                    low -= 3
                while straight(high + 3):
                    high += 3
                out.setdefault("pull_side", {})[b] = [low, high]
    if (folder / "heavy.jsonl").exists():
        out["heavy"] = _heavy(folder, arms)
        out["squeeze_up"] = {b: _stronger(cal, out["heavy"], b) for b in arms}
    if (folder / "place.jsonl").exists():
        rows = [json.loads(x) for x in (folder / "place.jsonl").read_text().splitlines()]
        out["aim"]["place"] = {}
        for b in arms:
            table = defaultdict(list)
            for r in rows:
                if r["config"]["body"] == b:
                    table[r["config"]["settings"]["gap"]].append([r["config"]["settings"]["shift"], bool(r.get("passed"))])
            if table:
                out["aim"]["place"][b] = [[gap, sorted(marks)] for gap, marks in sorted(table.items())]
    limits = Path(__file__).parent / "limits.json"      # the widest block each gripper closed around from above (engine/limits.py)
    if limits.exists():
        out["opening"] = {b: row["around_mm"] for b, row in json.loads(limits.read_text())["arms"].items()}
    out["grippers"] = _grippers(folder)     # the check only trusts the squeeze when this matches bodies.GRIPPERS
    if MEASURED.exists():       # parts other scripts measure stay as they are
        for key, value in json.loads(MEASURED.read_text()).items():
            out.setdefault(key, value)
    MEASURED.write_text(json.dumps(out, indent=1) + "\n")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--task", choices=["drawer"])
    parser.add_argument("--again", action="store_true")
    parser.add_argument("--grip", action="store_true")
    parser.add_argument("--part", choices=PARTS + ("widths",))
    parser.add_argument("--arm", choices=DRAWER_ARMS)
    parser.add_argument("--collect", action="store_true")
    args = parser.parse_args()
    if args.part:
        args.folder.mkdir(parents=True, exist_ok=True)
        raise SystemExit(part(args.folder, args.part, args.arm))
    if args.collect:
        collect(args.folder)
        args.again = True
    if args.grip:
        raise SystemExit(print(json.dumps(grip(args.folder), indent=1)))
    folder = args.folder / args.task if args.task else args.folder
    folder.mkdir(parents=True, exist_ok=True)
    if not args.again:
        measure(folder, args.task)
    print(json.dumps(rework(folder, args.task), indent=1))
