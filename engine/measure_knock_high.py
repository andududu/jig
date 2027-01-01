"""From which `knock_high` on does the knock come at all?

    python -m engine.measure_knock_high RUNS ROBOT ...      measure: one process, one robot and job after the other; RUNS is a file, one run per line
    python -m engine.measure_knock_high RUNS --collect COMMIT   what the check reads from it: measured_knock_high.json

A knock set by the hand's height comes when the hand is that near above the thing. Where the hand never gets that near
the knock never comes, and the run says nothing about surviving one (the verdict says so afterwards; the check before a
run says it from this table). For each robot, job and script, usual settings, the thing in its usual spot, a knock of
5 mm: the lowest height (of the page's steps, 5 to 200 mm) at which the knock came, found by halving. Then that height
and the step below it from 60 mm either side, to see that the answer does not move with the start."""
import json
import sys
from pathlib import Path

from . import run as engine
from .bodies import GRIPPERS
from .run import BODIES, TASKS, clean, lacks

OUT = Path(__file__).with_name("measured_knock_high.json")


def collect(path, commit=""):
    """measured_knock_high.json: arm -> job -> script -> the lowest height in mm at which the knock came (0 if it never
    came up to 200 mm). A job and script are only in it if the halving is whole and the two starts 60 mm aside gave the
    same answer at that height and the step below it."""
    rows = [json.loads(line) for line in open(path)]
    seen = {(r["body"], r["task"], r["brain"], r["shift"], r["high"]): r for r in rows if "error" not in r}
    comes = lambda key: seen[key]["knocked"] is not None if key in seen else None
    out = dict(commit=commit, grippers=None, arms={})
    for body, task, brain in sorted({k[:3] for k in seen}):
        mine = {h: comes((body, task, brain, 0, h)) for (b, t, r, x, h) in seen if (b, t, r, x) == (body, task, brain, 0)}
        if mine.get(200) is None:
            continue
        first = min((h for h, got in mine.items() if got), default=0)
        if first and (first > 5 and mine.get(first - 5) is not False or any(got for h, got in mine.items() if h < first)):
            continue        # the halving is not through, or a lower height came after all
        if first and any(comes((body, task, brain, x, h)) != (h == first) for x in (60, -60) for h in (first - 5, first) if h > 0):
            continue        # another answer from 60 mm aside: nothing is said
        out["arms"].setdefault(body, {}).setdefault(task, {})[brain] = first
    out["grippers"] = GRIPPERS
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    return out


def measure(out, robots):
    try:
        rows = [json.loads(line) for line in open(out)]
    except FileNotFoundError:
        rows = []
    seen = {(r["body"], r["task"], r["brain"], r["shift"], r["high"]): r for r in rows}
    f = open(out, "a")

    def came(body, task, high, brain="watch", shift=0):
        """Did the knock come? None if the run could not be made."""
        key = (body, task, brain, shift, high)
        if key not in seen:
            row = dict(body=body, task=task, brain=brain, shift=shift, high=high)
            try:
                r = engine.run(clean(dict(body=body, brain=brain, task=task, seed=0, settings=dict(shift=shift, knock=5, knock_high=high))), record=False)
                row.update(knocked=r.get("knocked"), at=r.get("at_knock"), passed=bool(r["passed"]), cause=r.get("cause"))
            except Exception as e:
                row.update(error=repr(e)[:200])
            f.write(json.dumps(row) + "\n")
            f.flush()
            seen[key] = row
        row = seen[key]
        return None if "error" in row else row["knocked"] is not None

    def first(body, task, brain):
        """The lowest height of the page's steps at which the knock came, by halving; None if it never came up to 200, or the run could not be made."""
        if not came(body, task, 200, brain):
            return None
        low, high = 0, 200          # never at `low` (0 is no knock by height at all), comes at `high`
        while high - low > 5:
            mid = (low + high) // 10 * 5
            got = came(body, task, mid, brain)
            if got is None:
                return None
            low, high = (low, mid) if got else (mid, high)
        return high

    for body in robots:
        for task in sorted(TASKS):
            if task in lacks(body) or TASKS[task].HANDS > BODIES[body].get("hands", 1):
                continue
            found = {}
            for brain in ("watch", "routine", "glance"):        # each script by itself: on six of 76 jobs another script's hand came 5 mm nearer
                found[brain] = first(body, task, brain)
                if found[brain]:
                    for shift in (60, -60):                     # and from either side: the same height?
                        for h in (found[brain] - 5, found[brain]):
                            if h > 0:
                                came(body, task, h, brain, shift)
            print(body, task, "comes from", found, flush=True)
    print("all done", flush=True)


if __name__ == "__main__":
    if "--collect" in sys.argv:
        made = collect(sys.argv[1], sys.argv[sys.argv.index("--collect") + 1])
        print({arm: sum(len(v) for v in jobs.values()) for arm, jobs in made["arms"].items()})
    else:
        measure(sys.argv[1], sys.argv[2:])
