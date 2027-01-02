"""What every job shares: shapes, colours, common settings and the Task class.

Distances in the settings are millimetres, everything inside is metres. The table top
is z = 0 and the arm stands at the origin, facing +x.
"""
import mujoco
import numpy as np

from ..brains import Step
from ..props import NO_TWIST

BOX, CYL = mujoco.mjtGeom.mjGEOM_BOX, mujoco.mjtGeom.mjGEOM_CYLINDER
SLIDE, FREE = mujoco.mjtJoint.mjJNT_SLIDE, mujoco.mjtJoint.mjJNT_FREE
ORANGE, BLUE, GREY = (0.96, 0.45, 0.13, 1), (0.16, 0.44, 0.80, 1), (0.80, 0.82, 0.85, 1)
WOOD, DARK, GREEN = (0.80, 0.64, 0.45, 1), (0.22, 0.25, 0.30, 1), (0.18, 0.64, 0.36, 1)

# Settings every job has. (key, label, default, low, high, step, unit)
COMMON = [
    ("shift", "Moved from its usual spot", 60, -100, 100, 5, "mm"),
    ("knock", "Knocked while the arm is on its way", 0, -60, 60, 5, "mm"),
    ("knock_at", "Time of the knock", 0.6, 0.2, 6, 0.1, "s"),
    # The clock hits a quick brain when it already holds the part and a slow one on its way down. A height is the same moment for both.
    ("knock_high", "Or knocked when the hand is this far above", 0, 0, 200, 5, "mm"),       # 0: by the clock
    # 0 moves the part aside whatever is in the way, even through a finger. 1 pushes it with a force for 0.2 s (sims/push.py).
    ("knock_push", "Knocked by a push", 0, 0, 1, 1, ""),
    ("look", "Vary the light, colours and cameras", 0, 0, 1, 1, ""),
    # The position sensor's error: what the engine tells a brain about where things are is off by this much, in a
    # direction of its own for each thing. Called "camera error" until 30 December 2026; a brain that looks through a
    # camera itself never read it (engine/uses.py). The keys stay, so old job files still read.
    ("blur", "Position error, steady", 0, 0, 30, 1, "mm"),
    ("shake", "Position error, jumping", 0, 0, 30, 1, "mm"),
]
# For the jobs that carry one thing to another (a job's TAKES): shift and knock move the place it goes to, so the hand would
# take the same thing from the same spot in every start. This moves what it takes, and what that stands in or holds. 0: as before.
TAKEN = ("taken", "What the hand takes, moved too", 0, -100, 100, 5, "mm")
# Ready-made settings every job has. A job adds its own in PRESETS.
SITUATIONS = [
    ("Moved from its usual spot", dict()),
    ("In its usual spot", dict(shift=0)),
    ("Knocked on the way", dict(shift=0, knock=40)),
    ("Knocked later, at 1.2 s", dict(shift=0, knock=40, knock_at=1.2)),      # a camera that takes one picture has taken it by now
    ("Positions 25 mm off", dict(blur=25)),
]


# For a joint that friction holds. MuJoCo's friction gives way slowly under a push it should hold: with its usual settings a stiff drawer
# crept 16 mm in a second at half its drag. This is as firm as a step of 0.5 ms allows (engine/test_creep.py).
FIRM = dict(solref_friction=(0.001, 1), solimp_friction=(0.9999, 0.9999, 0.001, 0.5, 2))


def box(body, size, pos=(0, 0, 0), rgba=GREY, mass=None, friction=1.0, rank=2, **kw):
    """Where two things touch, the friction of the higher rank counts: table 0, fingertips 1, objects 2.

    Without the rank MuJoCo would use the fingertip's friction and ignore the object's.
    """
    geom = body.add_geom(type=BOX, size=size, pos=pos, rgba=rgba, friction=(friction, NO_TWIST, 0.001), condim=4,
                         priority=rank, solref=(0.004, 1), solimp=(0.95, 0.99, 0.001, 0.5, 2), **kw)
    if mass is not None:
        geom.mass = mass
    return geom


def loose(world, name, pos):
    body = world.add_body(name=name, pos=pos)
    body.add_joint(type=FREE, name=name)
    return body


def fixed(world, name, pos):
    """Stands still, but can be placed or knocked somewhere else."""
    return world.add_body(name=name, pos=pos, mocap=True)


