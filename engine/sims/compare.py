"""Compare 20 identical starts in every installed simulator that supports the job.

    python -B -m engine.sims.compare panda tray

One job per command, one simulation at a time. On a shared machine run the
command through the queue once. The queue holds the slot for the whole job.
"""
import argparse
import json
from pathlib import Path

from ..run import BODIES, GRIPPERS, TASKS, clean, run
from . import SIMS

OUTPUT = Path("compare.json")
STARTS = [(i, round(-60 + 120 * i / 19, 4)) for i in range(20)]
READINGS = {"off": "offset", "from_place": "distance to placement", "touch": "gripper contacts", "force": "peak force"}


def summary(rows, sims):
    """Compare only readings from the same start, including simulators run separately."""
    passed = {s: sum(r[s]["passed"] for r in rows) for s in sims}
    agree, disagreements, largest = 0, [], {}
    for row in rows:
        start = dict(seed=row["seed"], shift_mm=row["shift_mm"])
        same = len({row[s]["passed"] for s in sims}) == 1
        agree += same
        failures = {}
        for key in row["mujoco"]["checks"]:
            checks = {s: row[s]["checks"][key] for s in sims}
            failed = [s for s, c in checks.items() if not c["passed"]]
            if failed and len(failed) < len(sims):
                failures[key] = failed
            values = {s: c["got"] for s, c in checks.items()}
            low, high = min(values, key=values.get), max(values, key=values.get)
            gap = round(values[high] - values[low], 1)
            if key not in largest or gap > largest[key]["difference"]:
                largest[key] = dict(**start, difference=gap, low=low, high=high) if gap else dict(difference=0)
        if failures or not same:
            disagreements.append(dict(**start, checks=failures, failed=[s for s in sims if not row[s]["passed"]]))
    return dict(passed=passed, agree=agree, disagreements=disagreements, largest=largest)


def compare(body, job, only=None):
    sims = {s: v["name"] for s, v in SIMS.items()
            if body in v.get("arms", BODIES) and job in v.get("jobs", TASKS) and (not only or s in only)}
    config = dict(body=body, brain="watch", task=job)
    settings = clean(config)["settings"]
    checks = {k: dict(label=label, unit=unit, op=op, limit=limit)
              for label, k, op, limit, unit in TASKS[job](settings).checks()}
    del settings["shift"]
    print(f"Simulated {BODIES[body]['name']} with the brain “Script, live tracking”. {TASKS[job].name}.")
    print(" / ".join(sims.values()) + " in each column. * marks a failed check.")
    print("Checks use unrounded readings. Gaps use the displayed values.")
    width = max(16, 5 * len(sims))
    headings = [READINGS.get(k, k) + ("" if k == "touch" else " " + c["unit"].split()[0]) for k, c in checks.items()]
    print(f"seed   shift mm  {'result':>{width}}" +
          "".join(f"  {h:>{width}}" for h in headings), flush=True)
    rows = []
    for seed, shift in STARTS:
        row = dict(job=job, seed=seed, shift_mm=shift)
        for sim in sims:
            result = run(dict(config, sim=sim, seed=seed, settings=dict(shift=shift)), record=False)
            readings = {c["key"]: dict(got=c["got"], passed=c["passed"]) for c in result["checks"]}
            row[sim] = dict(passed=result["passed"], checks=readings)
            if not result["passed"]:
                row[sim]["why"] = result["why"]
        rows.append(row)
        verdict = "/".join("pass" if row[s]["passed"] else "fail" for s in sims)
        values = []
        for key in checks:
            group = (row[s]["checks"][key] for s in sims)
            values.append("/".join(f"{c['got']:.1f}" + ("" if c["passed"] else "*") for c in group))
        print(f"{seed:4}  {shift:9.4f}  {verdict:>{width}}" + "".join(f"  {v:>{width}}" for v in values), flush=True)
    stats = summary(rows, sims)
    print("Passed: " + ", ".join(f"{sims[s]} {n}/{len(rows)}" for s, n in stats["passed"].items()))
    print(f"Verdicts agree on {stats['agree']} of {len(rows)} starts.")
    if not stats["disagreements"]:
        print("Every check agrees on pass or fail.")
    for diff in stats["disagreements"]:
        print(f"Seed {diff['seed']} ({diff['shift_mm']} mm):")
        for key, failed in diff["checks"].items():
            print(f"  {checks[key]['label']} failed in " + ", ".join(sims[s] for s in failed))
        for s in diff["failed"]:
            print(f"  {sims[s]}: {rows[diff['seed']][s]['why']}")
    for key, peak in stats["largest"].items():
        where = f" at seed {peak['seed']} ({peak['shift_mm']} mm)" if peak["difference"] else ""
        print(f"Largest gap in {READINGS.get(key, key)}: {peak['difference']:g} {checks[key]['unit'].split()[0]}{where}")
    return dict(sims=sims, settings=settings, checks=checks, rows=rows, summary=stats)


def save(path, body, job, result):
    report = dict(body=body, brain="watch", grippers=GRIPPERS, jobs={})
    if path.exists():
        report = json.loads(path.read_text())
        if report["body"] != body or report["brain"] != "watch":
            raise ValueError("Different arm or brain in this file. Choose another --output.")
        if report.get("grippers") != GRIPPERS:
            raise ValueError("These starts were run with other gripper settings. Start a fresh --output.")
    old = report["jobs"].get(job, {})
    if old.get("sims", {}).keys() - result["sims"].keys():
        # Both environments run MuJoCo. Check that common reference before
        # keeping columns from another environment alongside the new ones.
        if any(old[k] != result[k] for k in ("settings", "checks")):
            raise ValueError("The settings or checks changed. Start a fresh --output.")
        sims = old["sims"] | result["sims"]
        rows = []
        for a, b in zip(old["rows"], result["rows"], strict=True):
            if any(a[k] != b[k] for k in ("seed", "shift_mm", "mujoco")):
                raise ValueError("The starts or MuJoCo readings changed. Start a fresh --output.")
            rows.append(a | b)
        result.update(sims=sims, rows=rows, summary=summary(rows, sims))
    if "margins" in old:
        # The earlier weight and friction trials are separate from these starts.
        result["margins"] = old["margins"]
    report["jobs"][job] = result
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    temp.replace(path)
    print(f"Saved {job} in {path} with " + ", ".join(result["sims"].values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("body", nargs="?", choices=BODIES, default="panda")
    parser.add_argument("job", nargs="?", choices=TASKS, default="tray")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--sims", help="Run only these next to MuJoCo, e.g. bullet. The file keeps its other columns.")
    args = parser.parse_args()
    save(args.output, args.body, args.job, compare(args.body, args.job, args.sims and ["mujoco", *args.sims.split(",")]))


if __name__ == "__main__":
    main()
