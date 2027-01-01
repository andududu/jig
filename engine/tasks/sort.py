import numpy as np

from ._finish import left
from ._part import Part, dimensions
from .base import BLUE, ORANGE, Step, Task, box, fixed


class Sort(Part, Task):
    UNITS = dict(speed="mm/s")
    name, about = "Sort by colour", "Put each orange block in the orange tray and each blue block in the blue tray."
    FIELDS = dimensions(largest=70) + [
        ("count", "Number of blocks", 4, 2, 5, 1, ""), ("mass", "Weight of each block", 80, 20, 1200, 20, "g")]
    PRESETS = [("Too many for the orange tray", dict(count=5))]
    MOVES, THING = "block1", "first orange block"
    TRAYS = {"orange": (ORANGE, 0.24), "blue": (BLUE, -0.24)}

    def blocks(self):
        starts = [(0.5, 0), (0.425, 0.068), (0.425, -0.068), (0.575, 0.03), (0.575, -0.095)]
        for i, (x, y) in enumerate(starts[:round(self.s["count"])]):
            yield f"block{i + 1}", ("orange", "blue")[i % 2], x, y

    def usual(self):
        u = {n: np.array([x, y, self.half[2]]) for n, _, x, y in self.blocks()}
        return dict(u, **{c: np.array([0.48, y, 0.004]) for c, (_, y) in self.TRAYS.items()})

    def build(self, w):
        u = self.usual()
        for n, c, _, _ in self.blocks():
            self.part(w, n, u[n], self.TRAYS[c][0], friction=0.24)
        for c, (colour, _) in self.TRAYS.items():
            tray = fixed(w, c, u[c])
            box(tray, (0.062, 0.039, 0.004), rgba=0.55 * np.array(colour) + 0.45, rank=3)
            for sign in (-1, 1):
                box(tray, (0.003, 0.039, 0.012), (sign * 0.059, 0, 0.016), colour)
                box(tray, (0.056, 0.003, 0.012), (0, sign * 0.036, 0.016), colour)

    def steps(self):
        steps = [s for i, (n, c, _, _) in enumerate(self.blocks()) for s in self.move(n, c, i)]
        return self.grasp(steps) if self.width != self.depth else steps

    def move(self, n, c, i):
        h = self.half[2]
        clear = max(0.08, 3 * h + 0.015)
        # sort_overlap in a robot's entry: on a short block the hand goes down until that much of the finger is on it
        # (in metres, the table permitting), where it otherwise stops 2 mm above the block's middle.
        # sort_release in a robot's entry: how far above the tray floor it lets go, where it otherwise does at 25 mm.
        overlap, release = self.spots.get("sort_overlap"), self.spots.get("sort_release", 0.025)
        grip = 0.002 if overlap is None else max(self.tip + 0.002 - h, min(0.002, h - overlap))
        slots = sum(colour == c for _, colour, _, _ in self.blocks())
        x = 0.112 * ((i // 2 + 0.5) / slots - 0.5)
        drop = lambda v, z: v.at(c) + [x, 0, z] - v.carry(n) * [1, 1, 0]
        return [
            Step(f"Reach over the {c} block", lambda v: v.at(n) + [0, 0, clear - h], speed=0.48, tol=0.012, limit=1.4),
            Step("Go down", lambda v: v.at(n) + [0, 0, grip], speed=0.29, tol=0.004, limit=1.0),
            Step("Take hold", grip=1, wait=1.0, feel=True),
            Step("Lift", lambda v: np.array([*v.tcp[:2], clear]), grip=1, tol=0.01, limit=1.0),
            Step(f"Carry it to the {c} tray", lambda v: drop(v, clear - 0.004), speed=0.46, grip=1, tol=0.005, limit=1.5),
            Step("Lower it", lambda v: drop(v, h + release), grip=1, speed=0.25, wait=0.04, limit=1.0),
            Step("Let go", wait=0.14),
            Step("Lift the hand", lambda v: np.array([*v.tcp[:2], clear]), tol=0.012, limit=0.8),
        ]

    def measure(self, m, d):
        inside, speed = 0, 0
        for n, c, _, _ in self.blocks():
            x, y, z = self.pos(d, n) - self.pos(d, c)
            # A turned block can have a corner on the wall even with its centre inside.
            a, b, bottom = self.extent(d, n)
            if abs(x) + a <= 0.057 and abs(y) + b <= 0.034 and abs(z - bottom - 0.004) < 0.003:
                inside += 1
            speed = max(speed, self.speed(d, n))
        return dict(inside=inside, speed=speed, settled=inside if left(self, m, speed <= 10) else 0)

    def checks(self):
        return [("On the floor of the matching tray", "inside", ">=", round(self.s["count"]), "blocks"),
                ("Still in the right tray after release", "settled", ">=", round(self.s["count"]), "blocks")]
