import mujoco
import numpy as np

from ._finish import left
from .base import BLUE, DARK, ORANGE, WOOD, Step, Task, box, loose


class Dustpan(Task):
    HANDS = 2
    DRAFT = True        # not finished
    name = "Sweep the crumbs into the dustpan"
    about = "Hold the dustpan flat with one hand. Sweep the round crumbs over its lip with the other and put the brush down."
    FIELDS = [("width", "Brush width", 128, 40, 144, 4, "mm"),
              ("size", "Crumb diameter", 16, 4, 20, 2, "mm"),
              ("lip", "Height of the lip", 1, 0.5, 14, 0.5, "mm")]
    PRESETS = [("A narrow brush", dict(width=40))]
    MOVES, THING = "brush", "brush"

    def usual(self):
        return {"brush": np.array([0.47, -0.24, 0.055]), "pan": np.array([0.47, 0.06, 0])}

    def build(self, w):
        u = self.usual()
        pan = loose(w, "pan", u["pan"])
        box(pan, (0.085, 0.064, 0.0005), (0, 0.064, 0.0005), BLUE, 0.08, 0.5)
        h = (self.s["lip"] - 0.1) / 2000
        box(pan, (0.085, 0.002, h), (0, -0.002, h + 0.0001), BLUE, 0.005, 0.3)
        for side in (-1, 1):
            box(pan, (0.002, 0.064, 0.015), (side * 0.083, 0.064, 0.016), BLUE, 0.02)
        box(pan, (0.081, 0.002, 0.015), (0, 0.126, 0.016), BLUE, 0.02)
        box(pan, (0.02, 0.037, 0.008), (0.057, 0.165, 0.008), BLUE, 0.03)
        box(pan, (0.017, 0.018, 0.031), (0.057, 0.184, 0.047), DARK, 0.03, name="handle")

        brush = loose(w, "brush", u["brush"])
        width = self.s["width"] / 2000
        box(brush, (0.017, 0.018, 0.024), rgba=ORANGE, mass=0.04, name="grip")
        box(brush, (width, 0.012, 0.006), (0, 0, -0.030), WOOD, 0.02)
        box(brush, (width, 0.009, 0.0095), (0, 0, -0.0455), DARK, 0.02, 0.2)

        r = self.s["size"] / 2000
        self.swept = set()
        for i, y in enumerate((-0.068, -0.026, -0.053, 0.006, -0.038)):
            crumb = loose(w, f"crumb{i}", (0.47 + 0.024 * (i - 2), y, r))
            crumb.add_geom(type=mujoco.mjtGeom.mjGEOM_SPHERE, size=(r, 0, 0), rgba=(0.61, 0.27, 0.09, 1),
                           mass=0.002 * (r / 0.008) ** 3, condim=6, priority=3, friction=(0.4, 0.0005, 0.0008),
                           solref=(0.004, 1))

    def steps(self):
        handle = lambda v: v.at("pan") + [0.057, 0.184, 0.052]
        return [
            Step("Reach for the pan", lambda v: handle(v) + [0, 0, 0.073], hand=1, speed=0.5),
            Step("Lower the second hand", handle, hand=1, speed=0.25, wait=0.1),
            Step("Hold the pan flat", hand=1, grip=1, wait=1.0, feel=True),
            Step("Reach over the brush", lambda v: v.at("brush") + [0, 0, 0.08], speed=0.5),
            Step("Lower the first hand", lambda v: v.at("brush"), speed=0.25, wait=0.1),
            Step("Grip the brush", grip=1, wait=1.0, feel=True),
            Step("Lift", lambda v: [*v.tcp[:2], 0.086], grip=1),
            Step("Move behind the crumbs", lambda v: v.at("pan") + [0, -0.17, 0.086], grip=1),
            Step("Lower the brush", lambda v: v.at("pan") + [0, -0.17, 0.059], grip=1, speed=0.18, wait=0.06),
            Step("Sweep into the pan", lambda v: v.at("pan") + [0, 0.012, 0.059], grip=1, speed=0.17, wait=0.08, limit=1.4),
            Step("Lift the brush", lambda v: [*v.tcp[:2], 0.092], grip=1),
            Step("Draw it back", lambda v: [0.47, -0.1, 0.092], grip=1, speed=0.5),
            Step("Put it down", lambda v: [0.47, -0.1, 0.06], grip=1, speed=0.16),
            Step("Let go of the brush", wait=0.22),
            Step("Lift the first hand", lambda v: [0.47, -0.1, 0.14]),
            Step("Let go of the pan", hand=1, wait=0.22),
            Step("Lift clear", lambda v: handle(v) + [0, 0, 0.085], hand=1),
        ]

    def measure(self, m, d):
        pan = d.body("pan")
        flat = pan.xmat[8] > 0.999 and abs(pan.xpos[2]) < 0.002
        held = flat and self.holds(m, 1, "handle") and self.holds(m, 0, "grip")
        r = self.s["size"] / 2000
        inside = 0
        for i in range(5):
            name = f"crumb{i}"
            x, y, z = pan.xmat.reshape(3, 3).T @ (self.pos(d, name) - pan.xpos)
            if abs(x) + r <= 0.0815 and r <= y <= 0.1245 - r and r <= z <= 0.031:
                if held:
                    self.swept.add(i)
                if self.speed(d, name) <= 10:
                    inside += 1
        return dict(swept=len(self.swept), inside=inside, kept=left(self, m, inside == 5 and flat and self.speed(d, "pan") <= 10))

    def checks(self):
        return [("Swept in while both hands held their tools", "swept", ">=", 5, "crumbs"),
                ("Crumbs resting in the pan", "inside", ">=", 5, "crumbs"),
                ("Pan flat and full with both hands clear", "kept", ">=", 1, "pan")]
