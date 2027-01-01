"""Find practice starts a trained brain misses and its original script can demonstrate.

Call more inside the training worker's slot. It leaves the finished training untouched.
"""
from pathlib import Path

from . import cases, job, own, record, starts
from .brains.trained import read
from .run import clean


# Twenty sideways practice starts for the jobs that have none of their own, in mm. Drawn once on 30 December 2026 with
# random.Random(3021).sample from the quarter millimetres between -100 and 100. The test starts of engine/train.py lie on half
# millimetres and a start picked on the page on whole ones, so these are neither. Frozen: never draw them again.
SIDEWAYS = (-99.75, -95.75, -92.75, -88.75, -69.75, -57.75, -52.75, -44.75, -34.75, -32.75, -28.75, -6.75, 1.25, 18.25, 26.25, 54.25, 55.25, 66.25, 67.25, 89.25)
# The practice twins of the lists in engine/hard, which the test lists of engine/train.py are the other halves of.
HARD = dict(tray="tray-hard-practice", stack="stack-hard-practice", drawer="drawer-edges-practice")


def practice(task, body):
    """Practice only, in the same form as train.lists. Never try the test lists here. Every job has 20 sideways practice
    starts (the tray job those of engine/starts.py, as the earlier networks had); the Panda also has the practice twin of
    its hard list where there is one."""
    def plain(config):
        return {k: v for k, v in config.items() if k != "brain"}

    shifts = starts.TUNE if task == "tray" else SIDEWAYS
    out = [dict(key="usual", title="Moved sideways", about="Practice with everything else as usual.",
                cases=[(f"{s:+.2f} mm", plain(clean(dict(body=body, brain="watch", task=task, settings=dict(shift=s)))), None) for s in shifts])]
    if body == "panda" and task in HARD:
        spec = job.read((Path(__file__).parent / "hard" / f"{HARD[task]}.job").read_text())
        out.append(dict(key="hard", title="Hard practice", about="The practice twin of the hard list.",
                        cases=[(label, plain(c), lines) for label, c, lines in cases.runs(spec, ["watch"])]))
    return out


def more(folder, progress=None):
    """Return runs to add, counts (tried, failed, shown) and each practice verdict.

    progress() is called once after each simulated run, including a script retry.
    A skipped script has a verdict of None. Keep the order of practice starts.
    """
    folder = Path(folder)
    about = read(folder / "about.json")
    if not about or (read(folder / "state.json") or {}).get("state") != "done":
        raise ValueError("Choose a finished training.")
    groups = practice(about["task"], about["body"])
    if not groups:
        raise ValueError("There are no practice starts for this job and robot.")

    runs, rows = [], []
    failed = 0
    for group in groups:
        for label, config, lines in group["cases"]:
            rules = lines or about.get("own")
            passed = bool(own.run(dict(config, brain=about["key"]), rules, False)["passed"])
            if progress:
                progress()
            shown = None
            if not passed:
                failed += 1
                demo = dict(config, brain=about["teacher_key"])
                result = record.episode(demo, record=bool(rules))["result"]
                if rules:
                    result = own.judge(result, rules)
                shown = bool(result["passed"])
                if shown:
                    runs.append(demo)
                if progress:
                    progress()
            rows.append(dict(list=group["key"], case=label, passed=passed, script=shown))
    return dict(runs=runs, tried=len(rows), failed=failed, shown=len(runs), rows=rows)