class Task:
    UNITS = {}                # units of columns that no check uses, for the downloaded table: dict(height="mm")
    HANDS = 1           # how many hands the job takes
    DRAFT = False       # True keeps an unfinished job off the page, unless ENGINE_DRAFTS is set
    ORDER = 100         # place in the list, lowest first
    FIELDS = []
    SHOWN = ()          # the settings in sight on the page, where a job has more than somebody wants to read; the others stand under "More settings". Empty: all
    START = None        # where the page's 3D view looks from at first, for a job whose things are small beside the robot: dict(lookat, distance, azimuth,
                        # elevation), counted as in a film's VIEW. None: the usual place
    CHOICES = {}        # a setting that picks one of several ways: {key: (name of 0, name of 1, ...)}. The page shows the names, not the numbers
    PRESETS = []        # (name, settings) that make this job hard in its own way
    MOVES = None        # the object the shift and the knock apply to
    TAKES = ()          # where that is not what the hand takes: the bodies that `taken` moves, the thing and what it stands in or
                        # holds. A name stands for all bodies that begin with it (every bead). Gives the job the setting.
    THING = "block"     # what to call it in a sentence
    PRODUCTS = ()       # the real products it is built with, folders in engine/props; each run's record names them
    UPRIGHT = 0.0       # how far the hand is tipped sideways through the whole job, in radians: for flat fingers on a sloping edge
    ROBOTS = None       # the only robots that can do it, by key. None: every one that has the hands
    WHY_NOT = ""        # why the others aren't offered, in a few words
    NOT_FOR = {}        # robots that were tried and can't do it, by key, each with the reason in a few words
    HELD = False        # True where a tool is fixed to the hand: how hard the fingers press then changes nothing and isn't asked
    GRIPS = True        # whether the job needs something held in the gripper
    APART = ()          # pairs of parts that slide in one another and should not collide
    HOLD = 0.5          # the final checks must be true for this long at the end

    def __init_subclass__(cls, **kw):
        super().__init_subclass__(**kw)
        if cls.TAKES and all(f[0] != "taken" for f in cls.FIELDS):
            cls.FIELDS = [*cls.FIELDS, TAKEN]

    @classmethod
    def refuses(cls, body):
        """Why this robot isn't offered the job, in a few words, or nothing."""
        return cls.NOT_FOR.get(body) or (cls.WHY_NOT or "Can't do this task yet" if cls.ROBOTS and body not in cls.ROBOTS else "")

    def __init__(self, settings, tip=0.01):
        self.s, self.tip = settings, tip    # tip: how far closed fingers reach past the grip point
        self.opening, self.hand_name, self.failure = None, "", ""   # the open hand's (width, height) in metres and its name; a sentence if the job cannot be done with it
        self.jaws, self.spots = ((), ()), {}    # each hand's finger bodies, and where a body wants a two-handed job laid out; the run sets both
        self.sim = None                     # the simulator in use; the run sets it
        self.scan, self.take = None, "shape"     # the key of a scanned shape the loose part has, in place of a box (engine/scans.py), and whether the hand takes it where the shape says or like the box around it; the run sets both

    def free_wrist(self, steps):
        """For a move with no required grip direction, use the hand's comfortable angle."""
        for step in steps:
            step.yaw = self.spots.get("neutral", 0.0)
            step.grip *= self.spots.get("pinch", 1)
        return steps

    def scatter(self, seed):
        """Things that lie a little off their spots at the start, beside what shift and taken move: {name: (x, y) in metres}."""
        return {}

    def hint(self):
        """One more sentence for a run that lost its grip, if the job knows why that happens."""
        return ""

    def holds(self, m, hand, name):
        """Whether at least two fingers of that hand are on one named shape."""
        g = m.geom(name).id
        on = {m.body(m.geom_bodyid[x]).name for a, b, _ in self.sim.contacts() for x, y in ((a, b), (b, a)) if y == g}
        return sum(f in on for f in self.jaws[hand]) >= 2

    def load(self, m, name):
        """Newtons pressing on one named shape, added up over everything touching it."""
        g = m.geom(name).id
        return sum((n for a, b, n in self.sim.contacts() if g in (a, b)), 0.0)

    def pos(self, d, name):
        return d.body(name).xpos.copy()

    def height(self, m, d, name):
        """Lowest point above the table in mm, including tilted and offset parts."""
        body = d.body(name)
        up = body.xmat[6:]
        start = m.body_geomadr[body.id]
        bottom = np.inf
        # All simulators update body poses. Shape poses can be stale, so use their local offsets and rotations.
        rotation = np.empty(9)
        for g in range(start, start + m.body_geomnum[body.id]):
            mujoco.mju_quat2Mat(rotation, m.geom_quat[g])
            axis = up @ rotation.reshape(3, 3)
            size = m.geom_size[g]
            kind = m.geom_type[g]
            if kind == BOX:
                extent = abs(axis) @ size
            elif kind == CYL:
                extent = np.hypot(*axis[:2]) * size[0] + abs(axis[2]) * size[1]
            elif kind == mujoco.mjtGeom.mjGEOM_CAPSULE:
                extent = size[0] + abs(axis[2]) * size[1]
            elif kind == mujoco.mjtGeom.mjGEOM_MESH:        # a scanned shape: its lowest corner
                mesh = m.geom_dataid[g]
                extent = -(m.mesh_vert[m.mesh_vertadr[mesh]:m.mesh_vertadr[mesh] + m.mesh_vertnum[mesh]] @ axis).min()
            else:
                raise ValueError(f"Unsupported shape for height of {name}")
            bottom = min(bottom, up @ m.geom_pos[g] - extent)
        return 1000 * (body.xpos[2] + bottom)

    def speed(self, d, name):
        return float(np.linalg.norm(d.joint(name).qvel[:3]) * 1000)


def believing(task, settings):
    """The same job as the brain has it in mind, with numbers of its own: a block it takes for 40 mm wide that is really 44.
    What the job works out from its settings when it is made comes from the believed ones. Everything that happens during
    the run (the simulator, whether the nail is already flush) is shared with the real job, so the steps still follow it."""
    kind = type(task)
    real, live = task.__dict__, {"tip", "opening", "hand_name", "failure", "jaws", "spots", "sim", "scan", "take"}
    own = {k: v for k, v in kind(settings).__dict__.items() if k not in live}

    class Mind(kind):
        KIND = kind

        def __getattribute__(self, name):
            return own[name] if name in own else real[name] if name in real else super().__getattribute__(name)

        def __setattr__(self, name, value):
            (own if name in own else real)[name] = value

    return object.__new__(Mind)
