"""A knock as a push: a steady force on the part's centre of mass for 0.2 s, in place of moving the part aside.

The other kind of knock moves the part a little every step whatever is in the way, so a part between the fingers
goes through a finger. A push is a force like any other: a held part stays held, a part against a finger stays
behind it.

The setting stays a distance. The force is the one that slides the part that far on the table when nothing else
touches it, worked out once from the built scene: with a the acceleration during the push of length T,

    d = a T^2 / 2 + (a T)^2 / (2 mu g)        F = m (a + mu g)

mu is the friction between the part and the table as MuJoCo pairs the two (a pair named in the scene, else the
surface of higher rank, else the larger). The same force goes into every simulator; it is never fitted to one.

In MuJoCo a free part no taller than it is wide lands within a tenth of the distance (20, 40, 60 mm at widths
30, 40, 55 and friction 0.8: 9 of 9). The distance holds while force over weight stays at or a little under width
over height. Past that the part leans and comes short, or falls over: a taller part, or a cube with friction 1
(the stack's blue block: 24 mm for 40, leaning 35 degrees). It is pushed all the same, and the run says how far it
leaned and whether it `tipped`. A part with something lying on it is pressed down harder than its own weight and
hardly moves (the carried tray with its ball: 1.3 mm for 40).
A twentieth more or less friction than the scene says moves a 40 mm push to 29.0 or 52.0 mm.
.
"""
import math
from functools import lru_cache

import mujoco
import numpy as np

from . import EVERY, PUSHES

SECONDS, G = 0.2, 9.81
TIPPED, WATCH = 45, 1.0       # degrees from how it stood when the push began; seconds after that in which it is looked at, whatever leans it
STILL, FOR = 0.001, 0.02      # m/s and seconds: slower than this for this long after the push, and the part has come to rest
EVERY_S = 0.005               # how often it is asked whether the robot touches the part yet


def _loose(m, body):
    return m.body_mocapid[body] < 0 and m.body_jntnum[body] == 1 and m.jnt_type[m.body_jntadr[body]] == mujoco.mjtJoint.mjJNT_FREE


@lru_cache(maxsize=None)
def _fixture(task):
    """Whether the part a task's knock applies to is fixed in place. Read once from the scene as built for the Franka Panda:
    it is the same part on every robot."""
    from ..run import build, fields
    job, m, _ = build(dict(body="panda", task=task, settings={f[0]: f[2] for f in fields(task)}))
    return not _loose(m, m.body(job.MOVES).id)


def refused(task, sim):
    """Why this job can't have its knock as a push, in a sentence, or None."""
    if sim not in PUSHES:
        return f"{EVERY[sim]['name']} can't push a part yet. Without the push (knock_push 0) the knock moves it aside. Or pick another simulator."
    if _fixture(task):
        return "This task's part is fixed in place, so it can't be pushed. Without the push (knock_push 0) the knock moves it aside."


def friction(m, body, floor="table"):
    """Between the part's lowest solid shape and the table, as MuJoCo itself would pair them."""
    t = m.geom(floor).id
    solid = [g for g in range(m.ngeom) if m.body_rootid[m.geom_bodyid[g]] == m.body_rootid[body] and (m.geom_contype[g] or m.geom_conaffinity[g])]
    if not solid:
        raise ValueError("This task's part has no surface to slide on, so it can't be pushed.")
    d = mujoco.MjData(m)
    mujoco.mj_kinematics(m, d)
    g = min(solid, key=lambda g: d.geom_xpos[g][2] - m.geom_rbound[g])
    for k in range(m.npair):
        if {int(m.pair_geom1[k]), int(m.pair_geom2[k])} == {g, t}:
            return float(m.pair_friction[k][0])
    if m.geom_priority[g] != m.geom_priority[t]:
        return float(m.geom_friction[g if m.geom_priority[g] > m.geom_priority[t] else t][0])
    return float(max(m.geom_friction[g][0], m.geom_friction[t][0]))


def force(mm, mass, mu, seconds=SECONDS):
    """Newtons that slide a free part of this mass mm far on a surface with friction mu."""
    a, b = seconds ** 2 / (2 * mu * G), seconds ** 2 / 2
    return mass * ((-b + math.sqrt(b * b + 4 * a * abs(mm) / 1000)) / (2 * a) + mu * G)


def turning(mm, mu, width, height, seconds=SECONDS):
    """How near a pushed block is to turning over its edge: force over weight, against width over height. At 1 a rigid
    block starts to turn."""
    return force(mm, 1, mu, seconds) / G * height / width


# Where a pushed block stayed upright in MuJoCo, PyBullet and Drake alike: bare pushes of blocks 20 to 55 mm wide, no taller
# than wide, 100 to 1,500 g. Drake's first block past 20 degrees is at a
# ratio of 0.748 (0.597 for a 20 mm block with friction 0.95); the friction bound came from one flat block at 1,500 g.
UPRIGHT, UPRIGHT_FRICTION = 0.65, 0.8


