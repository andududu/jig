import numpy as np

from ._finish import left
from ._part import Part, dimensions
from .base import BLUE, ORANGE, Step, Task


class Stack(Part, Task):
    UNITS = dict(height="mm")
    ORDER = 20
    name, about = "Stack two blocks", "Put the orange block on top of the blue one and leave it standing."
    FIELDS = dimensions(45, deepest=160, tallest=220) + [("mass", "Block weight", 100, 20, 1000, 20, "g"),
                               ("tol", "Allowed offset", 12, 3, 20, 1, "mm")]
    PRESETS = [("Small target, positions 10 mm off", dict(tol=3, blur=10))]
    MOVES, THING = "base", "blue block"
    TAKES = ("block",)

    def usual(self):
        h = self.half[2]
        return {"block": np.array([0.46, -0.17, h]), "base": np.array([0.48, 0.15, h])}

    def build(self, w):
        u = self.usual()
        for name, color in (("block", ORANGE), ("base", BLUE)):
            self.part(w, name, u[name], color, scan=name == "block")      # a scanned shape is put on a block of its size

    def steps(self):
        height = self.tall / 1000
        # A part taller than the fingers are long is taken this far above its middle (see the tray). Zero for the usual block.
        hold = self.high() / 1000
        clear = max(0.22, 1.5 * height + 0.05) + hold
        over = lambda v, z: v.at("base") * [1, 1, 0] + [0, 0, z] - v.carry("block") * [1, 1, 0]
        held = lambda v: np.linalg.norm(v.at("block") - v.tcp) < 0.05 + hold
        return self.grasp([
            Step("Reach over the orange block", lambda v: v.at("block") + self.spot() + [0, 0, max(0.16, height / 2 + hold + 0.06)]),
            Step("Go down", lambda v: v.at("block") + self.spot() + [0, 0, 0.002 + hold], speed=0.2, tol=0.004),
            Step("Close the gripper", grip=1, wait=1.0, feel=True),
            Step("Lift", lambda v: np.array([*v.tcp[:2], clear]), grip=1, tol=0.02, ok=held),
            Step("Carry it over the blue block", lambda v: over(v, clear), grip=1, tol=0.004, ok=held),
            Step("Lower it", lambda v: over(v, 1.5 * height + 0.004 + hold), grip=1, speed=0.12, tol=0.003, wait=0.2),
            Step("Let go", wait=0.5),
            Step("Back away", lambda v: np.array([*v.tcp[:2], max(0.28, 2 * height + 0.10)]), tol=0.03),
        ])

    def measure(self, m, d):
        p, b = self.pos(d, "block"), self.pos(d, "base")
        off = np.linalg.norm(p[:2] - b[:2]) * 1000
        from_place = np.hypot(max(0, off - self.s["tol"]), (p[2] - b[2]) * 1000 - self.tall)
        touching = any({m.geom_bodyid[a], m.geom_bodyid[b]} == {m.body("block").id, m.body("base").id}
                       for a, b, _ in self.sim.contacts())
        return dict(off=off, from_place=from_place, height=self.height(m, d, "block"),
                    speed=max(self.speed(d, n) for n in ("base", "block")),
                    stacked=left(self, m, touching and off <= self.s["tol"] and from_place <= 3))

    def checks(self):
        return [("Orange block is centred on the blue one", "off", "<=", self.s["tol"], "mm off"),
                ("It rests on top", "from_place", "<=", 3, "mm from a place on top"),
                ("Speed of the faster block", "speed", "<=", 10, "mm/s"),
                ("Stack stands with the hand clear", "stacked", ">=", 1, "stack")]
