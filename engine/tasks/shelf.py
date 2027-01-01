import numpy as np

from ._finish import left
from .base import BLUE, DARK, GREEN, ORANGE, WOOD, Step, Task, box, fixed, loose


def book(body, half, color, mass):
    # Pocket hardback with two covers and a spine along the front edge.
    box(body, (0.058, 0.029, half - 0.002), rgba=(1, 0.94, 0.78, 1), mass=mass * 0.7)
    for side in (-1, 1):
        box(body, (0.060, 0.030, 0.001), (0, 0, side * (half - 0.001)), color, mass * 0.1)
    box(body, (0.060, 0.001, half - 0.002), (0, -0.030, 0), color, mass * 0.1)
    # Smooth jacket. The book can twist in the fingertips under its own weight.
    for geom in body.geoms:
        geom.friction[:2] = (0.6, 0.001)


class Shelf(Task):
    UNITS = dict(height="mm")
    DRAFT = True        # not finished
    name = "Put the book on the shelf"
    about = "Pick up a pocket book lying flat, turn it upright and stand it between two shorter books."
    FIELDS = [("gap", "Space between books", 48, 14, 68, 2, "mm"),
              ("thick", "Book thickness", 30, 12, 60, 2, "mm"),
              ("mass", "Book weight", 90, 30, 900, 10, "g")]
    PRESETS = [("Too thick for the shelf", dict(thick=50, gap=30))]
    MOVES, THING = "book", "book"

    def usual(self):
        return {"book": np.array([0.46, -0.24, self.s["thick"] / 2000]), "shelf": np.array([0.47, 0.11, 0.06])}

    def build(self, w):
        u = self.usual()
        book(loose(w, "book", u["book"]), u["book"][2], ORANGE, self.s["mass"] / 1000)
        shelf = fixed(w, "shelf", u["shelf"])
        shelf.quat = (1, 0, 0, 1)
        box(shelf, (0.104, 0.05, 0.03), (0, 0, -0.03), WOOD)
        box(shelf, (0.104, 0.004, 0.037), (0, 0.046, 0.037), WOOD)
        for side, color in [(-1, GREEN), (1, BLUE)]:
            x = side * (self.s["gap"] / 2000 + 0.017)
            box(shelf, (0.017, 0.032, 0.033), (x, 0, 0.033), color)
            for z in (0.012, 0.052):
                box(shelf, (0.016, 0.0005, 0.002), (x, -0.032, z), DARK)

    def steps(self):
        tilt, yaw = -np.pi / 2, np.pi / 2
        return [
            Step("Reach over the book", lambda v: v.at("book") + [0.038, 0, 0.15], wait=0.25),
            Step("Lower the fingers", lambda v: v.at("book") + [0.038, 0, 0.005], speed=0.16, wait=0.2),
            Step("Grip the book", grip=1, wait=1.0, feel=True),
            Step("Lift", lambda v: [*v.tcp[:2], 0.22], grip=1, speed=0.2),
            Step("Carry it above the shelf", lambda v: v.at("shelf") + [0, 0, 0.19], grip=1, speed=0.20, wait=0.45, yaw=yaw),
            Step("Turn the book upright", grip=1, yaw=yaw, tilt=tilt, wait=2.8),
            Step("Slide it between the books", lambda v: v.at("shelf") + [0, -0.005, 0.108], grip=1, yaw=yaw, tilt=tilt,
                 speed=0.12, wait=0.18, limit=1.4),
            Step("Let go", yaw=yaw, tilt=tilt, wait=0.45),
            Step("Lift clear", lambda v: v.at("shelf") + [0, 0, 0.21], yaw=yaw, tilt=tilt, wait=0.6),
        ]

    def measure(self, m, d):
        axes = d.body("shelf").xmat.reshape(3, 3).T
        p = 1000 * axes @ (self.pos(d, "book") - self.pos(d, "shelf"))
        rot = axes @ d.body("book").xmat.reshape(3, 3)
        lean = np.degrees(np.arccos(np.clip(rot[2, 0], -1, 1)))
        extent = abs(rot) @ [60, 31, self.s["thick"] / 2]
        outside = max(0, abs(p[0]) + extent[0] - self.s["gap"] / 2, abs(p[1]) + extent[1] - 42)
        gap = abs(p[2] - extent[2])
        return dict(outside_slot=outside, lean=lean, gap_to_shelf=gap, height=self.height(m, d, "book"),
                    placed=left(self, m, outside <= 1 and gap <= 1 and self.speed(d, "book") <= 10))

    def checks(self):
        return [("Book fits between its neighbours", "outside_slot", "<=", 1, "mm outside the gap"),
                ("Book stands upright", "lean", "<=", 6, "degrees"),
                ("Book rests on the shelf", "gap_to_shelf", "<=", 1, "mm from the shelf"),
                ("Book stays still with the hand clear", "placed", ">=", 1, "book")]
