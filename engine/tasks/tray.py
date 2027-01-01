import numpy as np

from ._finish import left
from ._part import Part, dimensions
from .base import BLUE, ORANGE, Step, Task, box, fixed


class Tray(Part, Task):
    UNITS = dict(height="mm")
    ORDER = 10
    name, about = "Put the block in the tray", "Pick up the block, carry it over and let go of it inside the tray."
    FIELDS = dimensions(deepest=160, tallest=220) + [("mass", "Block weight", 100, 20, 4000, 20, "g"),
                             ("grip", "Block friction", 0.8, 0.1, 1.5, 0.1, "")]
    PRESETS = [("Heavy and slippery", dict(mass=1500, grip=0.1)), ("Wide block", dict(size=120)),
               ("Smooth 4 kg block", dict(mass=4000, grip=0.2)),
               ("A wide box, gripped on its narrow side", dict(size=36, depth=100, height=40)),
               ("Upright cylinder", dict(shape=1, size=46, height=56)),
               ("Heavy at one end", dict(shift=0, size=110, depth=36, height=40, mass=1500, grip=0.2, offset=32)),
               ("Heavier with more friction", dict(shift=0, size=110, depth=36, height=40, mass=2500, grip=0.3, offset=32))]
    MOVES = "block"

    def usual(self):
        return {"block": np.array([0.48, -0.18, self.half[2]]), "tray": np.array([0.48, 0.20, 0.004])}

    def build(self, w):
        u = self.usual()
        self.part(w, "block", u["block"], ORANGE, self.s["grip"])
        tray = fixed(w, "tray", u["tray"])
        box(tray, (0.085, 0.085, 0.004), rgba=BLUE)
        for x, y, a, b in ((0.085, 0, 0.004, 0.089), (-0.085, 0, 0.004, 0.089), (0, 0.085, 0.089, 0.004), (0, -0.085, 0.089, 0.004)):
            box(tray, (a, b, 0.016), (x, y, 0.014), BLUE)

    def steps(self):
        top = self.tall / 1000
        # A part taller than the fingers are long is taken this far above its middle: the palm stops on its top otherwise
        # and pushes it over. Everything after that is that much higher too. Zero for the usual block.
        hold = self.high() / 1000
        up = np.array([0, 0, max(0.16, top / 2 + hold + 0.06)])
        over = max(0.20, 0.06 + top / 2 + hold)       # carried with its underside at least 60 mm over the table
        drop = lambda v, z: v.at("tray") * [1, 1, 0] + [0, 0, z] - v.carry("block") * [1, 1, 0]
        held = lambda v: np.linalg.norm(v.at("block") - v.tcp) < 0.05 + hold
        return self.grasp([
            Step("Reach over the block", lambda v: v.at("block") + self.spot() + up),
            Step("Go down", lambda v: v.at("block") + self.spot() + [0, 0, 0.002 + hold], speed=0.2, tol=0.004),
            Step("Close the gripper", grip=1, wait=1.0, feel=True),
            Step("Lift", lambda v: np.array([*v.tcp[:2], over]), grip=1, tol=0.02, ok=held),
            Step("Carry it to the tray", lambda v: drop(v, over), grip=1, tol=0.01, ok=held),
            Step("Lower it", lambda v: drop(v, top / 2 + 0.022 + hold), grip=1, speed=0.2),
            Step("Let go", wait=0.5),
            Step("Back away", lambda v: np.array([*v.tcp[:2], max(0.24, top + 0.10)]), tol=0.03),
        ])

    def measure(self, m, d):
        p, t = self.pos(d, "block"), self.pos(d, "tray")
        half = min(self.width, self.depth) / 2
        # How far would the block have to move to sit on the floor between the walls?
        extent = self.extent(d, "block") * 1000
        offset = abs(p[:2] - t[:2]) * 1000
        outside = np.maximum(0, offset + extent[:2] - 81)
        gap = (p[2] - t[2]) * 1000 - extent[2] - 4
        if self.scan:       # the box around a scan is not its underside once it leans: take its true lowest point
            gap = self.height(m, d, "block") - t[2] * 1000 - 4
        from_place = np.hypot(np.linalg.norm(outside), gap)
        return dict(off=max(offset), from_place=from_place, height=p[2] * 1000 - extent[2],
                    speed=self.speed(d, "block"), placed=left(self, m, from_place <= 1 and max(offset) <= 81 - half))

    def checks(self):
        return [("Block is over the tray", "off", "<=", 81 - min(self.width, self.depth) / 2, "mm from the middle"),
                ("Block is down on the tray floor", "from_place", "<=", 1, "mm from a place on the tray floor"),
                ("Block speed at the end", "speed", "<=", 10, "mm/s"),
                ("Block left in the tray with the hand clear", "placed", ">=", 1, "block")]
