import mujoco
import numpy as np

from ._keeps import keeps
from .base import BLUE, DARK, GREEN, NO_TWIST, ORANGE, Step, Task, box, fixed, loose


class Carry(Task):
    UNITS = dict(height="mm")
    HANDS = 2
    name = "Carry the tray with both hands"
    about = "Take a handle in each hand. Lift the tray and set it on the green mat without losing the ball."
    MOVES, THING = "tray", "tray"
    FIELDS = [("mass", "Tray weight", 240, 100, 1800, 20, "g"),
              ("grip", "Handle friction", 0.9, 0.05, 1.5, 0.05, ""),
              ("rim", "Rim height", 14, 2, 30, 2, "mm")]
    PRESETS = [("Heavy and slippery", dict(mass=1200, grip=0.1))]

    def usual(self):
        # Side-by-side arms take a handle each along y. Leave room for the longer side before the mat.
        mat_y = self.spots.get("tray_along_y", 0.155)
        return {"tray": np.array([0.5, -0.115, 0.005]), "mat": np.array([0.5, mat_y, 0.001])}

    def build(self, w):
        u = self.usual()
        self.turned = "tray_along_y" in self.spots
        self.mat = (0.09, 0.16) if self.turned else (0.16, 0.09)
        box(fixed(w, "mat", u["mat"]), (*self.mat, 0.001), rgba=GREEN)
        tray = loose(w, "tray", u["tray"])
        if self.turned:
            tray.quat = (1, 0, 0, 1)
        mass, h = self.s["mass"] / 1000, self.s["rim"] / 2000
        box(tray, (0.14, 0.075, 0.005), rgba=BLUE, mass=0.6 * mass)
        for i, side in enumerate((-1, 1)):
            box(tray, (0.003, 0.069, h), (side * 0.086, 0, 0.005 + h), BLUE, mass * 0.025)
            box(tray, (0.089, 0.003, h), (0, side * 0.072, 0.005 + h), BLUE, mass * 0.025)
            box(tray, (0.016, 0.016, 0.032), (side * 0.115, 0, 0.037), DARK,
                mass * 0.15, self.s["grip"], name=f"handle{i}")
        ball = loose(w, "ball", u["tray"] + [0, self.s["shift"] / 1000, 0.026])
        ball.add_geom(type=mujoco.mjtGeom.mjGEOM_SPHERE, size=(0.021, 0, 0), rgba=ORANGE, mass=0.04,
                      condim=6, priority=3, friction=(0.45, NO_TWIST, 0.001), solref=(0.004, 1))
        self.start, self.carried = None, 0

    def steps(self):
        steps = []

        def offset(hand):
            end = (2 * hand - 1) * 0.115
            return (0, end) if self.turned else (end, 0)

        def handle(hand, z, where="tray"):
            return lambda v: v.at(where) + [*offset(hand), z]

        for i in ((0, 1) if self.turned else (1, 0)):
            steps += [Step("Reach over the handle", handle(i, 0.15), hand=i),
                      Step("Lower the hand", handle(i, 0.047), hand=i, speed=0.15, wait=0.2),
                      Step("Grip the handle", hand=i, grip=1, wait=0.6)]

        # One command per tick. Alternate hands so each advances every 40 ms.
        speed, lift, travel = self.spots.get("tray_motion", (0.24, 1.1, 4.5 if self.turned else 3.4))

        def together(name, where, height, seconds):
            center = None

            def target(v):
                nonlocal center
                if center is None:
                    center = v.at(where)[:2]
                step.hand = 1 - step.hand
                x, y = offset(step.hand)
                return [center[0] + x, center[1] + y, height]

            # Along y, the previous hand passes through the next hand's goal. Use the full travel time.
            step = Step(name, target, grip=1, speed=speed, tol=0 if self.turned else 0.006, limit=seconds)
            return step

        steps += [together("Lift both ends", "tray", 0.15, lift),
                  together("Carry it across", "mat", 0.15, travel),
                  together("Set it down", "mat", 0.054, lift)]
        for i in (1, 0):
            steps.append(Step("Release the handle", hand=i, wait=0.35))
        for i in (1, 0):
            steps.append(Step("Lift clear", handle(i, 0.16, "mat"), hand=i))
        if self.turned:
            for step in steps:
                step.yaw = -np.pi / 2
        return steps

    def measure(self, m, d):
        p, mat = self.pos(d, "tray"), self.pos(d, "mat")
        rot = d.body("tray").xmat.reshape(3, 3)
        x, y, z = rot.T @ (self.pos(d, "ball") - p)
        # Count only uninterrupted travel with both handles in hand and every corner clear.
        extent = abs(rot) @ [0.14, 0.075, 0.005]
        held = [keeps(self, m, hand, f"handle{hand}") for hand in (0, 1)]
        if p[2] - extent[2] >= 0.06 and all(kept for kept, _ in held):
            if self.start is None:
                self.start = p[1]
            if all(on for _, on in held):
                self.carried = max(self.carried, 1000 * (p[1] - self.start))
        else:
            self.start = None
        over = abs(p[:2] - mat[:2]) + extent[:2] - self.mat
        return dict(carried=self.carried, outside_tray=1000 * max(0, abs(x) - 0.083, abs(y) - 0.069, -z),
                    overhang=1000 * max(0, *over), base_centre_z=1000 * p[2], height=self.height(m, d, "tray"),
                    speed=self.speed(d, "tray"))

    def checks(self):
        return [("Carried with both hands at least 60 mm up", "carried", ">=", 100, "mm"),
                ("Ball stayed inside", "outside_tray", "never >", 0, "mm outside the sides or below the centre of the base"),
                ("Tray is on the mat", "overhang", "<=", 0, "mm beyond the mat"),
                ("Tray is down", "base_centre_z", "<=", 10, "mm above the table at the centre of the base"),
                ("Tray has stopped", "speed", "<=", 10, "mm/s"),
                ("Both hands let go", "touch", "<=", 0, "contacts")]
