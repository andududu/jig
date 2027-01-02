import mujoco
import numpy as np

from ._finish import left
from .base import BLUE, CYL, GREEN, NO_TWIST, ORANGE, Step, Task, box, loose


def required_depth(taper):
    """How deep the cups must nest, in mm: the usual 40 at the usual taper (22 mm), less for straighter walls, never more.
    Straight-walled cups cannot go 40 mm into each other: with no robot, none of 45 placements met 40 mm at the two
    smallest tapers. The mark is 40 mm times the depth the
    walls allow at this taper over the depth they allow at 22 mm."""
    def depth(t):
        # 53 mm: the cup's height (77) less two half bands (12 each). 1 mm: the receiving lip's inset (4) less the
        # entering wall's centre inset (3). Half the wall's thickness (1.5 mm) spans 1.5 * hypot(1, slope) across.
        # The inset needed, over the slope, is the height lost.
        slope = t / 100
        return 53 - (1 + 1.5 * np.hypot(1, slope)) / slope

    allowed = depth(taper)
    # Where the walls allow no depth at all the old mark stays: zero depth never passes.
    return float(min(40.0, 40.0 * (allowed / depth(22)))) if allowed > 0 else 40.0


class Cups(Task):
    UNITS = dict(blue_height="mm", orange_height="mm", green_height="mm", rise="mm", tilt="degrees", speed="mm/s")
    name = "Stack the cups"
    about = "Nest the orange cup inside the blue one, then put the green cup inside the orange one."
    FIELDS = [("width", "Cup width at the rim", 62, 48, 96, 2, "mm"),
              ("taper", "How much narrower the base is", 22, 4, 26, 2, "mm"),
              ("mass", "Weight of each cup", 100, 20, 1200, 20, "g")]
    PRESETS = [("Wide cups with little taper", dict(width=96, taper=4))]
    MOVES, THING = "blue", "blue cup"
    TAKES = ("orange", "green")

    def usual(self):
        return {"blue": np.array([0.47, 0.12, 0.065]), "orange": np.array([0.47, -0.12, 0.065]),
                "green": np.array([0.60, -0.12, 0.065])}

    def build(self, w):
        r, taper, mass = self.s["width"] / 2000, self.s["taper"] / 2000, self.s["mass"] / 1000
        slope = np.arctan2(taper, 0.05)
        for name, color in (("blue", BLUE), ("orange", ORANGE), ("green", GREEN)):
            cup = loose(w, name, self.usual()[name])
            cup.add_geom(type=CYL, size=(r - taper, 0.003, 0), pos=(0, 0, -0.062), mass=mass * 0.2, rgba=color)
            # Two raised ribs on the rim give the fingers a rounded contact.
            for side in (-1, 1):
                cup.add_geom(type=mujoco.mjtGeom.mjGEOM_CAPSULE, size=(0.002, 0.009, 0), pos=(0, r * side, 0),
                             mass=0, rgba=color, priority=2, condim=4, friction=(0.1, NO_TWIST, 0.0001),
                             solref=(0.004, 1), solimp=(0.95, 0.99, 0.001, 0.5, 2))
            for a in np.arange(8) * np.pi / 4:
                x, y = np.cos(a), np.sin(a)
                c, s = np.cos(a / 2), np.sin(a / 2)
                # A straight band to grip above the sloping sides.
                box(cup, (0.002, r * 0.415, 0.012), ((r - 0.002) * x, (r - 0.002) * y, 0), color,
                    mass * 0.05, friction=0.1, quat=(c, 0, 0, s))
                u, v = np.cos(slope / 2), np.sin(slope / 2)
                for part in (0.25, 0.75):
                    mid = r - 0.003 - taper * part
                    box(cup, (0.0015, (mid + 0.001) * 0.415, 0.0125 / np.cos(slope)),
                        (mid * x, mid * y, -0.012 - 0.05 * part), color,
                        mass * 0.025, friction=0.25, quat=(c * u, -s * v, c * v, s * u))

    def steps(self):
        def nest(name, target, height):
            over = lambda v, z: v.at("blue") * [1, 1, 0] + [0, 0, z] - v.carry(name) * [1, 1, 0]
            return [
                Step(f"Reach over the {name} cup", lambda v: v.at(name) + [0, 0, 0.125]),
                Step("Lower the fingers", lambda v: v.at(name), speed=0.22, wait=0.12, limit=1.2),
                Step("Grip the rim", grip=1, wait=1.0, feel=True),
                Step("Lift", lambda v: np.array([*v.tcp[:2], 0.21]), grip=1, speed=0.35, tol=0.015),
                Step(f"Carry it over the {target} cup", lambda v: over(v, 0.21), grip=1, speed=0.42, tol=0.012, wait=0.12),
                Step("Lower it inside", lambda v: over(v, height), grip=1, speed=0.07, wait=0.25, limit=1.7),
                Step("Let go", wait=0.35),
                Step("Lift away", lambda v: over(v, 0.21)),
            ]
        return nest("orange", "blue", 0.114) + nest("green", "orange", 0.151)

    def measure(self, m, d):
        names = ("blue", "orange", "green")
        gaps = np.diff([self.pos(d, name) for name in names], axis=0) * 1000
        # Each cup is 77 mm high. The gap between rims is the part left sticking out.
        off = max(np.linalg.norm(gaps[:, :2], axis=1))
        tilt = np.degrees(np.arccos(np.clip(min(d.body(n).xmat[8] for n in names), -1, 1)))
        rise = min(gaps[:, 2])
        nested = off <= 8 and rise >= 15 and tilt <= 6
        speed = max(self.speed(d, name) for name in names)
        depth = max(0, 77 - max(gaps[:, 2])) if nested else 0
        heights = {f"{name}_height": self.height(m, d, name) for name in names}
        return dict(off=off, depth=depth, rise=rise, tilt=tilt, speed=speed,
                    stacked=left(self, m, speed <= 10 and depth >= required_depth(self.s["taper"])), **heights)

    def checks(self):
        return [("Cups line up", "off", "<=", 8, "mm apart"),
                ("Cups stand upright and nest in order", "depth", ">=", required_depth(self.s["taper"]), "mm deep"),
                ("Stack stands still after release", "stacked", ">=", 1, "stack")]
