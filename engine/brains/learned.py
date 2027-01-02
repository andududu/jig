"""A neural policy for the simulated Panda tray job. Inference needs only NumPy."""
import json
from pathlib import Path

import numpy as np

from .base import Brain, Move
from ..picture_ranges import ranges, training_notes
from ..starts import MIXED_TRAIN, TRAIN, situation

WEIGHTS = Path(__file__).resolve().parents[1] / "learned"
MIXED = WEIGHTS / "mixed"


def results():
    about, notes = {}, []
    for folder, title in [(WEIGHTS, "Only moved sideways"),
                          (MIXED, "Moved, knocked, other block sizes and camera error")]:
        path = folder / "scores.json"
        if not path.exists():
            continue
        report = json.loads(path.read_text())
        total = report["starts"]
        counts = {row["brain"]: row["passed"] for row in report["rows"]}
        table = [["Recordings", f"Passes out of {total}"]]
        for row in report["rows"]:
            table.append([row["examples"] or "Script, live tracking (teacher)", row["passed"]])
        notes.append((title, table))
        if folder == MIXED:
            about = {key: f"A small neural network. The simulator tells it where things are. Passed {passed} of {total} new "
                          f"starts with knocks, camera error and other block sizes, with the old gripper settings. The teacher passed {counts['watch']}."
                     for key, passed in counts.items()}
    notes.append(("Simulated Panda tray", "Each network was trained on its own recordings. "
                  "Every test start was more than 2 mm from all training and tuning positions."))
    return about, notes


ABOUT, NOTES = results()


def training_ranges(folder, count):
    # learn.train keeps successful attempts only. Prefixes are exact only if none were dropped.
    scores = folder / "scores.json"
    if not scores.exists():
        return {}
    report = json.loads(scores.read_text())
    if report["training_attempts"] != max(row["examples"] or 0 for row in report["rows"]):
        return {}
    # Defaults at the time these networks were trained, independent of today's page.
    defaults = dict(size=40, mass=100, grip=0.8, knock=0, blur=0, shake=0)
    if folder == MIXED:
        starts = (situation(seed) for seed in MIXED_TRAIN[:count])
    else:
        starts = (dict(shift=shift) for shift in TRAIN[:count])
    return {"tray-panda": ranges(defaults | start for start in starts)}


def features(points, previous, age):
    """One row per reading. Point zero is the hand, followed by objects in sorted order."""
    error = previous[:, :3] - points[:, 0]
    distance = np.linalg.norm(error, axis=1)
    return np.column_stack((points.reshape(len(points), -1), previous, age,
                            error, np.log1p(1000 * distance)))


def changed(command, previous):
    # How long has the arm been aiming here? Ignore small tracking adjustments.
    return np.max(np.abs(command - previous), axis=-1) > .01


class Learned(Brain):
    JOBS = ("tray",)
    GROUP = "Small network"
    folder = MIXED if (MIXED / "scores.json").exists() else WEIGHTS
    about = "A small neural network trained on the Panda tray job. The simulator tells it where things are."

    @classmethod
    def ready(cls):
        cls.RANGES = training_ranges(cls.folder, cls.CARD["recordings"])
        return True

    def __init__(self, task, usual, **told):
        super().__init__(task, usual, **told)
        pair = f"{task.__module__.split('.')[-1]}-{getattr(task, 'body', 'panda')}"
        self.notes = training_notes(task, self.RANGES.get(pair, {})) + NOTES
        with np.load(self.folder / f"{self.key}.npz") as model:
            self.net = dict(model)
        self.fresh()

    def fresh(self):
        self.previous, self.age, self.ticks = np.zeros(self.net["actions"].shape[1] - 2), 0, 0       # the last command: six numbers, or seven with the tilt
        self.most = 0.0       # the largest tilt asked for so far, which only such a job is told

    def act(self, now):
        if self.done:
            return self.last
        m = self.net
        if sorted(now.seen) != m["names"].tolist():
            self.failure = "This brain only learned to put a block in a tray."
            self.done = True
            self.last = Move(now.hand.copy(), speed=0.)
            return self.last
        self.belief = now.seen
        points = np.array([now.hand, *(now.seen[k] for k in m["names"])])
        x = features(points[None], self.previous[None], [self.age])[0]
        if len(self.previous) == 7:
            self.most = max(self.most, abs(self.previous[6]))
            x = np.append(x, self.most)
        x = ((x - m["mean"]) / m["scale"]).astype(np.float32)
        x = np.maximum(0, np.einsum("i,ij->j", x, m["w0"]) + m["b0"])
        x = np.maximum(0, np.einsum("i,ij->j", x, m["w1"]) + m["b1"])
        choice = np.argmax(np.einsum("i,ij->j", x, m["w2"]) + m["b2"])
        anchor, dx, dy, z, yaw, grip, speed, *tilt, stop = m["actions"][choice]
        xy = points[int(anchor), :2] + [dx, dy]
        command = np.array([*xy, z, yaw, grip, speed, *tilt])
        if not self.ticks:
            self.log.append((now.t, self.name))
        elif grip != self.previous[4]:
            self.log.append((now.t, "Close the gripper" if grip else "Open the gripper"))
        self.age = 1 if changed(command, self.previous) else self.age + 1
        self.previous = command
        self.ticks += 1
        self.done = bool(stop)
        if not self.done and self.ticks >= m["limit"]:
            self.log.append((now.t, "Stopped after exceeding the training duration"))
            self.done = True
        self.last = Move(command[:3], yaw, grip, speed, *tilt)
        return self.last


class Ten(Learned):
    ORDER, key, name = 40, "learned10", "Small network, 10 recordings"
    about = ABOUT.get(key, Learned.about)
    CARD = dict(size="2 layers of 64", sees="positions from the simulator, no pictures", trained_on="tray job, Panda, copying Script, live tracking", recordings=10)


class Fifty(Learned):
    ORDER, key, name = 41, "learned50", "Small network, 50 recordings"
    about = ABOUT.get(key, Learned.about)
    CARD = dict(size="2 layers of 64", sees="positions from the simulator, no pictures", trained_on="tray job, Panda, copying Script, live tracking", recordings=50)


class TwoHundred(Learned):
    ORDER, key, name = 42, "learned200", "Small network, 200 recordings"
    about = ABOUT.get(key, Learned.about)
    CARD = dict(size="2 layers of 64", sees="positions from the simulator, no pictures", trained_on="tray job, Panda, copying Script, live tracking", recordings=200)
