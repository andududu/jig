import numpy as np

from ._finish import left
from .base import BLUE, ORANGE, Step, Task, box, fixed, loose


class Peg(Task):
    UNITS = dict(height="mm", lean="degrees", speed="mm/s")
    ORDER = 50
    name, about = "Put the peg in the hole", "Pick up the square peg and slide it into a slightly bigger hole."
    FIELDS = [("gap", "Hole is wider by", 4, 1, 12, 1, "mm"), ("depth", "Push it in by", 25, 10, 35, 5, "mm")]
    PRESETS = [("Tight hole, positions 8 mm off", dict(gap=1, blur=8))]
    MOVES, THING = "hole", "hole"
    TAKES = ("peg",)
    W = 0.024

    def usual(self):
        return {"peg": np.array([0.46, -0.16, 0.05]), "hole": np.array([0.50, 0.14, 0.04])}

    def build(self, w):
        h, u = self.W / 2, self.usual()
        box(loose(w, "peg", u["peg"]), (h, h, 0.05), rgba=ORANGE, mass=0.08, friction=1.0)
        b = fixed(w, "hole", u["hole"])
        r = h + self.s["gap"] / 2000
        t = (0.06 - r) / 2
        for x, y, a, c in ((r + t, 0, t, 0.06), (-r - t, 0, t, 0.06), (0, r + t, r, t), (0, -r - t, r, t)):
            box(b, (a, c, 0.02), (x, y, -0.02), BLUE, friction=0.3, rank=3)

    def steps(self):
        over = lambda v, z: v.at("hole") * [1, 1, 0] + [0, 0, z] - v.carry("peg") * [1, 1, 0]
        # A fast descent can pull the wrist sideways enough to catch the rim.
        speed = self.spots.get("peg_speed", 0.06)
        held = lambda v: np.linalg.norm(v.at("peg") - v.tcp) < 0.07
        return [
            Step("Reach over the peg", lambda v: v.at("peg") + [0, 0, 0.17]),
            Step("Go down", lambda v: v.at("peg") + [0, 0, 0.02], speed=0.2, tol=0.004),
            Step("Close the gripper", grip=1, wait=1.0, feel=True),
            Step("Lift", lambda v: np.array([*v.tcp[:2], 0.24]), grip=1, tol=0.02, ok=held),
            Step("Line it up with the hole", lambda v: over(v, 0.13), grip=1, tol=0.0015, wait=0.3, ok=held),
            Step("Push it in", lambda v: over(v, 0.11 - self.s["depth"] / 1000 - 0.004), grip=1, speed=speed, tol=0.004, wait=0.2,
                 ok=lambda v: v.at("peg")[2] < 0.09 - self.s["depth"] / 1000 + 0.003),
            Step("Let go", wait=0.4),
            Step("Back away", lambda v: np.array([*v.tcp[:2], 0.26]), tol=0.03),
        ]

    def measure(self, m, d):
        # Measured at the peg's lower end. Its middle is just as low when it lies flat across the hole.
        p, h = self.pos(d, "peg"), self.pos(d, "hole")
        axis = d.body("peg").xmat.reshape(3, 3)[:, 2]
        tip = p - axis * 0.05 * (1 if axis[2] >= 0 else -1)
        off = float(np.linalg.norm(tip[:2] - h[:2]) * 1000)
        lean = np.degrees(np.arccos(min(1.0, abs(axis[2]))))
        inside = off <= 6 and lean <= 15
        depth = max(0, (h[2] - tip[2]) * 1000) if inside else 0
        return dict(off=off, depth=depth, height=self.height(m, d, "peg"), lean=lean,
                    speed=self.speed(d, "peg"), seated=left(self, m, depth >= self.s["depth"]))

    def checks(self):
        return [("Peg is over the hole", "off", "<=", 6, "mm off"),
                ("Peg stands upright in the hole", "depth", ">=", self.s["depth"], "mm deep"),
                ("Peg stays in after release", "seated", ">=", 1, "peg")]
