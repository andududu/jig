"""Every job in every simulator, one start each, as a table: where the simulators agree and where they don't.

    python -B -m engine.sims.every                 the Panda on every job
    python -B -m engine.sims.every ur5e tray peg   one arm on some jobs
    python -B -m engine.sims.every --json out.json also keep the verdicts and readings in a file
    python -B -m engine.sims.every --json out.json --only mujoco    run one simulator again, keep the file's other columns
    python -B -m engine.sims.every scoop mug --json out.json --only drake    the same for some jobs

One run at a time. The brain is the one that keeps looking and the thing is in its usual spot.
"""
import json
import sys

from ..run import BODIES, GRIPPERS, TASKS, run
from . import SIMS


def one(body, job, sim):
    """A verdict and the readings, or the reason there are none."""
    try:
        r = run(dict(body=body, brain="watch", task=job, sim=sim, settings=dict(shift=0)), record=False)
    except Exception as e:      # a simulator that cannot build the job says so in plain words
        return "cannot run", str(e), {}
    return ("pass" if r["passed"] else "fail"), r["why"], {c["key"]: (c["got"], c["unit"]) for c in r["checks"]}


if __name__ == "__main__":
    body = next((a for a in sys.argv[1:] if a in BODIES), "panda")
    jobs = [a for a in sys.argv[1:] if a in TASKS] or list(TASKS)
    keep = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    kept = dict(body=body, grippers=GRIPPERS, sims={k: v["name"] for k, v in SIMS.items()}, jobs={})
    if only:
        # Use this only when the change cannot reach the other simulators, and check that it did not.
        kept = json.load(open(keep))
        if kept["body"] != body or kept.get("grippers") != GRIPPERS or list(kept["sims"]) != list(SIMS):
            sys.exit("This file is for another arm, other gripper settings or other simulators. Run it whole.")
        jobs = [j for j in kept["jobs"] if j in sys.argv[1:]] or list(kept["jobs"])
    print(f"{BODIES[body]['name']}. " + " / ".join(v["name"] for v in SIMS.values()))
    for job in jobs:
        old = kept["jobs"].get(job, {})
        got = [one(body, job, sim) if only in (None, sim) else (old[sim]["verdict"], old[sim]["why"], {k: tuple(v) for k, v in old[sim]["readings"].items()})
               for sim in SIMS]
        kept["jobs"][job] = dict(name=TASKS[job].name, **{sim: dict(verdict=g[0], why=g[1], readings=g[2]) for sim, g in zip(SIMS, got)})
        if keep:
            json.dump(kept, open(keep, "w"), indent=1)
        same = len({g[0] for g in got}) == 1
        print(f"\n{TASKS[job].name}: " + " / ".join(g[0] for g in got) + ("" if same else "   <- they disagree"), flush=True)
        for key in got[0][2]:
            unit = got[0][2][key][1]
            print(f"    {key:<10}" + " / ".join(f"{g[2][key][0]:g}" if key in g[2] else "-" for g in got) + f" {unit}")
        for sim, g in zip(SIMS.values(), got):
            if g[0] != "pass":
                print(f"    {sim['name']}: {g[1]}")
