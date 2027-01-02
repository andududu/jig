import mujoco
import numpy as np

from .. import props
from ._finish import left
from ._peak import peak
from .base import BLUE, CYL, DARK, GREEN, GREY, Step, Task, box, fixed

PRODUCT = "lever_ganter_310"      # everything about it is read from its file
BALL = props.product(PRODUCT)["use"]["ball_centre"][2]        # from where it turns to the middle of the ball


class Lever(Task):
    UNITS = dict(angular_speed="degrees/s")
    name = "Pull the lever"
    about = "Reach behind the black ball and pull it towards the green mark. Let the spring click it into place."
    FIELDS = [("spring", "Spring stiffness", 3, 1, 35, 1, "N m/rad"),
              ("swing", "Swing between stops", 40, 16, 110, 2, "degrees"),
              ("most", "Most force allowed", 18, 1, 60, 1, "N")]
    PRESETS = [("Stiff lever with a delicate handle", dict(spring=30, most=5))]
    PRODUCTS = (PRODUCT,)
    NOTES = dict(spring="Our choice. The spring is ours, the maker sells only the lever.", most="Our choice. The maker gives no limit.")
    # None of 20 starts with the real lever.
    NOT_FOR = {"dg5f": "It doesn’t move this lever"}
    MOVES, THING, GRIPS = "base", "lever", False
    APART = (("base", "lever"),)

    def usual(self):
        return {"base": np.array([0.46, 0, 0.048])}

    def build(self, w):
        base = fixed(w, "base", self.usual()["base"])
        box(base, (0.079, 0.042, 0.01), (0, 0, -0.038), BLUE)
        box(base, (0.008, 0.035, 0.001), (-0.064, 0, -0.027), GREEN)
        for side in (-1, 1):
            box(base, (0.023, 0.007, 0.022), (0, side * 0.022, -0.006), DARK)
        base.add_geom(type=CYL, size=(0.011, 0.033, 0), quat=(1, 1, 0, 0), rgba=GREY)
        a, k = np.radians(self.s["swing"] / 2), self.s["spring"]
        lever = base.add_body(name="lever", quat=(np.cos(a / 2), 0, np.sin(a / 2), 0))
        # An over-centre spring pulls towards whichever stop is nearer.
        lever.add_joint(name="pivot", axis=(0, 1, 0), ref=a, stiffness=(-k, 0, k / a**2),
                        range=(-a, a), limited=True, damping=0.055, solref_limit=(0.004, 1))
        # Its shoulder is where it turns: we chose that, a real one may sit a little higher. Its stud goes into the shaft below.
        props.fit(self.spec, lever, PRODUCT, friction=0.45)

    def steps(self):
        a = np.radians(self.s["swing"] / 2)

        def behind(v, angle, back=0.027, lift=0):
            # Keep the short Koch tip behind the ball as the lever rises.
            if getattr(self, "body", None) == "koch":
                lift -= 0.01
            return v.at("base") + [BALL * np.sin(angle) + back, self.spots.get("lever_y", 0), BALL * np.cos(angle) + lift]

        return self.free_wrist([
            Step("Reach behind the handle", lambda v: behind(v, a, 0.05, 0.09), grip=1),
            Step("Lower the fingers", lambda v: behind(v, a, 0.05), grip=1, speed=0.16, wait=0.15),
            Step("Touch the handle", lambda v: behind(v, a), grip=1, speed=0.06, tol=0.003, limit=0.6),
            # Start on the tangent to the ball’s path so a sticky finger
            # does not hold the rising handle down.
            Step("Pull towards the middle", lambda v: behind(v, 0, lift=BALL * (1 / np.cos(a) - 1)), grip=1, speed=0.075, limit=1.6),
            Step("Pull past the spring", lambda v: behind(v, -0.6 * a), grip=1, speed=0.075, wait=0.25, limit=1.2),
            Step("Lift clear", lambda v: behind(v, 0, 0.045, 0.09), grip=1, speed=0.2),
        ])

    def measure(self, m, d):
        pivot = d.joint("pivot")
        if not hasattr(self, "_lever"):
            self._lever = {g for g in range(m.ngeom) if m.body(m.geom_bodyid[g]).name == "lever"}
        angle = abs(self.s["swing"] / 2 + np.degrees(pivot.qpos[0]))
        speed = abs(np.degrees(pivot.qvel[0]))
        return dict(angle_from_stop=angle, angular_speed=speed, latched=left(self, m, angle <= 2 and speed <= 2),
                    force=peak(self, lambda: sum((n for g, h, n in self.sim.contacts() if (g in self._lever) != (h in self._lever)), 0.0)))

    def checks(self):
        return [("Lever reached the other stop", "angle_from_stop", "<=", 2, "degrees from the stop"),
                ("Lever stays there with the hand clear", "latched", ">=", 1, "lever"),
                ("Peak force on the lever", "force", "never >", self.s["most"], "N")]
