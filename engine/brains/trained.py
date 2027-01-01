"""Brains trained from the page (engine/train.py). Each one is a folder that holds everything it needs:

    <runs>/trained/<id>/about.json     what it learned from: the job, the robot, every run with its settings, the commit
    <runs>/trained/<id>/state.json     how far the training is, and the scores
    <runs>/trained/<id>/<key>.npz      the weights

The runs it learned from are copied into about.json, so deleting them from the page takes nothing away from the brain.
A brain can appear while the page is up, so it is looked up by key when asked for (find), not listed once at the start.
"""
import json
import os
import re
from pathlib import Path

import numpy as np

from .base import Move
from .learned import Learned
from ..picture_ranges import ranges, training_notes

HOME = Path(os.environ.get("ENGINE_RUNS", Path(__file__).resolve().parents[3] / "runs")) / "trained"
KEY = re.compile(r"trained-([0-9]{8}-[0-9]{6}-[0-9a-f]{4})(-half|-draw)?")       # -half: from every second run; -draw: the same runs fitted with another seed
_kept = {}      # key: (when its about.json was written, the class)


def read(path):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return None


class Trained(Learned):
    """The same small network as engine/learned, with weights and a record of its own."""
    SWEEP = False       # not part of "every brain at once": those comparisons stay as they were
    ORDER = 45

    @classmethod
    def ready(cls):
        return True

    def __init__(self, task, usual, **told):
        super(Learned, self).__init__(task, usual, **told)
        pair = f"{task.__module__.split('.')[-1]}-{getattr(task, 'body', '')}"
        self.notes = training_notes(task, self.RANGES.get(pair, {})) + self.LEARNED
        with np.load(self.weights) as model:
            # Version 2 learns different reference points, but emits the same eight
            # numbers per move. Both versions use Learned.act without conversion.
            if int(model.get("version", 1)) not in (1, 2):
                raise ValueError("Unknown version of the trained brain.")
            self.net = dict(model)
        self.previous, self.age, self.ticks = np.zeros(6), 0, 0

    def act(self, now):
        if not self.done and (self.task.__module__.split(".")[-1] not in self.JOBS or sorted(now.seen) != self.net["names"].tolist()):
            # Its own job can look different today: the three buttons got real ones on 1 January 2027, with other names.
            self.failure = ("This job has changed since this brain was trained. Train a new one from runs that passed." if self.task.name == self.JOB_NAME else
                            f"This brain only learned one job: {self.JOB_NAME.lower()}. Train one for this job from runs that passed.")
            self.done = True
            self.last = Move(now.hand.copy(), speed=0.)
        return super().act(now)


def find(key):
    """The class of a trained brain by its key, or None. Read again when its record has changed."""
    m = KEY.fullmatch(key) if isinstance(key, str) else None
    if not m:
        return None
    folder = HOME / m[1]
    about, weights = folder / "about.json", folder / f"{key}.npz"
    try:
        stamp = (about.stat().st_mtime_ns, weights.stat().st_mtime_ns, (folder / "state.json").stat().st_mtime_ns)
    except FileNotFoundError:
        _kept.pop(key, None)
        return None
    if key in _kept and _kept[key][0] == stamp:
        return _kept[key][1]
    a, s = read(about), read(folder / "state.json") or {}
    if not a or s.get("state") in ("stopped", "broken") and not s.get("ready"):      # a training that ended before its brain had a score: nothing of it is used
        return None
    used = [r for i, r in enumerate(a["runs"]) if i not in s.get("changed", [])]      # a run that came out differently when done again was not learned from
    if m[2] == "-half":
        used = used[::2] if s.get("halved") == "second" else used[:s.get("half", a["half"])]       # as its own record says its half was chosen
    rows = [(t["title"], r) for t in s.get("tests", []) for r in t["rows"] if r["brain"] == key and r["done"] == r["total"]] if s.get("ready") else []
    said = f"A small neural network trained here on {len(used)} runs that passed: {a['job'].lower()}, {a['robot']}. The simulator tells it where things are."
    if rows:
        said += " Passed " + " and ".join(f"{r['passed']} of {r['total']} on the test list “{title}”" for title, r in rows) + ", starts it never trained on."
    # It learned with the things this job had then. If the job has other ones now, real ones for made-up ones say, it is kept with its scores and offered for nothing.
    from ..tasks import TASKS
    same = a["task"] in TASKS and set(TASKS[a["task"]].PRODUCTS) == set(a.get("products", []))
    cls = type("TrainedHere", (Trained,), dict(
        key=key, name=a["name"] + {"-half": ", half the runs", "-draw": ", another draw", None: ""}[m[2]], about=said, JOBS=(a["task"],) if same else (), JOB_NAME=a["job"], weights=weights,
        GROUP="Small network", RANGES={f"{a['task']}-{a['body']}": ranges(r["settings"] for r in used)},
        LEARNED=[("What it learned from", f"{len(used)} runs of “{a['job']}” with the {a['robot']}, done by {a['teacher']}. Made with Jig {a['made_with'].get('jig', '')}.")],
        CARD=dict(size="2 layers of 64", sees="positions from the simulator, no pictures", trained_on=f"{a['job'].lower()}, {a['robot']}, copying {a['teacher']}", recordings=len(used))))
    _kept[key] = (stamp, cls)
    return cls


def listed():
    """The keys of the brains that are trained and scored, oldest first: the ones a menu shows."""
    if not HOME.is_dir():
        return []
    return [f"trained-{p.name}" for p in sorted(HOME.iterdir()) if KEY.fullmatch(f"trained-{p.name}") and (read(p / "state.json") or {}).get("ready") and (c := find(f"trained-{p.name}")) and c.JOBS]
