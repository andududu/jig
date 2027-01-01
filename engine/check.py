"""Try every body and brain on some jobs, a few times each, and print the scores.

    python -m engine.check                 all jobs
    python -m engine.check tray peg        just these
    python -m engine.check tray xarm7      one job on one arm
    python -m engine.check --physics       same runs at half the time step: does the result still hold?
    python -m engine.check --settings      turn each setting from low to high and see if the result ever changes
"""
import sys

from .brains import EVERY as BRAINS, knows
from .run import BODIES, TASKS, fields
from .share import pool as workers, queued

CASES = [dict(shift=0), dict(shift=60), dict(shift=-60), dict(shift=0, knock=40)]


def one(args):
    body, brain, task, case = args
    try:
        return args, queued(dict(body=body, brain=brain, task=task, settings=case))["passed"]
    except Exception as e:
        return args, f"{type(e).__name__}: {e}"


def sweep(tasks, pool):
    """A setting that never changes the result is worth a second look."""
    todo = []
    for t in tasks:
        for key, _, _, low, high, step, _ in fields(t):
            values = sorted({round(low + round((high - low) * i / 5 / step) * step, 4) for i in range(6)})
            todo += [(b, "watch", t, {key: v}) for b in ("panda", "ur5e") for v in values]
        todo += [(b, "watch", t, dict(p)) for b in BODIES for _, p in TASKS[t].PRESETS]
    got = {(a[0], a[2], str(a[3])): r for a, r in pool.map(one, todo, chunksize=4)}
    mark = lambda r: "?" if isinstance(r, str) else "P" if r else "."
    print("Script, live tracking, one setting at a time from low to high, the rest standard. P passed, . failed\n")
    for t in tasks:
        for key, label, *_ in fields(t):
            rows = {b: "".join(mark(got[b, t, str(c)]) for x, _, u, c in todo if (x, u) == (b, t) and list(c) == [key]) for b in ("panda", "ur5e")}
            flat = all(set(v) == {"P"} for v in rows.values())
            print(f"{t:<8}{label:<42}" + "  ".join(f"{b} {v}" for b, v in rows.items()) + ("   passes throughout" if flat else ""))
        for name, p in TASKS[t].PRESETS:
            print(f"{t:<8}preset: {name:<34}" + "  ".join(f"{b} {mark(got[b, t, str(dict(p))])}" for b in BODIES))


def step(args):
    from .run import DT
    body, brain, task, dt = args
    r = queued(dict(body=body, brain=brain, task=task), dt=DT * dt)
    return args, r["passed"], {c["key"]: (c["got"], c["limit"]) for c in r["checks"] if c["unit"] != "contacts"}


def physics(tasks, bodies, pool):
    """If halving the time step changes the answer, the answer came from the simulator and not from the job."""
    todo = [(b, r, t, dt) for t in tasks for b in bodies for r in ("routine", "watch") for dt in (1, 0.5)]
    got = {a: (p, v) for a, p, v in pool.map(step, todo)}
    changed = 0
    for b, r, t, dt in todo:
        if dt == 1:
            (p, v), (q, w) = got[b, r, t, 1], got[b, r, t, 0.5]
            far = [f"{k} {v[k][0]:g} then {w[k][0]:g} (limit {v[k][1]:g})" for k in v if abs(v[k][0] - w[k][0]) > 0.1 * max(v[k][1], 1)] if p and q else []
            if p != q or far:
                changed += p != q
                print(f"{t:<8}{b:<8}{r:<9}" + ("RESULT CHANGES  " if p != q else "same result, readings differ: ") + ", ".join(far))
    print(f"{changed} of {len(todo) // 2} results change at half the time step")


if __name__ == "__main__":
    if "--physics" in sys.argv:
        with workers() as pool:
            physics([a for a in sys.argv[1:] if a in TASKS] or list(TASKS), [a for a in sys.argv[1:] if a in BODIES] or list(BODIES), pool)
        sys.exit()
    if "--settings" in sys.argv:
        with workers() as pool:
            sweep([a for a in sys.argv[1:] if a != "--settings"] or list(TASKS), pool)
        sys.exit()
    tasks = [a for a in sys.argv[1:] if a in TASKS] or list(TASKS)
    bodies = [a for a in sys.argv[1:] if a in BODIES] or list(BODIES)
    brains = [a for a in sys.argv[1:] if a in BRAINS] or list(BRAINS)
    todo = [(b, r, t, c) for t in tasks for b in bodies for r in brains if knows(r, t) for c in CASES]
    with workers() as pool:
        got = list(pool.map(one, todo, chunksize=4))
    broken = [(a, r) for a, r in got if isinstance(r, str)]
    print(f"passes out of {len(CASES)}: usual spot, 60 mm left, 60 mm right, knocked 40 mm")
    for t in tasks:
        print(f"\n{t:<12}" + "".join(f"{r:>12}" for r in brains))
        for b in bodies:
            print(f"  {b:<10}" + "".join(f"{sum(p is True for a, p in got if a[:3] == (b, r, t)):>12}" for r in brains))
    for a, r in broken:
        print("BROKEN", *a, r)
    sys.exit(bool(broken))
