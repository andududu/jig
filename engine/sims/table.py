"""The big table: every job on every robot in every simulator, three brains, the same 20 starts each.

    python -B -m engine.sims.table part panda tray drake watch --out DIR     one cell: 20 runs, one file
    python -B -m engine.sims.table part panda scoop drake watch 0:5 --out DIR   some of its starts
    python -B -m engine.sims.table part panda tray drake watch --set size=52,grip=0.1,mass=820 --out DIR2   other settings
    python -B -m engine.sims.table time --out times.json                     one run of each job in each simulator here
    python -B -m engine.sims.table queue --out DIR --to QUEUE/waiting        write one file per part for a job queue
    python -B -m engine.sims.table queue --out DIR --to QUEUE/waiting --only mujoco,drake    just these simulators' files
    python -B -m engine.sims.table gather DIR                                the table from whatever cells are in

The 20 starts are the same for every robot and simulator: the thing in its usual spot, 60 mm to either side,
knocked 40 mm on the way, and 16 more shifts drawn once from fixed seeds inside the job's own range. No camera error.
A cell that a simulator cannot run says why, in the simulator's words. Everything is simulated.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from ..brains import BRAINS as NAMED
from ..run import BODIES, GRIPPERS, TASKS, fields, run
from . import CHECKED, EVERY, SIMS      # CHECKED: outside the page's own lists, the robots each simulator has been checked on. MuJoCo runs them all.

BRAINS = ("watch", "routine", "glance")


def starts(task):
    """The same 20 for every robot, simulator and brain."""
    low, high = next((lo, hi) for key, _, _, lo, hi, _, _ in fields(task) if key == "shift")
    four = [dict(shift=0), dict(shift=min(60, high)), dict(shift=max(-60, low)), dict(shift=0, knock=40)]
    return four + [dict(shift=round(float(np.random.default_rng(seed).uniform(low, high)), 1)) for seed in range(4, 20)]


def starts_taken(task):
    """The same 20 starts with what the hand takes moved too, for a job that has the setting. Distances of their own: 20 to 100
    mm either way, never less, drawn once, and never so that the thing comes within reach of its place: beside each of them
    a hand of any robot finds room (engine/tasks/base.py, TAKEN)."""
    out, rng = [], np.random.default_rng(20261230)
    for s in starts(task):
        while True:
            taken = round(float(rng.uniform(20, 100) * rng.choice([-1, 1])), 1)
            if taken - s["shift"] <= 75:        # the tightest job has 138 mm between the two and a hand needs 62
                break
        out.append(dict(s, taken=taken))
    return out


def bodies(sim):
    return [b for b in BODIES if b in EVERY[sim].get("arms", CHECKED.get(sim, BODIES))]


def jobs(sim):
    return [t for t in TASKS if t in EVERY[sim].get("jobs", TASKS)]


def commit():
    here = Path(__file__).resolve().parents[2]
    git = lambda *a: subprocess.run(["git", "-C", str(here), *a], capture_output=True, text=True).stdout.strip()
    return git("rev-parse", "--short", "HEAD") + ("+changes" if git("status", "--porcelain", "--untracked-files=no") else "")


def name(body, task, sim, brain, some=None, extra=None):
    return (f"{body}/{task}/{sim}-{brain}" + (f"-{some[0]}-{some[1]}" if some else "")
            + ("@" + ",".join(f"{k}={v:g}" for k, v in extra.items()) if extra else "") + ".json")


def part(body, task, sim, brain, some, out, extra=None):
    """One cell, or some of its starts, into its own file. Always ends well: a run that cannot be made is a row too.
    extra: settings other than the usual ones, the same on every start (a heavier block, less friction). Keep such cells
    in a folder of their own; gather() is for the table with the usual settings."""
    to = Path(out) / name(body, task, sim, brain, some, extra)
    if to.exists() and json.loads(to.read_text()).get("finished"):
        print("already there:", to)
        return
    todo = list(enumerate(starts(task)))[slice(*some)] if some else list(enumerate(starts(task)))
    kept = dict(body=body, task=task, sim=sim, brain=brain, grippers=GRIPPERS, commit=commit(), rows=[], **(dict(extra=extra) if extra else {}))
    began = time.time()
    for i, settings in todo:
        settings = dict(settings, **(extra or {}))
        row = dict(start=i, settings=settings)
        try:
            r = run(dict(body=body, brain=brain, task=task, sim=sim, seed=i, settings=settings), record=False)
            # drops: how often the thing left the hand while the hand was told to hold it. None on an engine without the count.
            # slid: how far the held thing moved in the hand, mm, on an engine that measures it.
            row.update(passed=r["passed"], why=r["why"], seconds=r["seconds"], tries=r["tries"], drops=r.get("drops"), slid=r.get("slid"),
                       compute=r["compute"], checks={c["key"]: [c["got"], c["passed"]] for c in r["checks"]})
        except Exception as e:          # the simulator or the job says it cannot do this one
            row.update(cannot=f"{type(e).__name__}: {e}"[:300])
            refused = isinstance(e, ValueError)
        kept["rows"].append(row)
        print(i, settings, "cannot: " + row["cannot"] if "cannot" in row else "pass" if row["passed"] else "fail: " + row["why"], flush=True)
        if "cannot" in row and len(kept["rows"]) == 1 and refused:
            # It was refused before anything moved, so the other starts would say the same.
            kept["cannot"] = row["cannot"]
            break
    kept.update(finished=True, took=round(time.time() - began, 1))
    to.parent.mkdir(parents=True, exist_ok=True)
    temp = to.with_suffix(".tmp")
    temp.write_text(json.dumps(kept, separators=(",", ":")) + "\n")
    temp.replace(to)
    print("wrote", to, kept["took"], "s")


def timing(out, sims):
    """One run of each job from its usual spot, on the Panda, to size the parts."""
    path = Path(out)
    got = json.loads(path.read_text()) if path.exists() else {}
    for sim in sims:
        for task in jobs(sim):
            if task in got.get(sim, {}):
                continue
            try:
                r = run(dict(body="panda", brain="watch", task=task, sim=sim, settings=dict(shift=0)), record=False)
                got.setdefault(sim, {})[task] = r["compute"]
            except Exception as e:
                got.setdefault(sim, {})[task] = None
            print(sim, task, got[sim][task], flush=True)
            path.write_text(json.dumps(got, indent=1))


def queue(out, to, times, python, genesis, cwd, only=None, limit=300):
    """Files for a job queue, in the order they matter if the night is too short.

    A part is one robot, one job, one simulator, one brain: 20 runs. Where one run is slow the 20 are split so that
    a part stays near five minutes by the timing of one run. Each part writes its own file under `out`."""
    times = json.loads(Path(times).read_text()) if times else {}
    env = dict(ENGINE_MODELS=os.environ.get("ENGINE_MODELS", ""), ENGINE_WORKERS="1")
    quiet = dict(env, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", VECLIB_MAXIMUM_THREADS="1", QD_NUM_THREADS="1",
                 XDG_CACHE_HOME=str(Path(os.path.normpath(genesis)).parents[2]) if genesis else "")

    def parts(sims, brains):
        rows = []
        for sim in sims:
            exe = genesis if sim == "genesis" else python
            for body in bodies(sim):
                for task in jobs(sim):
                    each = (times.get(sim, {}).get(task) or 4) * (2 if BODIES[body].get("hands") == 2 else 1)
                    n = max(1, min(20, int(limit // each)))
                    cuts = [None] if n >= 20 else [(a, min(20, a + n)) for a in range(0, 20, n)]
                    for brain in brains:
                        rows += [f"{exe} -B -m engine.sims.table part {body} {task} {sim} {brain}"
                                 + (f" {c[0]}:{c[1]}" if c else "") + f" --out {out}" for c in cuts]
        return rows

    # PyBullet has its own files so they can be added once its solver setting is decided.
    files = [
        ("40-table-mujoco-watch", "MuJoCo, the brain “Script, live tracking”", ["mujoco"], BRAINS[:1], env),
        ("41-table-drake-watch", "Drake, the brain “Script, live tracking”", ["drake"], BRAINS[:1], env),
        ("42-table-mujoco-brains", "MuJoCo, the other two brains", ["mujoco"], BRAINS[1:], env),
        ("43-table-drake-brains", "Drake, the other two brains", ["drake"], BRAINS[1:], env),
        ("44-table-genesis", "Genesis, all three brains", ["genesis"], BRAINS, quiet),
        ("45-table-pybullet-watch", "PyBullet, the brain “Script, live tracking”", ["bullet"], BRAINS[:1], env),
        ("46-table-pybullet-brains", "PyBullet, the other two brains", ["bullet"], BRAINS[1:], env),
    ]
    files = [(stem, what, parts(sims, brains), e, []) for stem, what, sims, brains, e in files
             if (genesis or sims != ["genesis"]) and (not only or sims[0] in only)]
    if not only:
        names = [f[0] for f in files]
        files.append(("49-table-gather", "the table itself", [f"{python} -B -m engine.sims.table gather {out}"], env, names))
    for stem, what, rows, e, after in files:
        doc = dict(question="Every job on every robot in every simulator, three brains, the same 20 starts, on one commit "
                            f"({commit()}): where does the answer depend on the simulator? This file: {what}.",
                   cwd=cwd, env=e, parts=rows, **(dict(after=after) if after else {}))
        Path(to).mkdir(parents=True, exist_ok=True)
        (Path(to) / f"{stem}.json").write_text(json.dumps(doc, indent=1) + "\n")
        print(f"{stem}: {len(rows)} parts")


def gather(out):
    """Two numbers for every cell that is in: starts passed, and starts passed cleanly (first try, nothing dropped).
    Pieces of one cell are added up."""
    cells = {}
    for path in sorted(Path(out).glob("*/*/*.json")):
        got = json.loads(path.read_text())
        key = (got["body"], got["task"], got["sim"], got["brain"])
        cell = cells.setdefault(key, dict(passed=0, clean=0, ran=0, drops=0, counted=True, cannot=None, commit=got["commit"],
                                          grippers=got["grippers"], fails={}))
        for row in got["rows"]:
            if "cannot" in row:
                cell["cannot"] = row["cannot"]
                cell["stopped"] = cell.get("stopped", 0) + 1
                continue
            cell["ran"] += 1
            cell["passed"] += row["passed"]
            if row.get("drops") is None:
                cell["counted"] = False        # run on an engine that did not count drops yet
            else:
                cell["drops"] += row["drops"]
            cell["clean"] += bool(row["passed"] and row["tries"] == 1 and not row.get("drops"))
            if not row["passed"]:
                cell["fails"][str(row["start"])] = row["why"]
    table = dict(starts={t: starts(t) for t in TASKS}, brains=BRAINS, sims={k: v["name"] for k, v in EVERY.items()},
                 bodies={k: v["name"] for k, v in BODIES.items()}, jobs={k: t.name for k, t in TASKS.items()},
                 commits=sorted({c["commit"] for c in cells.values()}),
                 cells=[dict(body=b, task=t, sim=s, brain=r, **c) for (b, t, s, r), c in cells.items()])
    (Path(out) / "table.json").write_text(json.dumps(table, separators=(",", ":")) + "\n")
    lines = ["# Every job on every robot in every simulator\n",
             "Out of 20 starts, the same for every robot: how many passed, and in brackets how many passed cleanly, "
             "meaning on the first try with nothing dropped. A star: run before drops were counted, so its clean number "
             "only knows about tries. A dash: not run. Everything is simulated. Commit " + ", ".join(table["commits"]) + ".\n"]

    def show(c):
        if c is None:
            return "-"
        if not c["ran"]:
            return "cannot"
        return f"{c['passed']} ({c['clean']})" + ("" if c["counted"] else "*") + ("" if c["ran"] == 20 else f" of {c['ran']}")

    # Where the answer depends on the simulator: the same robot, job and brain, 20 starts each, and a different count.
    gaps = []
    lone = lambda c: not c["passed"] and set(c["fails"].values()) == {"This move needs a second hand."}
    for (b, t, s, r), c in cells.items():
        if s != "mujoco" or c["ran"] != 20 or lone(c):      # a one-armed robot on a job for two hands says nothing about the simulators
            continue
        got = {k: cells[b, t, k, r] for k in EVERY if (b, t, k, r) in cells and cells[b, t, k, r]["ran"] == 20}
        if len(got) > 1:
            n = [x["passed"] for x in got.values()]
            if max(n) != min(n):
                gaps.append((max(n) - min(n), b, t, r, got))
    table["differ"] = [dict(body=b, task=t, brain=r, gap=g, passed={k: v["passed"] for k, v in got.items()}) for g, b, t, r, got in sorted(gaps, key=lambda x: -x[0])]
    (Path(out) / "table.json").write_text(json.dumps(table, separators=(",", ":")) + "\n")
    whole = sum(1 for (b, t, s, r), c in cells.items() if s == "mujoco" and c["ran"] == 20 and not lone(c)
                and sum((b, t, k, r) in cells and cells[b, t, k, r]["ran"] == 20 for k in EVERY) > 1)
    lines += [f"\n## Where the simulators differ\n",
              f"Of {whole} combinations of robot, job and brain that ran all 20 starts in more than one simulator, "
              f"{len(gaps)} got a different number of passes somewhere. One-armed robots on jobs for two hands are left out. "
              "Largest gaps first; a gap of one or two starts can be a start near an edge, a gap of ten is a different answer.\n",
              "| Robot | Job | Brain | " + " | ".join(v["name"] for v in EVERY.values()) + " |", "| --- | --- | --- | " + " | ".join("---:" for _ in EVERY) + " |"]
    lines += [f"| {BODIES[b]['name']} | {TASKS[t].name} | {NAMED[r]['name']} | " + " | ".join(str(got[k]["passed"]) if k in got else "-" for k in EVERY) + " |"
              for _, b, t, r, got in sorted(gaps, key=lambda x: -x[0])]
    broke = [(b, t, s, r, c) for (b, t, s, r), c in cells.items() if c["ran"] and c.get("stopped")]
    if broke:
        lines += ["\n## Starts a simulator could not work out\n",
                  "The job ran from some starts and from others the simulator stopped with an error. Those starts are not counted as passed or failed.\n",
                  "| Robot | Job | Brain | Simulator | Starts it stopped on | What it said |", "| --- | --- | --- | --- | ---: | --- |"]
        lines += [f"| {BODIES[b]['name']} | {TASKS[t].name} | {NAMED[r]['name']} | {EVERY[s]['name']} | {c['stopped']} of {c['stopped'] + c['ran']} | {c['cannot'].splitlines()[0][:110]} |"
                  for b, t, s, r, c in broke]
    for brain in BRAINS:
        for sim, about in EVERY.items():
            robots = [b for b in BODIES if any((b, t, sim, brain) in cells for t in TASKS)]
            if not robots:
                continue
            lines += [f"\n## {about['name']}, {NAMED[brain]['name']}\n",
                      "| Job | " + " | ".join(BODIES[b]["name"] for b in robots) + " |", "| --- | " + " | ".join("---:" for _ in robots) + " |"]
            lines += [f"| {TASKS[t].name} | " + " | ".join(show(cells.get((b, t, sim, brain))) for b in robots) + " |" for t in TASKS]
    (Path(out) / "table.md").write_text("\n".join(lines) + "\n")
    print(len(cells), "cells,", sum(c["ran"] for c in cells.values()), "runs, in", Path(out) / "table.md")


if __name__ == "__main__":
    args = sys.argv[1:]
    take = lambda flag, default=None: args[args.index(flag) + 1] if flag in args else default
    if args[0] == "part":
        body, task, sim, brain = args[1:5]
        some = tuple(int(x) for x in args[5].split(":")) if len(args) > 5 and ":" in args[5] else None
        extra = {k: float(v) for k, v in (kv.split("=") for kv in take("--set", "").split(",") if kv)} or None
        part(body, task, sim, brain, some, take("--out"), extra)
    elif args[0] == "time":
        timing(take("--out"), [s for s in SIMS if s in args] or list(SIMS))
    elif args[0] == "queue":
        queue(take("--out"), take("--to"), take("--times"), take("--python", sys.executable), take("--genesis"),
              take("--cwd", str(Path(__file__).resolve().parents[2])), take("--only", "").split(",") if "--only" in args else None)
    elif args[0] == "gather":
        gather(args[1])
