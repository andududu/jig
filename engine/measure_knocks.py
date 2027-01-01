"""Measure, in the simulator, what a knock does when it comes at another moment than 0.6 s, and what the small
hands hold between the few weights and frictions tried so far.

    python -m engine.measure_knocks FOLDER --part watch --arm panda     one part for one arm: one process, a few minutes
    python -m engine.measure_knocks FOLDER --part hold --arm allegro
    python -m engine.measure_knocks FOLDER --part watch --arm panda --other tray     the same knocks with another part
    python -m engine.measure_knocks FOLDER                              what is in FOLDER so far
    python -m engine.measure_knocks --list                              the parts and how many runs each has

Each part writes FOLDER/PART-ARM.jsonl, one run per line.

- routine, glance, watch (the five arms): the five jobs with that brain, the thing knocked 20, 40 or 60 mm either way at
  0.2, 1, 1.5, 2, 3, 4, 5 and 6 s. Nothing else is changed and the thing starts in its usual spot. Every rule about
  knocks so far was measured with the knock at 0.6 s, before the hand goes down; later the hand may be on its way down,
  holding the thing, or done.
- hold (the SO-ARM100, the Allegro hand and the G1): the heaviest block the hand takes to the tray, by halving to 20 g,
  at friction 0.1, 0.2, 0.3 and 0.5, for blocks 30, 40 and 50 mm wide. Their tables so far have each setting on its
  own: weights at the usual friction, frictions at the usual weight.

Everything here is simulated. These are raw runs: no rule of the check reads them yet.
"""
import argparse
import json
import os
import runpy
import sys
from contextlib import nullcontext
from pathlib import Path

from .measure import DRAWER_ARMS as ARMS
from .measure_shapes import go, heaviest
from .run import TASKS

JOBS = ("tray", "stack", "button", "drawer", "peg")
KNOCKS, TIMES = (-60, -40, -20, 20, 40, 60), (0.2, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0)
HANDS = ("so100", "allegro", "g1")
BRAINS = ("routine", "glance", "watch")
PARTS = BRAINS + ("hold",)


# The knocks above were measured with each job's usual part. The same knocks from 1.5 s on with one of the job's own
# settings changed at a time, towards both ends of its range (--other GROUP): does the moment from which a knock no
# longer matters hold for another part? The first run of each is the changed job without a knock.
OTHER = dict(
    tray=("tray", [("300 g", dict(mass=300)), ("1 kg", dict(mass=1000)), ("2 kg", dict(mass=2000)), ("friction 0.3", dict(grip=0.3)), ("friction 1.5", dict(grip=1.5)),
                   ("25 wide", dict(size=25)), ("60 wide", dict(size=60)), ("80 wide", dict(size=80))]),
    trayshape=("tray", [("cylinder", dict(shape=1)), ("80 deep", dict(depth=80)), ("120 deep", dict(depth=120)), ("20 high", dict(height=20)), ("70 high", dict(height=70))]),
    stack=("stack", [("20 g", dict(mass=20)), ("1 kg", dict(mass=1000)), ("allowed 5 off", dict(tol=5)), ("allowed 20 off", dict(tol=20)), ("30 wide", dict(size=30)), ("60 wide", dict(size=60))]),
    button=("button", [("travel 0.5", dict(travel=0.5)), ("travel 2.2", dict(travel=2.2)), ("spring 0.2", dict(spring=0.2)), ("spring 2", dict(spring=2.0)), ("most 10", dict(most=10))]),
    drawer=("drawer", [("open 60", dict(open=60)), ("open 150", dict(open=150)), ("drag 20", dict(drag=20)), ("load 2 kg", dict(load=2000))]),
    peg=("peg", [("gap 2", dict(gap=2)), ("gap 8", dict(gap=8)), ("depth 12", dict(depth=12)), ("depth 33", dict(depth=33))]))


def plan(part, arm, shift=0, other=""):
    """[("run", what, config) or ("hold", what, settings)]. shift: where the thing starts, mm from its usual spot."""
    if other:
        task, changes = OTHER[other]
        c = lambda s: dict(body=arm, brain=part, task=task, seed=0, settings=dict(shift=0, **s))
        return [x for name, s in changes for x in
                [("run", f"{task}, {name}: no knock", c(s))] + [("run", f"{task}, {name}: knocked {k} at {at} s", c(dict(s, knock=k, knock_at=at))) for at in TIMES[2:] for k in KNOCKS]]
    if part == "hold":
        return [("hold", f"block {size} wide, friction {mu}", dict(size=size, grip=mu)) for mu in (0.1, 0.2, 0.3, 0.5) for size in (30, 40, 50)]
    return [("run", f"{task}: knocked {k} at {at} s", dict(body=arm, brain=part, task=task, seed=0, settings=dict(shift=shift, knock=k, knock_at=at)))
            for task in JOBS if TASKS[task].MOVES for at in TIMES for k in KNOCKS]


