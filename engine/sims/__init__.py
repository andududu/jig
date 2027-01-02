"""Simulators, one file each. The scene is always built and read the MuJoCo way; a simulator only does the physics.

A simulator gets the built scene (m) and its state (d) and has two jobs:

    step()      move the world on by one time step, using the joint targets in d.ctrl.
                Afterwards d holds the new positions and speeds, so everything else reads them as before.
                A simulator listed in PUSHES also applies d.xfrc_applied, a force on a loose part (push.py).
    contacts()  what is touching now: (shape, other shape, newtons pressing them together), shapes numbered as in m.

To add one: copy drake.py to a new file and change it. The file name is its key.
"""
from importlib import import_module
from importlib.util import find_spec

import mujoco
import numpy as np

# key: (name, a line about it). Only MuJoCo is loaded until another is asked for.
# Jobs the other simulators can build and run to a verdict. A job not listed here is refused.
TRIED = ("tray", "stack", "button", "drawer", "peg", "push", "switch", "door", "sequence", "jar", "knob", "mug",
         "plug", "scoop", "sort", "table", "wipe", "bolt", "cups", "handover", "lever", "lid", "loosejar",
         "pour", "carry")
# Jobs that came later and were tried in fewer simulators: the Panda, 20 starts each.
# A job is listed when it runs to a verdict, not when the verdict is the same as MuJoCo's.
# PyBullet's copy can't build the clamp (a loose object with a hinge).
LATER = dict(drake=("battery", "pushturn", "clamp", "nut"), bullet=("battery", "pushturn", "nut"))
# Not in PyBullet. (It keeps at most 127 parts of a body and drops the rest without a word. Scanned things have more, so bullet.py
# hands their shapes over as one part, and refuses to run if any part goes missing.)
NOT_BULLET = ("loosejar",)
# Where a simulator is known to come out differently from MuJoCo on a job, in a sentence for the page.
DIFFERS = {}
# Numbers on the Simulators page that we no longer fully believe ourselves: {simulator: {job: what is being looked at}}, each
# "Being checked again: ...". The number stays; when the counts are in, either it changes or the line here goes.
RECHECK = {}
# The simulators whose step() applies a force from outside on a part (d.xfrc_applied), so a knock can be a push there.
# Genesis is not in it: nobody has tried one there.
PUSHES = ("mujoco", "drake", "bullet")
# Every simulator there is a copy for. SIMS below keeps the ones installed where this runs.
EVERY = {
    "mujoco": dict(name="MuJoCo", about="What the jobs were built in."),
    "drake": dict(name="Drake", about="A second opinion on the same run. Works out contact and friction its own way. Slower.",
                  jobs=TRIED + LATER["drake"]),
    "bullet": dict(name="PyBullet", about="A third opinion. Works out the push at each contact in turn. Limits on a force are checked on the mean over 3 ms here, so a knock that MuJoCo counts can pass.",
                   arms=("panda", "ur5e", "gen3", "iiwa", "xarm7"), jobs=tuple(j for j in TRIED if j not in NOT_BULLET) + LATER["bullet"]),
    "genesis": dict(name="Genesis", about="A fourth opinion, on the processor. Franka Panda and UR5e. Its makers now call it Genesis World.",
                    arms=("panda", "ur5e"), jobs=TRIED),
}
# A simulator is only offered where its package is installed.
SIMS = {k: v for k, v in EVERY.items() if k == "mujoco" or find_spec(dict(drake="pydrake", bullet="pybullet").get(k, k))}
# The robots a simulator has been compared with MuJoCo on, where that is fewer than it will take. The others can be run
# there, but nobody has looked at how they come out.
CHECKED = dict(drake=("panda", "ur5e", "gen3", "iiwa", "xarm7"))
PACKAGES = dict(mujoco="mujoco", drake="drake", bullet="pybullet", genesis="genesis-world")       # what each is called where it is installed from


