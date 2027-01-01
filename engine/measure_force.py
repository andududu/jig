"""How much does a gripper hold when its force is set away from the usual? Measured in the simulator.

    python -m engine.measure_force truth/force/panda.jsonl --arm panda     the runs, a few minutes, one process
    python -m engine.measure_force truth/force/*.jsonl                     what came of it, against a straight line
    python -m engine.measure_force truth/force/*.jsonl --collect           the same, and kept in measured_force.json for the check

For the grippers whose maker gives a range (bodies.grip_force), at the low end, the high end and halfway between the
usual and each: the heaviest block of friction 0.1 the hand still carries to the tray, for blocks 20, 40 and 65 mm wide.
The check takes the squeeze in proportion to the force set. The second command says how far off that is.
"""
import argparse
import json
import os
import runpy
from contextlib import nullcontext
from pathlib import Path

from .bodies import grip_force
from .check_job import G, MEASURED, _between
from .run import clean, run

SIZES, MU, TOP = (20, 40, 65), 0.1, 4000
OUT = Path(__file__).with_name("measured_force.json")


def forces(arm):
    known = grip_force(arm)
    now, low, high = known["now"], known["low"], known["high"]
    return [low, round((low + now) / 2, 1), round((now + high) / 2, 1), high]


def heaviest(arm, size, force):
    """The heaviest block (to 20 g) this hand takes to the tray at this force, by halving. None if it drops even the lightest."""
    def holds(mass):
        config = clean(dict(body=arm, brain="watch", task="tray", force=force, settings=dict(size=size, mass=mass, grip=MU, shift=0)))
        return run(config, False)["passed"]
    low, high = 20, TOP
    if not holds(low):
        return None
    if holds(high):
        return high
    while high - low > 20:
        mid = round((low + high) / 40) * 20
        low, high = (mid, high) if holds(mid) else (low, mid)
    return low


def measure(path, arm):
    slots = os.environ.get("ENGINE_SLOTS")
    slot = runpy.run_path(slots)["slot"] if slots else nullcontext
    with slot(), open(path, "a") as f:
        for force in forces(arm):
            for size in SIZES:
                f.write(json.dumps(dict(body=arm, force=force, size=size, mu=MU, heaviest=heaviest(arm, size, force))) + "\n")
                f.flush()


def report(paths):
    rows = [json.loads(x) for p in paths for x in open(p)]
    worst = 0
    for r in rows:
        if r["heaviest"] in (None, TOP):
            print(f"{r['body']:6} {r['force']:6g} N  {r['size']:3} mm  {'drops even 20 g' if r['heaviest'] is None else 'keeps 4 kg, no limit found'}")
            continue
        got = r["heaviest"] / 1000 * G / (2 * r["mu"])       # what each finger must have pressed with to hold that
        line = _between(MEASURED["squeeze"][r["body"]], r["size"]) * r["force"] / grip_force(r["body"])["now"]
        off = (got - line) / line
        worst = max(worst, abs(off))
        print(f"{r['body']:6} {r['force']:6g} N  {r['size']:3} mm  holds {r['heaviest']:5g} g = {got:6.1f} N a finger; in proportion {line:6.1f} N; {off:+.0%}")
    print(f"furthest from proportion: {worst:.0%}")


def collect(paths):
    """What each finger must have pressed with to hold the heaviest block kept (10 g above it: halfway to the first it
    dropped), per arm as [force set, block width, N, kept the heaviest block tried]. Simulated, not real grippers."""
    from .bodies import GRIPPERS
    rows = [json.loads(x) for p in paths for x in open(p)]
    out = dict(about="Holds at grip forces other than the usual, measured in the simulator by engine/measure_force.py. Not measurements of real grippers.",
               grippers=GRIPPERS, squeeze_at={})
    for r in rows:
        kept = r["heaviest"] or 0
        out["squeeze_at"].setdefault(r["body"], []).append([r["force"], r["size"], round((kept + 10 * bool(kept) * (kept < TOP)) / 1000 * G / (2 * r["mu"]), 1), kept >= TOP])
    OUT.write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", action="store_true")
    parser.add_argument("file", type=Path, nargs="+")
    parser.add_argument("--arm", choices=[b for b in MEASURED["squeeze"] if "low" in (grip_force(b) or {})])
    args = parser.parse_args()
    if args.arm:
        args.file[0].parent.mkdir(parents=True, exist_ok=True)
        measure(args.file[0], args.arm)
    else:
        report(args.file)
        if args.collect:
            collect(args.file)