def arms(part):
    return HANDS if part == "hold" else ARMS


def measure(folder, name, arm, shift=0, other=""):
    """shift: the same knocks with the thing starting that far from its usual spot, into FOLDER/NAME+SHIFT-ARM.jsonl.
    The arm then gets to it earlier or later, so the moment from which a knock no longer matters may move.
    other: the knocks with one of the job's own settings changed at a time, into FOLDER/NAME~OTHER-ARM.jsonl."""
    folder.mkdir(parents=True, exist_ok=True)
    slots = os.environ.get("ENGINE_SLOTS")      # a slot.py that shares this computer; the work queue holds one already
    slot = runpy.run_path(slots)["slot"] if slots and not os.environ.get("ENGINE_SLOT_HELD") else nullcontext
    with slot(), open(folder / (f"{name}~{other}-{arm}.jsonl" if other else f"{name}-{arm}.jsonl" if not shift else f"{name}{shift:+d}-{arm}.jsonl"), "w") as f:
        put = lambda r: print(json.dumps(r), file=f, flush=True)
        for kind, what, x in plan(name, arm, shift, other):
            if kind == "hold":
                heaviest(put, arm, what, x)
            else:
                put(dict(what=what, **go(x)))


def report(folder):
    """Per part and arm: for each job and moment, the knocks that were survived; and the heaviest weights found."""
    for name in PARTS:
        for arm in arms(name):
            path = folder / f"{name}-{arm}.jsonl"
            if not path.exists():
                continue
            rows = [json.loads(x) for x in path.read_text().splitlines()]
            runs, holds = [r for r in rows if "config" in r], [r for r in rows if r.get("kind") == "hold"]
            want = plan(name, arm)
            done = len(holds) == sum(k == "hold" for k, *_ in want) and len(runs) >= sum(k == "run" for k, *_ in want)
            broke = [r for r in runs if "error" in r]
            print(f"{name:<8}{arm:<8} {'done' if done else 'part'}  {len(runs)} runs, {sum(1 for r in runs if r.get('passed'))} passed, {len(broke)} broke")
            for r in holds:
                print(f"    {r['what']}: " + ("%d g or more" % r["heaviest"] if r["top"] else "%d g" % r["heaviest"] if r["heaviest"] else "none of 20, 100, 300 and 1000 g"))
            if name != "hold":
                for task in JOBS:
                    mine = [r for r in runs if "error" not in r and r["config"]["task"] == task]
                    if mine:
                        said = lambda at: "".join("x" if r["passed"] else "." for r in sorted(mine, key=lambda r: r["config"]["settings"]["knock"]) if r["config"]["settings"]["knock_at"] == at)
                        print(f"    {task:<7}" + "  ".join(f"{at:g}s {said(at)}" for at in TIMES) + "     (x passed; knocks -60 to 60 mm)")
            for text in sorted({r["error"] for r in broke}):
                print("    broke:", text)


OUT = Path(__file__).with_name("measured_hands.json")


TIMED = Path(__file__).with_name("measured_knocks.json")


STARTS = (-100, -60, 60, 100)     # mm from the usual spot the knocks were also measured at (--shift)


