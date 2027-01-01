"""Run the fixed list of cases in a job file, the same ones for every brain, and count.

    python -m engine.cases hard/tray.job                              the brain the file names
    python -m engine.cases hard/tray.job --brain watch camera glance  several, side by side
    python -m engine.cases hard/tray.job --csv rows.csv               one row per case and brain

The list is the part `cases:` of the file, one line per run: `far 3: shift=-95 mm, seed=3`. What a line doesn't name stays as
under `settings:`. Cases whose names differ only in their number are counted together, here as "far". Everything is simulated.

The csv has one row per case and brain: the simulator, what the controller was told (`told`: the true settings, the usual
ones where the file has it assume them, a belief of another kind, or only position and clock for a controller that is not
given the job's numbers), every setting, what the brain believed where that differs, the outcome, and for every check of
the job what was measured, what was needed and whether it held.
"""
import argparse
import csv
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from . import job, own
from .brains import KINDS
from .brains.base import Scripted
from .brains.chat import Chat
from .run import BRAINS, SIMS, clean, fields
from .share import worker

KEEP = ("passed", "cause", "tries", "drops", "slid", "miss_mm", "seconds", "why")


def kind(name):
    return re.sub(r"[\s_-]*\d+$", "", name) or name


def told(config):
    """What the controller had to work with, in a few words, so that two controllers with different knowledge are not read
    as a fair comparison. The scripts and the chatbots are given the job's settings: the true ones, or what the file has
    them believe. A network or a brain of your own is given none of them: it has what it reads each tick."""
    if not issubclass(KINDS[config["brain"]], (Scripted, Chat)):
        return "position and clock only"
    believed = config.get("believed") or {}
    if not believed:
        return "true settings"
    known = {f[0]: f for f in fields(config["task"])}
    unit = lambda k: f" {known[k][6]}" if known[k][6] else ""
    said = ", ".join(f"{k} {v:g}{unit(k)} (true {config['settings'][k]:g}{unit(k)})" for k, v in believed.items())
    return ("usual settings: " if all(v == known[k][2] for k, v in believed.items()) else "believed: ") + said


def _one(args):
    name, config, lines = args
    r = own.run(config, lines)
    return dict(case=name, brain=config["brain"], seed=config["seed"], settings=config["settings"], believed=config.get("believed") or {},
                sim=config.get("sim", "mujoco"), told=told(config), checks=r.get("checks") or [], **{k: r[k] for k in KEEP})


def sheet(rows, task):
    """The csv as rows, the heading first."""
    names = [f[0] for f in fields(task)]
    minds = [n for n in names if any(n in r["believed"] for r in rows)]
    checks = list(dict.fromkeys((c["key"], c["unit"].split(" ")[0]) for r in rows for c in r["checks"]))
    head = ["case", "brain", "simulator", "told", "seed", *names, *(f"believed_{n}" for n in minds), *KEEP]
    for key, unit in checks:
        head += [f"measured_{key}" + (f"_{unit}" if unit else ""), f"needed_{key}", f"held_{key}"]
    out = [head]
    for r in rows:
        got = {c["key"]: c for c in r["checks"]}
        out.append([r["case"], r["brain"], SIMS[r["sim"]]["name"] if r["sim"] in SIMS else r["sim"], r["told"], r["seed"], *(r["settings"][n] for n in names),
                    *(r["believed"].get(n, "") for n in minds), *(r[k] for k in KEEP),
                    *(x for key, _ in checks for x in ((got[key]["got"], got[key]["need"], got[key]["passed"]) if key in got else ("", "", "")))])
    return out


def runs(spec, brains=()):
    """What there is to do: (name, config, the file's own lines), every case for one brain after the other."""
    if not spec.cases:
        raise ValueError("The file has no part `cases:`, so there is no list to run.")
    lines = own.checked(spec.task, own.lines(spec))
    return [(c["name"], clean(dict({k: v for k, v in config.items() if k != "told" or b == spec.brain}, brain=b)), lines)
            for b in brains or [spec.brain] for c, config in zip(spec.cases, spec.configs())]


def table(rows):
    """Passes per kind of case (down) and brain (across)."""
    brains, kinds = list(dict.fromkeys(r["brain"] for r in rows)), list(dict.fromkeys(kind(r["case"]) for r in rows))
    out = [["", *(BRAINS[b]["name"] for b in brains)]]
    for k in [*kinds, None]:
        mine = [[r["passed"] for r in rows if r["brain"] == b and k in (None, kind(r["case"]))] for b in brains]
        out.append([k or "all", *(f"{sum(m)} of {len(m)}" for m in mine)])
    wide = [max(len(row[i]) for row in out) for i in range(len(out[0]))]
    return "\n".join("  ".join(cell.ljust(w) for cell, w in zip(row, wide)).rstrip() for row in out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", type=Path)
    parser.add_argument("--brain", nargs="+", default=[], choices=list(BRAINS), metavar="BRAIN")
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    spec = job.read(args.file.read_text())
    if spec.bad():
        sys.exit("\n".join(f"line {p.line}: {p.text} {p.fix}".strip() for p in spec.bad()))
    try:
        todo = runs(spec, args.brain)
    except ValueError as e:
        sys.exit(str(e))
    with ProcessPoolExecutor(args.workers, initializer=worker) as pool:
        rows = list(pool.map(_one, todo))
    print(table(rows))
    if args.csv:
        with args.csv.open("w", newline="") as f:
            csv.writer(f).writerows(sheet(rows, spec.task))


if __name__ == "__main__":
    main()
