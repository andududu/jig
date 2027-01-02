import numpy as np

from .. import props
from ._peak import peak
from .base import GREY, SLIDE, Step, Task, box, fixed

PRODUCT = "button_adafruit_471"       # everything about it is read from its file
PAST = 0.00045      # m. How far past the stop the hand aims: an arm that gives a little gets there too (the job check reads this)
RESERVE = 0.00075   # m. How much further than asked the hand aims, because an arm gives a little
USE = props.product(PRODUCT)["use"]
WEIGHT = 9.81 * next(p["mass"] for p in props.product(PRODUCT)["part"] if p["name"] == "cap")


def aim(travel):
    """How far in the hand is told to go, in m, for a press of so many mm: what is asked and a small reserve, never further past the stop than PAST."""
    return min(travel / 1000 + RESERVE, USE["max_travel"] + PAST)


class Button(Task):
    VIEW = dict(lookat=(0.40, 0, 0.36), distance=1.15, azimuth=153, elevation=-10)
    ORDER = 30
    name, about = "Press the button", "Push the button in, hold it, and don't press too hard."
    FIELDS = [("travel", "Press it in by", 1.5, 0.4, 2.2, 0.1, "mm"), ("spring", "Spring stiffness", 0.6, 0.2, 3.0, 0.1, "N/mm"),
              ("most", "Most force allowed", 25, 5, 60, 1, "N")]
    PRESETS = [("Stiff spring", dict(spring=3.0, travel=2.2))]
    PRODUCTS = (PRODUCT,)
    MOVES, THING, GRIPS = "button", "button", False
    APART = (("button", "cap"),)
    HOLD = 0.4

    def usual(self):
        return {"button": np.array([0.50, 0.0, 0.05])}

    def build(self, w):
        b = fixed(w, "button", self.usual()["button"])
        box(b, (0.05, 0.05, 0.025), (0, 0, -0.025), GREY)
        props.fit(self.spec, b, PRODUCT, "shell")
        cap = b.add_body(name="cap")
        # Its tabs stop it: further than that no button of this kind goes in. How far it has to go to switch, and how hard, nobody says.
        cap.add_joint(type=SLIDE, name="cap", axis=USE["axis"], range=(0, USE["max_travel"]), limited=True, solref_limit=(0.001, 1),
                      solimp_limit=(0.9999, 0.9999, 0.001, 0.5, 2), stiffness=self.s["spring"] * 1000, damping=2,
                      springref=-WEIGHT / (self.s["spring"] * 1000))        # the spring carries the cap at rest
        props.fit(self.spec, cap, PRODUCT, "cap")

    def steps(self):
        top = USE["top"] + self.spots.get("closed_tip", self.tip)       # where the fingertips meet the cap
        press = top - aim(self.s["travel"])
        x, y = self.spots.get("one_finger", (0, 0))       # a hand that doesn't close to a point presses with one of its fingers
        return self.free_wrist([
            Step("Reach over the button", lambda v: v.at("button") + [-x, -y, 0.12], grip=1),
            Step("Touch it", lambda v: v.at("button") + [-x, -y, top + 0.004], grip=1, speed=0.15),
            Step("Press and hold", lambda v: v.at("button") + [-x, -y, press], grip=1, speed=0.01, tol=0.001, wait=1.2, limit=2.0),       # slowly: a heavy arm that meets the stop at 5 cm/s hits it with 40 N and more
        ])

    def measure(self, m, d):
        # Cap and box together: a finger that also leans on the box presses on the button too.
        if not hasattr(self, "_own"):
            self._own = {g for g in range(m.ngeom) if m.body(m.geom_bodyid[g]).name in ("cap", "button")}
        return dict(depth=float(d.joint("cap").qpos[0] * 1000), force=peak(self, lambda: sum((n for a, b, n in self.sim.contacts() if (a in self._own) != (b in self._own)), 0.0)))

    def checks(self):
        return [("Button is held in", "depth", ">=", self.s["travel"], "mm"),
                ("Never pressed too hard", "force", "never >", self.s["most"], "N")]