def collect_knocks(folder, commit=""):
    """What the check reads about knocks at other moments: measured_knocks.json. Per brain, arm and job, for each moment
    [seconds, the largest knock up to which every knock passed (0 if even 20 mm failed), the smallest knock from which
    every knock failed (null if the largest passed)], and whether 0.2 s and 1 s came out alike knock for knock, which
    is the stretch the usual knock at 0.6 s lies in.
    For the brains that look, the same was measured with the thing starting 60 and 100 mm either side of its usual
    spot, because the arm then gets to it earlier or later. Each figure is the worst of the five starts: `moved` says
    so. The brain that never looks moves the same way wherever the thing is, so its table is the usual spot's alone."""
    out = dict(commit=commit, knocks=sorted({abs(k) for k in KNOCKS}), when={})
    sizes = out["knocks"]

    def read(brain, arm, shift):
        path = folder / (f"{brain}-{arm}.jsonl" if not shift else f"{brain}{shift:+d}-{arm}.jsonl")
        if not path.exists():
            return None
        rows = [json.loads(x) for x in path.read_text().splitlines()]
        out.setdefault("grippers", min(r["grippers"] for r in rows if "error" not in r))
        return {(r["config"]["task"], r["config"]["settings"]["knock_at"], r["config"]["settings"]["knock"]): r["passed"] for r in rows if "error" not in r}

    for brain in BRAINS:
        for arm in ARMS:
            starts = {0: read(brain, arm, 0)}
            if brain != "routine":
                starts.update({x: read(brain, arm, x) for x in STARTS})
            moved = all(v is not None for v in starts.values()) and len(starts) > 1
            if not moved:
                starts = {0: starts[0]}
            for task in JOBS:
                if any(len([k for k in marks if k[0] == task]) < len(TIMES) * len(KNOCKS) for marks in starts.values()):
                    continue
                table = []
                for at in TIMES:
                    ok = lambda marks, size: marks[task, at, size] and marks[task, at, -size]
                    safe = min(max([size for size in sizes if all(ok(marks, x) for x in sizes if x <= size)], default=0) for marks in starts.values())
                    each = [min([size for size in sizes if not any(marks[task, at, x] or marks[task, at, -x] for x in sizes if x >= size)], default=None) for marks in starts.values()]
                    table.append([at, safe, None if None in each else max(each)])
                alike = all(marks[task, TIMES[0], k] == marks[task, TIMES[1], k] for marks in starts.values() for k in KNOCKS)
                out["when"].setdefault(brain, {}).setdefault(arm, {})[task] = dict(early=alike, moved=moved, at=table)
    # With another part (--other): per brain, arm and job [setting, value, [[seconds, safe, fails] from 1.5 s on]], one
    # setting changed at a time, the thing in its usual spot. Left out where the changed job fails without any knock.
    for brain in BRAINS:
        for arm in ARMS:
            for group, (task, changes) in OTHER.items():
                path = folder / f"{brain}~{group}-{arm}.jsonl"
                if not path.exists():
                    continue
                rows = [json.loads(x) for x in path.read_text().splitlines()]
                for _, change in changes:
                    (key, value), = change.items()
                    mine = [r for r in rows if "error" not in r and r["config"]["settings"].get(key) == value]
                    still = [r for r in mine if not r["config"]["settings"].get("knock")]
                    marks = {(r["config"]["settings"]["knock_at"], r["config"]["settings"]["knock"]): r["passed"] for r in mine if r["config"]["settings"].get("knock")}
                    if not still or not still[0]["passed"] or len(marks) < len(TIMES[2:]) * len(KNOCKS):
                        continue
                    table = []
                    for at in TIMES[2:]:
                        safe = max([size for size in sizes if all(marks[at, x] and marks[at, -x] for x in sizes if x <= size)], default=0)
                        fails = min([size for size in sizes if not any(marks[at, x] or marks[at, -x] for x in sizes if x >= size)], default=None)
                        table.append([at, safe, fails])
                    out.setdefault("other", {}).setdefault(brain, {}).setdefault(arm, {}).setdefault(task, []).append([key, value, table])
    TIMED.write_text(json.dumps(out) + "\n")
    return out


def collect(folder, commit=""):
    """What the check reads from the hands' weighing: measured_hands.json, per hand [width mm, friction, heaviest g kept,
    whether that was the heaviest tried]."""
    collect_knocks(folder, commit)
    out = dict(commit=commit, hold={})
    for arm in HANDS:
        rows = [json.loads(x) for x in (folder / f"hold-{arm}.jsonl").read_text().splitlines()]
        out.setdefault("grippers", min(r["grippers"] for r in rows if "config" in r and "error" not in r))
        out["hold"][arm] = [[r["settings"]["size"], r["settings"]["grip"], r["heaviest"], r["top"]] for r in rows if r.get("kind") == "hold"]
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("--part", choices=PARTS)
    parser.add_argument("--arm", choices=ARMS + HANDS)
    parser.add_argument("--shift", type=int, default=0, help="for the knock parts: start the thing this many mm from its usual spot")
    parser.add_argument("--other", choices=tuple(OTHER), help="for the knock parts: the knocks from 1.5 s on with one of this job's own settings changed at a time")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--collect", metavar="COMMIT", help="put the hands' weights together as measured_hands.json; COMMIT is the engine they ran on")
    args = parser.parse_args()
    if args.collect:
        print(json.dumps(collect(args.folder, args.collect)))
    elif args.list:
        for name in PARTS:
            todo = plan(name, arms(name)[0])
            runs, holds = sum(k == "run" for k, *_ in todo), sum(k == "hold" for k, *_ in todo)
            print(f"{name:<8} {', '.join(arms(name))}: " + (f"{runs} runs" if runs else f"{holds} weights by halving (about {holds * 10} runs)"))
    elif not args.folder:
        sys.exit("Name the folder the runs go to.")
    elif args.part:
        if args.arm not in arms(args.part):
            sys.exit(f"For {args.part} name one of these with --arm: {', '.join(arms(args.part))}.")
        measure(args.folder, args.part, args.arm, args.shift if args.part != "hold" else 0, args.other if args.part != "hold" else "")
    else:
        report(args.folder)
