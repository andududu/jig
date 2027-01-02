import mujoco
import numpy as np

from .base import BLUE, GREEN, GREY, NO_TWIST, ORANGE, Step, Task, box, fixed, loose


def dish(w, name, pos, x, y, color):
    body = fixed(w, name, pos)
    box(body, (x + 0.006, y + 0.006, 0.003), (0, 0, 0.003), color)
    for side in (-1, 1):
        box(body, (0.003, y + 0.006, 0.024), (side * (x + 0.003), 0, 0.03), color)
        box(body, (x, 0.003, 0.024), (0, side * (y + 0.003), 0.03), color)


class Scoop(Task):
    name = "Scoop the beads"
    about = "Scoop beads from the tub and tip them into the green bowl. The beads stand in for powder."
    FIELDS = [("need", "Beads to put in the bowl", 4, 1, 10, 1, ""), ("size", "Bead diameter", 18, 4, 22, 2, "mm"),
              ("width", "Scoop width", 76, 28, 108, 4, "mm")]
    PRESETS = [("All ten in one scoop", dict(need=10))]
    MOVES, THING = "scoop", "scoop"

    def usual(self):
        return {"scoop": np.array([0.43, -0.30, 0.065]), "tub": np.array([0.50, 0, 0]),
                "bowl": np.array([0.55, 0.19, 0])}

    def build(self, w):
        u, h, r = self.usual(), self.s["width"] / 2000, self.s["size"] / 2000
        dish(w, "tub", u["tub"], 0.11, 0.07, GREY)
        dish(w, "bowl", u["bowl"], 0.085, 0.08, GREEN)
        scoop = loose(w, "scoop", u["scoop"])
        box(scoop, (0.015, 0.017, 0.042), (0, 0, -0.021), ORANGE, 0.065)
        box(scoop, (0.059, h + 0.003, 0.001), (0.041, 0, -0.064), BLUE, 0.025, friction=0.25)
        box(scoop, (0.002, h, 0.015), (0.017, 0, -0.048), BLUE, 0.008)
        for side in (-1, 1):
            box(scoop, (0.042, 0.0015, 0.015), (0.058, side * (h + 0.0015), -0.048), BLUE, 0.006)
        for i in range(10):
            pos = u["tub"] + [0.060 + 0.025 * (i // 5), 0.026 * (i % 5 - 2), 0.006 + r]
            bead = loose(w, f"bead{i}", pos)
            bead.add_geom(type=mujoco.mjtGeom.mjGEOM_SPHERE, size=(r, 0, 0), rgba=ORANGE,
                          mass=0.003 * (r / 0.009) ** 3, condim=6, priority=3, friction=(0.35, NO_TWIST, 0.0007), solref=(0.004, 1))

    def steps(self):
        # Tip the lip up a little if beads roll off during the lift.
        tilt = self.spots.get("scoop_tilt", 0)
        # With the lip up we can carry faster and pour with a shorter turn.
        lift, carry, pour, tip_time, level_time = (0.25, 0.25, 0.6, 1.35, 1) if tilt else (0.12, 0.14, 0.9, 2, 1.6)
        tub = lambda v, x, z: v.at("tub") + [x, 0, z]
        return [
            Step("Reach over the handle", lambda v: v.at("scoop") + [0, 0, 0.12]),
            Step("Lower the hand", lambda v: v.at("scoop"), speed=0.18, wait=0.2),
            Step("Grip the handle", grip=1, wait=1.0, feel=True),
            Step("Lift", lambda v: np.array([*v.tcp[:2], 0.18]), grip=1, speed=0.22),
            Step("Move over the tub", lambda v: tub(v, -0.07, 0.18), grip=1, speed=0.24),
            Step("Lower the scoop", lambda v: tub(v, -0.07, 0.070), grip=1, speed=0.15, wait=0.2),
            Step("Slide under the beads", lambda v: tub(v, 0.009, 0.070), grip=1, speed=0.085, wait=0.2, limit=1.3),
            Step("Lift the scoopful", lambda v: tub(v, 0.009, 0.19), grip=1, speed=lift, tilt=tilt),
            Step("Carry it to the bowl", lambda v: v.at("bowl") + [-0.085, 0, 0.19], grip=1, speed=carry, wait=0.25, tilt=tilt),
            Step("Tip into the bowl", grip=1, tilt=pour, wait=tip_time),
            Step("Level the scoop", grip=1, wait=level_time),
        ]

    def measure(self, m, d):
        bowl = self.pos(d, "bowl")
        offsets = (self.pos(d, f"bead{i}") - bowl for i in range(10))
        inside = sum(abs(x) < 0.085 and abs(y) < 0.08 and 0.006 < z < 0.054 for x, y, z in offsets)
        return dict(inside=int(inside))

    def checks(self):
        return [("Beads in the bowl", "inside", ">=", self.s["need"], "beads")]
