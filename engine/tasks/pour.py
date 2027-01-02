import mujoco
import numpy as np

from .base import BLUE, GREEN, GREY, NO_TWIST, ORANGE, Step, Task, box, loose
from .scoop import dish


class Pour(Task):
    UNITS = dict(height="mm")
    ORDER = 60
    name = "Pour from the jug"
    about = "Pick up the jug by its handle, pour the blue beads into the green bowl and put the jug back. The beads stand in for liquid."
    FIELDS = [("fill", "Beads in the jug", 4, 2, 8, 1, ""), ("bowl", "Bowl width", 80, 40, 180, 4, "mm"),
              ("mass", "Jug weight", 120, 40, 1500, 20, "g")]
    PRESETS = [("Heavy jug and a small bowl", dict(fill=8, mass=900, bowl=40))]
    MOVES, THING = "bowl", "bowl"
    TAKES = ("jug", "bead")        # the jug and every bead in it

    def usual(self):
        return {"jug": np.array([0.425, -0.15, 0.076]), "bowl": np.array([0.46, 0.13, 0.0])}

    def build(self, w):
        u, half = self.usual(), self.s["bowl"] / 2000
        self.stood = None
        dish(w, "bowl", u["bowl"], half, half, GREEN)
        # The origin is the grip point. The jug is ahead of the handle so the lip drops as the wrist turns.
        jug = loose(w, "jug", u["jug"])
        part = self.s["mass"] / 1000 / 7
        box(jug, (0.014, 0.018, 0.032), (0, 0, -0.012), ORANGE, part)
        box(jug, (0.013, 0.009, 0.005), (0.022, 0, -0.038), ORANGE, part)
        box(jug, (0.030, 0.030, 0.003), (0.060, 0, -0.073), GREY, part)
        for side in (-1, 1):
            box(jug, (0.0015, 0.030, 0.034), (0.060 + side * 0.0285, 0, -0.036), GREY, part)
            box(jug, (0.027, 0.0015, 0.034), (0.060, side * 0.0285, -0.036), GREY, part)
        for i in range(round(self.s["fill"])):
            spot = u["jug"] + [0.048 + (i % 2) * 0.024, (i // 2 % 2 - 0.5) * 0.024, -0.059 + (i // 4) * 0.023]
            bead = loose(w, f"bead{i}", spot)
            bead.add_geom(type=mujoco.mjtGeom.mjGEOM_SPHERE, size=(0.011, 0, 0), rgba=BLUE, mass=0.004,
                          priority=3, condim=3, friction=(0.3, NO_TWIST, 0.0003), solref=(0.004, 1))

    def steps(self):
        def take(v):
            self.home = v.at("jug")
            return self.home

        turn = self.spots.get("pour_turn", np.pi / 2)       # which way it pours: 0 is forward, away from the robot
        return [
            Step("Reach over the handle", lambda v: v.at("jug") + [0, 0, 0.09]),
            Step("Go down", take, speed=0.23, tol=0.004),
            Step("Grip the handle", grip=1, wait=0.6),
            Step("Lift", lambda v: self.home + [0, 0, 0.114], grip=1),
            # Pour sideways to give the wrist room to turn.
            # The beads roll forward as they leave the lip. Aim a little short.
            Step("Carry it to the bowl", lambda v: v.at("bowl") + [-0.024 * np.cos(turn), -0.024 * np.sin(turn), 0.19], grip=1, speed=0.4, yaw=turn, wait=0.25),
            Step("Pour", grip=1, yaw=turn, tilt=1.8, wait=2.95),
            Step("Tip it back", grip=1, yaw=turn, wait=2.55),
            Step("Carry it back", lambda v: self.home + [0, 0, 0.114], grip=1, speed=0.4),
            Step("Put it down", lambda v: self.home + [0, 0, 0.004], grip=1, speed=0.18, limit=1.5),
            Step("Let go", wait=0.25),
            Step("Back away", lambda v: self.home + [0, 0, 0.10]),
        ]

    def measure(self, m, d):
        bowl, half, n = self.pos(d, "bowl"), self.s["bowl"] / 2000, round(self.s["fill"])
        offsets = (self.pos(d, f"bead{i}") - bowl for i in range(n))
        inside = sum(abs(x) < half and abs(y) < half and 0.006 < z < 0.054 for x, y, z in offsets)
        lean = np.degrees(np.arccos(np.clip(d.body("jug").xmat[8], -1, 1)))
        p = self.pos(d, "jug")
        if self.stood is None:      # the first reading, before anything has moved: where this run's jug stands
            self.stood = p[:2].copy()
        return dict(inside=100 * inside / n, lean=float(lean), grip_z=p[2] * 1000, height=self.height(m, d, "jug"),
                    off=np.linalg.norm(p[:2] - self.stood) * 1000)

    def checks(self):
        return [("Beads in the bowl", "inside", ">=", 90, "%"),
                ("Jug is standing upright", "lean", "<=", 8, "degrees"),
                ("Jug is back on the table", "grip_z", "<=", 80, "mm above the table at the grip point"),
                ("Jug is back in its place", "off", "<=", 30, "mm from the start"),
                ("Gripper has let go", "touch", "<=", 0, "contacts")]
