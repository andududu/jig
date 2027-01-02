import numpy as np

from ._finish import left
from ._peak import peak
from .base import BLUE, CYL, DARK, FIRM, GREY, ORANGE, SLIDE, Step, Task, box, loose


class Cap(Task):
    UNITS = dict(off="mm", height="mm")
    name = "Put the cap on the bottle"
    about = "Fit the cap over the loose bottle’s neck. Press the seal down without tipping the bottle or pressing too hard."
    FIELDS = [("gap", "Room around the neck (negative means too small)", 3, -2, 6, 0.1, "mm"),
              ("tight", "Push needed to seat the seal", 2, 1, 35, 1, "N"),
              ("most", "Most force allowed on the seal", 25, 1, 60, 1, "N")]
    PRESETS = [("Tight seal on a fragile bottle", dict(tight=25, most=5))]
    MOVES, THING = "cap", "cap"

    def usual(self):
        return {"cap": np.array([0.46, -0.16, 0.034]), "bottle": np.array([0.46, 0.14, 0.145])}

    def build(self, w):
        u = self.usual()
        bottle = loose(w, "bottle", u["bottle"])
        for radius, h, z, color, mass in [(0.035, 0.052, -0.093, BLUE, 0.28), (0.028, 0.007, -0.034, GREY, 0.04),
                                         (0.014, 0.0135, -0.0135, BLUE, 0.02)]:
            bottle.add_geom(type=CYL, size=(radius, h, 0), pos=(0, 0, z), rgba=color, mass=mass, solref=(0.004, 1))
        # The seal slides into the neck against friction and stays where it was pressed.
        seal = bottle.add_body(name="seal", pos=(0, 0, 0.004))
        seal.add_joint(name="press", axis=(0, 0, -1), type=SLIDE, limited=True, range=(0, 0.008),
                       frictionloss=self.s["tight"], damping=1, **FIRM)
        box(seal, (0.009, 0.009, 0.004), rgba=DARK, mass=0.01, name="seal")
        cap = loose(w, "cap", u["cap"])
        box(cap, (0.023, 0.021, 0.016), rgba=ORANGE, mass=0.04)
        r = 0.014 + self.s["gap"] / 1000
        for a in np.arange(10) * np.pi / 5:
            box(cap, (0.002, 0.0075, 0.009), ((r + 0.002) * np.cos(a), (r + 0.002) * np.sin(a), -0.025),
                ORANGE, 0.002, 0.25, quat=(np.cos(a / 2), 0, 0, np.sin(a / 2)))

    def steps(self):
        above = lambda v, z: v.at("bottle") + [0, 0, z]
        return [
            Step("Reach over the cap", lambda v: v.at("cap") + [0, 0, 0.16], wait=0.25),
            Step("Lower the fingers", lambda v: v.at("cap") + [0, 0, 0.004], speed=0.16, wait=0.2),
            Step("Grip the cap", grip=1, wait=1.0, feel=True),
            Step("Lift above the bottle", lambda v: [*v.tcp[:2], 0.235], grip=1, speed=0.24),
            Step("Centre the cap", lambda v: above(v, 0.075), grip=1, speed=0.25, wait=0.2),
            Step("Fit it over the neck", lambda v: above(v, 0.033), grip=1, speed=0.06, wait=0.15),
            Step("Press home", lambda v: above(v, 0.017), grip=1, speed=0.018, wait=0.28, limit=1.2, tol=0.001),
            Step("Let go", wait=0.45),
            Step("Lift away", lambda v: above(v, 0.12)),
        ]

    def measure(self, m, d):
        cap, bottle = d.body("cap"), d.body("bottle")
        delta = 1000 * bottle.xmat.reshape(3, 3).T @ (cap.xpos - bottle.xpos)
        off = np.linalg.norm(delta[:2])
        lean = np.degrees(np.arccos(np.clip(min(cap.xmat[8], bottle.xmat[8]), -1, 1)))
        depth = 1000 * d.joint("press").qpos[0]
        seated = abs(delta[2] - 16) <= 1 and off <= max(0, self.s["gap"]) + 0.2 and self.speed(d, "cap") <= 10
        return dict(off=off, height=self.height(m, d, "cap"), lean=lean, depth=depth,
                    force=peak(self, lambda: self.load(m, "seal")), seated=left(self, m, seated))

    def checks(self):
        return [("Bottle and cap upright", "lean", "<=", 4, "degrees"),
                ("Seal pressed home", "depth", ">=", 7, "mm"),
                ("Never pressed too hard", "force", "never >", self.s["most"], "N"),
                ("Cap stays on with the hand clear", "seated", ">=", 1, "cap")]
