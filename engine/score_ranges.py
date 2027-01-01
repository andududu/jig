"""Is the check right about how far a range holds? Draw jobs with ranges, take what it says about each
("nothing stops it up to 780 g", "above 1040 g it will fail") and run exactly those values.

    python -m engine.score_ranges truth/ranges/panda.jsonl --arm panda --seed 500 --n 30      draw and run
    python -m engine.score_ranges truth/ranges/*.jsonl                                       count

It said nothing stops it at a value and the run there fails: wrong. It said it will fail from a value on
and the run there passes: wrong. In between it said too close to call, and one run in the middle of that
stretch is kept to see how it is split. Everything is simulated, one run after the other.
"""
import argparse
import json
import os
import random
import runpy
import sys
from contextlib import nullcontext
from pathlib import Path

from . import job as jobfile
from .check_job import MEASURED, check_text
from .run import clean, fields, run

BRAINS = ("routine", "glance", "watch")


def case(rng, arm):
    """One job with ranges on what the block weighs and how slippery it is, wide enough that an edge often lies inside."""
    task = rng.choice(("tray", "tray", "stack"))
    known = {f[0]: f for f in fields(task)}
    settings = dict(size=rng.choice((25, 30, 40, 50, 60, 70)), shift=rng.choice((-40, -20, 0, 20, 40, 60)))
    low = rng.choice((60, 100, 200, 400))
    survive = dict(mass=(low, rng.choice((800, 1500, 2500, 4000))))
    settings["mass"] = low
    if "grip" in known:
        top = rng.choice((0.3, 0.5, 0.8, 1.2))
        survive["grip"] = (rng.choice((0.1, 0.1, 0.15, 0.2)), top)
        settings["grip"] = top
    inside = lambda key, v: min(known[key][4], max(known[key][3], v))       # each job has its own limits
    settings = {k: inside(k, v) for k, v in settings.items()}
    survive = {k: (inside(k, a), inside(k, b)) for k, (a, b) in survive.items()}
    config = clean(dict(body=arm, brain=rng.choice(BRAINS), task=task, seed=rng.randrange(1000), settings=settings))
    return config, survive


def claims(config, survive):
    """What the check says about the ranges, as values to run: [(claim, settings)] with claim sure, fails or between."""
    found = check_text(jobfile.write(config, survive=survive, seeds=1))
    if any(p["level"] != "note" and p["kind"] != "survive" for p in found["problems"]):
        return None      # not fine as written: nothing is said about the ranges
    out = []
    for e in getattr(found["job"], "edges", []):
        at = lambda v: {**config["settings"], **e["at"], e["key"]: v}
        out.append(("sure", e["key"], at(e["sure"])))
        if e["fails"] is not None:
            out.append(("fails", e["key"], at(e["fails"])))
        end = e["fails"] if e["fails"] is not None else e["near"]
        if abs(end - e["sure"]) > 1e-9:
            out.append(("between", e["key"], at(round((e["sure"] + end) / 2, 4))))
    return out


def draw(path, arm, seed, n):
    rng = random.Random(f"{arm} {seed}")
    slots = os.environ.get("ENGINE_SLOTS")
    slot = runpy.run_path(slots)["slot"] if slots else nullcontext
    made = tried = 0
    with slot(), open(path, "a") as f:
        while made < n and tried < 20 * n:
            tried += 1
            config, survive = case(rng, arm)
            todo = claims(config, survive)
            if not todo:
                continue        # the check has nothing against these ranges, or the job isn't fine as written
            made += 1
            seen = set()
            for claim, key, settings in todo:
                c = clean(dict(config, settings=settings))
                mark = (claim, json.dumps(c["settings"], sort_keys=True))
                if mark in seen:
                    continue
                seen.add(mark)
                r = run(c, False)
                f.write(json.dumps(dict(claim=claim, key=key, config=c, survive=survive, passed=r["passed"], tries=r.get("tries"), drops=r.get("drops"), why=r.get("why", ""), grippers=r.get("grippers"))) + "\n")
                f.flush()
    print(f"{path}: {made} jobs with something said about their ranges, of {tried} drawn")


def count(paths):
    rows = [json.loads(x) for p in paths for x in open(p)]
    for claim, said, wrong in (("sure", "nothing stops it here", lambda r: not r["passed"]), ("fails", "will fail from here on", lambda r: r["passed"])):
        some = [r for r in rows if r["claim"] == claim]
        bad = [r for r in some if wrong(r)]
        unclean = [r for r in some if r["passed"] and ((r.get("tries") or 1) > 1 or r.get("drops"))]
        print(f"said {said}: {len(some)} runs, {len(bad)} wrong" + (f"; {len(unclean)} of the passes needed a second try or dropped the block on the way" if claim == "sure" else ""))
        for r in bad[:12]:
            s = r["config"]["settings"]
            print(f"    {r['config']['body']} {r['config']['brain']} {r['config']['task']} size {s['size']:g} mass {s['mass']:g} grip {s.get('grip', '-')} shift {s['shift']:g} seed {r['config']['seed']}: {r['why'] or 'passed'}")
    some = [r for r in rows if r["claim"] == "between"]
    print(f"said too close to call (run in the middle of that stretch): {len(some)} runs, {sum(r['passed'] for r in some)} passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, nargs="+")
    parser.add_argument("--arm", choices=sorted(MEASURED["squeeze"]))
    parser.add_argument("--seed", type=int, default=500)
    parser.add_argument("--n", type=int, default=30)
    args = parser.parse_args()
    if args.arm:
        args.file[0].parent.mkdir(parents=True, exist_ok=True)
        draw(args.file[0], args.arm, args.seed, args.n)
    else:
        count(args.file)
