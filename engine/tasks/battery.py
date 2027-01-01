"""Seat a loose cell between a sliding spring contact and a fixed positive terminal."""
import numpy as np

from ._finish import left
from .base import BLUE, CYL, DARK, GREEN, GREY, ORANGE, SLIDE, Step, Task, box, fixed, loose


class Battery(Task):
    name = "Fit a battery into its spring holder"
    about = "Push the flat end against the spring, lower the button past the green contact and let the spring hold both ends."
    MOVES, THING = "holder", "holder"
    TAKES = ("cell", "stand")
    APART = (("holder", "slider"),)
    FIELDS = [("diameter", "Cell diameter", 14.5, 13.5, 34.2, 0.1, "mm"),
              ("length", "Cell length", 50.5, 48.5, 61.5, 0.1, "mm"),
              ("mass", "Cell weight", 23, 23, 139, 1, "g"),
              ("early", "Descent skipped before release", 0, 0, 100, 5, "%"),
              ("spring", "Contact spring stiffness", 0.8, 0.1, 3, 0.1, "N/mm"),
              ("grip", "Cell sleeve friction", 0.3, 0.05, 1.5, 0.01, ""),
              ("most", "Most force per terminal", 12, 1, 30, 1, "N")]
    PRESETS = [("C cell", dict(diameter=26.2, length=50, mass=66)),
               ("D cell", dict(diameter=34.2, length=61.5, mass=139)),
               ("Release above the short contact", dict(early=100)),
               ("Slippery cell", dict(grip=0.05)), ("Stiff spring", dict(spring=3))]
    UNITS = dict(height="mm", speed="mm/s")

    def usual(self):
        return {"cell": np.array([0.46, -0.12, 0.045]), "holder": np.array([0.46, 0.09, 0.045])}

    def build(self, w):
        u = self.usual()
        r, half = self.s["diameter"] / 2000, self.s["length"] / 2000
        self.compressed = False
        self.outward = 0.0
        cell = loose(w, "cell", u["cell"])
        for name, x, radius, length, mass, color in [
                ("sleeve", -0.00075, r, 2 * half - 0.0015, self.s["mass"] / 1000 - 0.0003, ORANGE),
                ("button", half - 0.00075, 0.0026, 0.0015, 0.0003, GREY)]:
            cell.add_geom(name=name, type=CYL, size=(radius, length / 2, 0), pos=(x, 0, 0), quat=(1, 0, 1, 0),
                          mass=mass, rgba=color, priority=2, friction=(self.s["grip"], 0.002, 0.0001),
                          condim=4, solref=(0.004, 1), solimp=(0.95, 0.99, 0.001, 0.5, 2))

        stand = fixed(w, "stand", u["cell"])
        holder = fixed(w, "holder", u["holder"])
        for base in (stand, holder):
            # Two low saddles with finger clearance between them.
            box(base, (half + 0.017, 0.023, 0.004), (0, 0, -0.041), BLUE)
            for x in (-0.017, 0.017):
                box(base, (0.003, r + 0.004, (0.037 - r) / 2), (x, 0, -(0.037 + r) / 2), DARK, friction=0.15, rank=3)
                for side in (-1, 1):
                    box(base, (0.003, 0.0015, 0.0035), (x, side * (r + 0.00275), 0.0035 - r), DARK, friction=0.15, rank=3)
        box(holder, (0.003, 0.009, 0.0205), (half + 0.003, 0, -0.0165), GREEN, name="positive", rank=3, friction=0.2)
        box(holder, (0.003, 0.009, 0.027), (-half - 0.01375, 0, -0.010), BLUE)
        slider = holder.add_body(name="slider", pos=(0.002 - half, 0, 0))
        slider.add_joint(name="spring", type=SLIDE, axis=(-1, 0, 0), stiffness=self.s["spring"] * 1000,
                         limited=True, range=(0, 0.009), damping=1, solref_limit=(0.004, 1))
        box(slider, (0.002, 0.009, (r + 0.02075) / 2), (0, 0, (r + 0.00475) / 2), GREY, 0.012, 0.12, rank=3, name="negative")
        box(slider, (0.005, 0.003, 0.003), (-0.007, 0, 0.006), DARK, mass=0, contype=0, conaffinity=0)

    def steps(self):
        def aim(v, x, z):
            return v.at("holder") + [x, 0, z] - v.carry("cell")

        above = self.s["diameter"] / 2000 + 0.00775
        steps = [
            Step("Reach over the cell", lambda v: v.at("cell") + [0, 0, 0.11]),
            Step("Lower the fingers", lambda v: v.at("cell"), speed=0.13, tol=0.002, wait=0.2),
            Step("Grip the sleeve", grip=1, wait=1, feel=True),
            Step("Lift from the stand", lambda v: [*v.tcp[:2], 0.13], grip=1, speed=0.15),
            Step("Above the terminals", lambda v: aim(v, 0.009, 0.06), grip=1, speed=0.2, wait=0.15),
            Step("Clear the short contact", lambda v: aim(v, 0.009, above), grip=1, speed=0.08, tol=0.001, wait=0.15, limit=1),
            Step("Press the spring back", lambda v: aim(v, -0.003, above), grip=1, speed=0.025, tol=0.001, wait=0.1, limit=0.7),
        ]
        if self.s["early"] < 100:
            z = above * self.s["early"] / 100
            steps.append(Step("Lower the button end", lambda v: aim(v, -0.003, z), grip=1, speed=0.025,
                              tol=0.001, wait=0.15, limit=1.2))
        if not self.s["early"]:
            steps.append(Step("Ease off the spring", lambda v: aim(v, 0, 0), grip=1, speed=0.015, tol=0.001, limit=0.35))
        return steps + [
            Step("Release the cell", wait=0.5),
            Step("Lift clear", lambda v: v.at("holder") + [0, 0, 0.12]),
        ]

    def measure(self, m, d):
        cell = d.body("cell")
        centre = cell.xpos - self.pos(d, "holder")
        half = self.s["length"] / 2000
        ends = centre + np.outer([-half, half], cell.xmat[::3] - [1, 0, 0])
        # Only the button on the positive terminal and the case on the negative count.
        def pressure(end, terminal):
            pair = {m.geom(end).id, m.geom(terminal).id}
            return sum(n for a, b, n in self.sim.contacts() if {a, b} == pair)

        negative = pressure("sleeve", "negative")
        load = min(pressure("button", "positive"), negative)
        compression = 1000 * d.joint("spring").qpos[0]
        if negative > 0 and compression >= 3:
            self.compressed = True
        if self.compressed:
            self.outward = max(self.outward, 1000 * centre[0])
        speed = self.speed(d, "cell")
        return dict(error=1000 * np.linalg.norm(ends, axis=1).max(), compression=compression,
                    outward=self.outward,
                    contact=load, peak=max(self.load(m, "positive"), self.load(m, "negative")),
                    height=self.height(m, d, "cell"), speed=speed, seated=left(self, m, speed <= 10 and load >= 0.2))

    def checks(self):
        return [("Both ends in position", "error", "<=", 2, "mm"),
                ("Spring compressed", "compression", ">=", 3, "mm"),
                ("Pressure at both terminals", "contact", ">=", 0.2, "N"),
                ("Cell stays still with the hand clear", "seated", ">=", 1, "cell"),
                ("Outward travel past the seat after pressing", "outward", "never >", 15, "mm"),
                ("Peak load on either terminal", "peak", "never >", self.s["most"], "N")]