def cards():
    """Every simulator there is a copy for, as the Simulators page shows it: its version, whether it is ready where this
    runs, which robots and jobs it can do (None: every one), and, where that is fewer, the robots it was checked on; later: the jobs
    compared on the Franka Panda only; differs: jobs known to come out differently, with the sentence; recheck: jobs whose
    number there is being checked again, with what is being looked at. MuJoCo first, it is what the jobs were built in."""
    from importlib.metadata import PackageNotFoundError, version
    out = []
    for key, s in EVERY.items():
        try:
            v = version(PACKAGES[key])
        except PackageNotFoundError:
            v = None
        out.append(dict(key=key, name=s["name"], about=s["about"], version=v, ready=key in SIMS,
                        why="" if key in SIMS else "Not installed here",
                        arms=list(s["arms"]) if s.get("arms") else None, jobs=list(s["jobs"]) if s.get("jobs") else None,
                        checked=list(CHECKED[key]) if key in CHECKED else None,
                        later=list(LATER.get(key, ())), differs=DIFFERS.get(key, {}), recheck=RECHECK.get(key, {})))
    return out


class Sim:
    # Optional observer of downward pushes on a set of shapes. Read the points
    # on the pushing objects while d still has the pose used for contact.
    watch = None
    # A job in which something hits hard for a moment: finer.short_steps() says before each step into how many short ones it is split,
    # finer.law() is the job's own force law, for the short steps after the first. MuJoCo only.
    finer = None
    # Seconds over which a check on the highest force takes the mean (engine/tasks/_peak.py). 0: the highest at any one step.
    knock = 0

    def __init__(self, m, d):
        self.m, self.d = m, d

    def step(self):
        raise NotImplementedError

    def contacts(self):
        raise NotImplementedError


class MuJoCo(Sim):
    def step(self, between=None):
        """between, if given, is called in the middle of the step, when this step's positions and speeds are worked out and
        its forces are not: a job's own force law writes d.xfrc_applied and d.qfrc_applied there."""
        parts = self.finer.short_steps() if self.finer else 1
        if parts > 1:
            whole = self.m.opt.timestep
            self.m.opt.timestep = whole / parts
            try:
                for i in range(parts):      # what a robot's own motors do is worked out once per whole step, as always
                    self.one(self.finer.law if i else between)
            finally:
                self.m.opt.timestep = whole
        else:
            self.one(between)

    def one(self, between):
        if between is None:
            mujoco.mj_step(self.m, self.d)
        else:
            mujoco.mj_step1(self.m, self.d)
            between()
            mujoco.mj_step2(self.m, self.d)
        if self.watch:
            self.watch.pushes(self.downward(self.watch.geoms))

    def downward(self, geoms):
        d = self.d
        pairs = d.contact.geom
        if not any(g in pairs for g in geoms):
            return
        force = np.empty(6)
        for i, c in enumerate(d.contact):
            a, b = c.geom
            if (a in geoms) == (b in geoms):
                continue
            sign = 1 if b in geoms else -1
            mujoco.mj_contactForce(self.m, d, i, force)
            frame = c.frame.reshape(3, 3)
            if sign * (force[:3] @ frame[:, 2]) < 0:
                # MuJoCo reports the midpoint between the two surfaces.
                yield (a if b in geoms else b), c.pos - sign * c.dist * frame[0] / 2

    def contacts(self):
        out, force = [], np.zeros(6)
        for i in range(self.d.ncon):
            mujoco.mj_contactForce(self.m, self.d, i, force)
            out.append((int(self.d.contact[i].geom1), int(self.d.contact[i].geom2), abs(force[0])))
        return out


def make(kind, m, d):
    if kind == "mujoco":
        return MuJoCo(m, d)
    if kind not in SIMS:
        raise ValueError("unknown simulator")
    return import_module(f"{__name__}.{kind}").Sim(m, d)