def upright(mm, mu, width, height):
    """Whether a push of this block lies where none leaned past 20 degrees in any of the three simulators. For a list to
    draw inside; a run's own report still says what its block did."""
    return turning(mm, mu, width, height) <= UPRIGHT and mu <= UPRIGHT_FRICTION


class Push:
    def __init__(self, m, d, name, mm, sim):
        self.m, self.d, self.body = m, d, m.body(name).id
        if not _loose(m, self.body):        # run.clean has refused this already (refused, above)
            raise ValueError("This task's part is fixed in place and can't be pushed.")
        self.mu = friction(m, self.body)
        self.newtons = force(mm, float(m.body_subtreemass[self.body]), self.mu)
        self.along = math.copysign(self.newtons, mm)
        self.steps, self.stood, self.began, self.lean = 0, None, None, None
        self.speed = slice(a := int(m.jnt_dofadr[m.body_jntadr[self.body]]), a + 3)        # where its speed stands, in every simulator
        self.place, self.went, self.went_at, self.quiet = None, None, None, 0
        # The robot's first touch of the part after the push began. From then on the hand moves the part, not the push.
        solid = [g for g in range(m.ngeom) if m.geom_contype[g] or m.geom_conaffinity[g]]
        self.sim, self.mine = sim, {g for g in solid if m.body_rootid[m.geom_bodyid[g]] == m.body_rootid[self.body]}
        self.robot = {g for g in solid if m.body_gravcomp[m.geom_bodyid[g]]}        # the arm carries its own weight, nothing else in a scene does
        self.touched_at, self.alone, self.asked = None, None, -1.0

    def on(self):
        """One more step of pushing, sideways along y as the other knock moves it."""
        if self.stood is None:
            self.stood, self.began, self.lean = self.d.xmat[self.body].reshape(3, 3)[:, 2].copy(), self.d.time, 0.0
            self.place = float(self.d.xpos[self.body][1])
        self.d.xfrc_applied[self.body, :3] = 0, self.along, 0
        self.steps += 1
        self._look()

    def off(self):
        if self.stood is None:
            return
        self.d.xfrc_applied[self.body, :3] = 0
        self._look()
        if self.went is None:       # how far it went: when it has come to rest, or the robot touches it, or after a second if it still rolls
            self.quiet = self.quiet + 1 if np.linalg.norm(self.d.qvel[self.speed]) < STILL else 0
            if self.quiet * self.m.opt.timestep >= FOR or self.d.time - self.began >= WATCH:
                self._reached()

    def _reached(self):
        self.went, self.went_at = 1000 * (float(self.d.xpos[self.body][1]) - self.place), self.d.time - self.began

    def _look(self):
        after = self.d.time - self.began
        if self.touched_at is None and after <= WATCH and after - self.asked >= EVERY_S - 1e-9:
            self.asked = after
            if any((a in self.robot and b in self.mine) or (b in self.robot and a in self.mine) for a, b, _ in self.sim.contacts()):
                self.touched_at, self.alone = after, self.lean
                if self.went is None:
                    self._reached()
        if self.d.time - self.began <= WATCH:
            self.lean = max(self.lean, float(np.degrees(np.arccos(np.clip(self.d.xmat[self.body].reshape(3, 3)[:, 2] @ self.stood, -1, 1)))))

    def report(self):
        """What a pushed run says beside `knocked` and `at_knock`. Everything after `seconds` is None if the push never came.

        touched_at_s    when the robot first touched the part, counted from the push's start (0.0: it had it already);
                        None if not within a second. Asked every 5 ms.
        went_mm         how far the part went along the push, with the knock's sign, read when it had come to rest, or when
                        the robot touched it, or after a second, whichever came first. went_at_s says when.
        lean_before_touch_deg, tipped_before_touch
                        the most the part leaned until the robot touched it, or for a second; tipped is more than 45 degrees.
                        This is what the push did to the part.
        lean_deg, tipped
                        the same over the whole second, the hand included: a hand that takes a cube and turns it counts here.
        """
        dt = self.m.opt.timestep
        if self.began is not None and self.went is None:       # the run ended before either
            self._reached()
        alone = self.lean if self.touched_at is None else self.alone
        return dict(force_n=round(self.newtons, 3), impulse_ns=round(self.newtons * self.steps * dt, 4), friction=round(self.mu, 3),
                    seconds=round(self.steps * dt, 3),
                    touched_at_s=None if self.touched_at is None else round(self.touched_at, 3),
                    went_mm=None if self.went is None else round(self.went, 1), went_at_s=None if self.went is None else round(self.went_at, 2),
                    lean_before_touch_deg=None if alone is None else round(alone, 1), tipped_before_touch=None if alone is None else alone > TIPPED,
                    lean_deg=None if self.lean is None else round(self.lean, 1), tipped=None if self.lean is None else self.lean > TIPPED)
