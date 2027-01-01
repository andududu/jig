import numpy as np

from ._finish import left
from ._part import Part, dimensions
from .base import BLUE, ORANGE, Step, Task, box, fixed


class Push(Part, Task):
    UNITS = dict(height="mm", speed="mm/s")
    ORDER = 60
    name, about = "Push the block to the mark", "Slide the orange block onto the blue cross and leave it there."
    FIELDS = dimensions(80, 70, 40) + [
        ("mass", "Block weight", 200, 50, 4000, 50, "g"), ("friction", "Table friction", 0.75, 0.01, 1.5, 0.01, ""),
        ("tol", "How close to the centre", 7, 1, 30, 1, "mm")]
    PRESETS = [("Slippery table", dict(friction=0.01))]
    MOVES, THING, GRIPS = "mark", "mark", False

    def usual(self):
        return {"block": np.array([0.48, -0.14, self.half[2]]), "mark": np.array([0.48, 0.12, 0])}

    def build(self, w):
        u = self.usual()
        self.part(w, "block", u["block"], ORANGE, self.s["friction"])
        mark = fixed(w, "mark", u["mark"])
        for x, y in ((0.06, 0.005), (0.005, 0.055)):
            box(mark, (x, y, 0.0001), (0, 0, 0.0001), BLUE, contype=0, conaffinity=0)

    def steps(self):
        low = self.tip + 0.006
        # Centre the pushing finger on the block.
        x, gap = self.spots.get("push", (0, 0.048))
        # Jaws that don't meet when closed: a part that would pass between them is pushed with one finger.
        closed = self.opening[2] if self.opening is not None and len(self.opening) > 2 else 0
        if self.width / 1000 < closed + 0.002:
            x += closed / 2 + self.spots.get("finger", 0.005) / 2
        # Keep the same clearance from the back face as for the original 70 mm deep box.
        extra = self.half[1] - 0.035
        gap += extra
        behind, back = 0.08 + extra, 0.1 + extra
        hand = dict(grip=self.spots.get("pinch", 1), yaw=self.spots.get("push_turn", np.pi / 2))
        def push(v):
            target = v.at("mark") + [x, -gap, low]
            # On final approach move by the remaining block error, keeping
            # the fingers behind the mark even if the block gets away.
            error = v.at("mark") - v.at("block")
            if v.live and np.linalg.norm(error[:2]) < self.half[1] * 2:
                target[:2] = v.tcp[:2] + error[:2]
                target[1] = min(target[1], v.at("mark")[1] - self.half[1])
            return target

        return [
            Step("Reach behind the block", lambda v: v.at("block") + [x, -behind, 0.14], **hand),
            Step("Lower the closed fingers", lambda v: v.at("block") + [x, -behind, low - self.half[2]], **hand, speed=0.2),
            Step("Push towards the cross", push, **hand, speed=0.14, tol=0.002, wait=0.2),
            Step("Back off", lambda v: v.at("mark") + [x, -back, low], **hand, speed=0.15),
            Step("Lift clear", lambda v: v.at("mark") + [x, -back, 0.18], **hand),
        ]

    def measure(self, m, d):
        delta = self.pos(d, "block") - self.pos(d, "mark")
        off = np.linalg.norm(delta[:2]) * 1000
        speed = self.speed(d, "block")
        on_table = abs(delta[2] - self.extent(d, "block")[2]) < 0.001
        return dict(off=off, height=self.height(m, d, "block"), speed=speed,
                    placed=left(self, m, on_table and off <= self.s["tol"] and speed <= 5))

    def checks(self):
        return [("Block is centred on the cross", "off", "<=", self.s["tol"], "mm off"),
                ("Block stays on the cross with the hand clear", "placed", ">=", 1, "block")]
