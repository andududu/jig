"""Measure any job on any arm without knowing what the job is about, so the check has something
to say about jobs and arms nobody has written rules for yet.

    python -m engine.measure_any RAW_FOLDER key               one job, every arm
    python -m engine.measure_any RAW_FOLDER --arm so100       every job, one arm
    python -m engine.measure_any RAW_FOLDER --again           only rework measured_any.json from runs already there

For each job and arm, about 50 simulated runs:
- as it comes: everything standard, the thing in its usual spot, the brain “Script, live tracking”;
- each of the job's own settings from low to high, one at a time, the rest standard;
- the thing moved to four other places, the brain still looking;
- the brain that never looks, with the thing moved a little further each time. That gives a known
  error, and so how far off this arm can be in this job.
Runs go one at a time unless ENGINE_WORKERS says otherwise. Nothing is tuned on runs the check is scored on.
"""
from datetime import datetime, timezone
import json
import os
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

from .share import worker
from pathlib import Path

from .measure import _span, one
from .run import BODIES, TASKS

OUT = Path(__file__).parent / "measured_any.json"
PLACES, MOVES = (-100, -60, 60, 100), range(-100, 101, 10)


def ladder(low, high, step, rungs=7):
    return sorted({round(low + round((high - low) * i / (rungs - 1) / step) * step, 4) for i in range(rungs)})


def todo(tasks, arms):
    out = []
    for t in tasks:
        for b in arms:
            c = lambda brain, **s: dict(what=None, body=b, brain=brain, task=t, settings=dict(dict(shift=0), **s))
            out.append(dict(c("watch"), what="base"))
            for key, _, default, low, high, step, _ in TASKS[t].FIELDS:
                out += [dict(c("watch", **{key: v}), what=key) for v in ladder(low, high, step) if v != default]
            out += [dict(c("watch", shift=x), what="place") for x in PLACES]
            out += [dict(c("routine", shift=x), what="moved") for x in MOVES if x]
    return out


def _go(row):
    r = one({k: row[k] for k in ("body", "brain", "task", "settings")})
    return dict(what=row["what"], **r)


def measure(folder, tasks, arms):
    rows = todo(tasks, arms)
    done = set()
    path = folder / "any.jsonl"
    if path.exists():       # carry on where it stopped
        done = {json.dumps([r["what"], r["config"]["body"], r["config"]["brain"], r["config"]["task"],
                            {k: v for k, v in r["config"]["settings"].items()}], sort_keys=True) for r in map(json.loads, path.read_text().splitlines())}
    key = lambda row: json.dumps([row["what"], row["body"], row["brain"], row["task"], _full(row)], sort_keys=True)
    rows = [row for row in rows if key(row) not in done]
    with ProcessPoolExecutor(int(os.environ.get("ENGINE_WORKERS", 1)), initializer=worker) as pool, open(path, "a") as f:
        for i, r in enumerate(pool.map(_go, rows), 1):
            print(json.dumps(r), file=f, flush=True)
            print(f"\r{i} of {len(rows)} runs", end="", file=sys.stderr, flush=True)


def _full(row):
    from .run import fields
    return {f[0]: round(row["settings"].get(f[0], f[2]), 4) for f in fields(row["task"])}


def rework(folder):
    rows = [json.loads(x) for x in (folder / "any.jsonl").read_text().splitlines()]
    out = json.loads(OUT.read_text()) if OUT.exists() else dict(about="Measured in the simulator by engine/measure_any.py, one setting at a time. Not measurements of real arms.", jobs={})
    by = defaultdict(lambda: defaultdict(list))
    for r in rows:
        c = r["config"]
        by[c["task"], c["body"]][r["what"]].append((c["settings"], bool(r.get("passed")), r.get("why") or r.get("error") or ""))
    for (task, body), got in by.items():
        if "base" not in got:
            continue
        base = got["base"][0]
        row = dict(base=base[1], why=base[2], settings={}, place=[[0, base[1]]], moved=None)
        for key, _, default, *_ in TASKS[task].FIELDS:
            marks = [[default, base[1]]] + [[s[key], ok] for s, ok, _ in got.get(key, [])]
            row["settings"][key] = sorted(marks)
        row["place"] = sorted(row["place"] + [[s["shift"], ok] for s, ok, _ in got.get("place", [])])
        # the error is where the brain thinks the thing is minus where it is: minus the move
        row["moved"] = _span([(0, base[1])] + [(-s["shift"], ok) for s, ok, _ in got.get("moved", [])]) if got.get("moved") else None
        # which gripper settings these runs were made with (bodies.GRIPPERS); runs from before that was recorded count as 1
        # A run that broke in the simulator carries no mark and says nothing about the gripper settings.
        row["grippers"] = min((r.get("grippers") or 1 for r in rows if (r["config"]["task"], r["config"]["body"]) == (task, body) and not r.get("error")), default=1)
        # when these runs were started (UTC). The check sets aside tables older than the last engine change that moved results.
        # Runs put together from parts carry the start of the earliest part (started.txt, written by --collect).
        began = folder / "started.txt"
        row["measured"] = began.read_text().strip() if began.exists() else datetime.fromtimestamp((folder / "any.jsonl").stat().st_birthtime, timezone.utc).strftime("%Y-%m-%dT%H:%M")
        out["jobs"].setdefault(task, {})[body] = row
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    return out


if __name__ == "__main__":
    args = sys.argv[1:]
    folder = Path(args[0])
    folder.mkdir(parents=True, exist_ok=True)
    arms = [a for i, a in enumerate(args) if i and args[i - 1] == "--arm"] or list(BODIES)
    tasks = [a for i, a in enumerate(args) if i and a in TASKS and args[i - 1] != "--arm"] or list(TASKS)
    if "--collect" in args:     # python -m engine.measure_any OUT --collect PARTS: put the parts' runs (PARTS/*/any.jsonl) together
        parts = sorted(Path(args[args.index("--collect") + 1]).glob("*/any.jsonl"))
        (folder / "any.jsonl").write_text("".join(p.read_text() for p in parts))
        (folder / "started.txt").write_text(datetime.fromtimestamp(min(p.stat().st_birthtime for p in parts), timezone.utc).strftime("%Y-%m-%dT%H:%M") + "\n")
    elif "--again" not in args:
        measure(folder, tasks, arms)
    if "--raw" in args:     # only the runs, into this folder: for parts that run side by side. Put the any.jsonl files
        raise SystemExit()  # together in one folder afterwards and run that folder with --again
    found = rework(folder)
    for t, per in found["jobs"].items():
        for b, row in per.items():
            mark = lambda marks: "".join("P" if ok else "." for _, ok in marks)
            print(f"\n{t} {b}: as it comes {'passes' if row['base'] else 'FAILS: ' + row['why']}")
            for key, marks in row["settings"].items():
                print(f"  {key:<10}{marks[0][0]:g} to {marks[-1][0]:g}  {mark(marks)}")
            print(f"  {'moved':<10}{mark(row['place'])}   never looking, forgiven from {row['moved'][0]:g} to {row['moved'][1]:g} mm" if row["moved"] else f"  moved     {mark(row['place'])}")
