import numpy as np

from ._finish import left
from .base import BLUE, CYL, DARK, GREY, NO_TWIST, ORANGE, Step, Task, box, fixed, loose


class Lid(Task):
    UNITS = dict(rim_height_error="mm", height="mm", tilt="degrees", speed="mm/s")
    name = "Put the lid on the pot"
    about = "Pick up the lid by its orange knob and fit the lip inside the rim of the pot."
    FIELDS = [("play", "Gap on each side of the lid", 5, 0.1, 8, 0.1, "mm"),
              ("mass", "Lid weight", 400, 50, 2500, 50, "g"),
              ("grip", "Knob friction", 0.25, 0.01, 1.5, 0.01, "")]
    PRESETS = [("Heavy lid with a greasy knob", dict(mass=2000, grip=0.05))]
    MOVES, THING = "lid", "lid"

    def usual(self):
        return {"lid": np.array([0.50, -0.16, 0.044]), "pot": np.array([0.50, 0.19, 0.09])}

    def build(self, w):
        u, mass = self.usual(), self.s["mass"] / 1000
        pot = fixed(w, "pot", u["pot"])
        pot.add_geom(type=CYL, size=(0.08, 0.004, 0), pos=(0, 0, -0.086), rgba=BLUE)
        for a in np.arange(16) * np.pi / 8:
            box(pot, (0.003, 0.016, 0.041), (0.077 * np.cos(a), 0.077 * np.sin(a), -0.041),
                BLUE, quat=(np.cos(a / 2), 0, 0, np.sin(a / 2)))
        for side in (-1, 1):
            box(pot, (0.023, 0.016, 0.008), (side * 0.1, 0, -0.022), DARK)
        lid = loose(w, "lid", u["lid"])
        lip = 0.074 - self.s["play"] / 1000
        for radius, half, z, color, share in ((lip, 0.005, -0.039, DARK, 0.3), (0.085, 0.004, -0.03, GREY, 0.6)):
            lid.add_geom(type=CYL, size=(radius, half, 0), pos=(0, 0, z), mass=mass * share, rgba=color,
                         solref=(0.004, 1), friction=(0.35, NO_TWIST, 0.0001))
        box(lid, (0.017, 0.015, 0.02), (0, 0, -0.006), ORANGE, mass * 0.1, friction=self.s["grip"])

    def steps(self):
        above = lambda v, z: v.at("pot") + [0, 0, z] - v.carry("lid") * [1, 1, 0]
        return [
            Step("Reach over the lid", lambda v: v.at("lid") + [0, 0, 0.13]),
            Step("Lower the fingers", lambda v: v.at("lid") + [0, 0, 0.005], speed=0.14, wait=0.35, limit=1.5),
            Step("Grip the knob", grip=1, wait=1.0, feel=True, settle=0.35),
            Step("Lift clear of the pot", lambda v: np.array([*v.tcp[:2], 0.21]), grip=1, speed=0.10, tol=0.015),
            Step("Carry it over the pot", lambda v: above(v, 0.12), grip=1, speed=0.15, wait=0.2, tol=0.015),
            Step("Fit the lip inside the rim", lambda v: above(v, 0.046), grip=1, speed=0.045, wait=0.35, limit=2),
            Step("Let go", wait=0.4),
            Step("Lift away", lambda v: v.at("pot") + [0, 0, 0.16]),
        ]

    def measure(self, m, d):
        gap = self.pos(d, "lid") - self.pos(d, "pot")
        off = np.linalg.norm(gap[:2]) * 1000
        tilt = np.degrees(np.arccos(np.clip(d.body("lid").xmat[8], -1, 1)))
        rim_height_error = abs(gap[2] * 1000 - 34)
        speed = self.speed(d, "lid")
        seated = rim_height_error <= 2 and off <= self.s["play"] and tilt <= 2
        return dict(off=off, rim_height_error=rim_height_error, height=self.height(m, d, "lid"),
                    tilt=tilt, speed=speed, seated=left(self, m, seated and speed <= 10))

    def checks(self):
        return [("Lid is centred", "off", "<=", self.s["play"], "mm from the middle"),
                ("Lid sits level on the rim after release", "seated", ">=", 1, "lid")]
