import mujoco
import numpy as np

from ._finish import left
from ._peak import peak
from .base import CYL, DARK, GREEN, ORANGE, Step, Task, box, fixed


class Switch(Task):
    ORDER = 70
    name, about = "Flip the switch", "Press the green end of the rocker until it clicks over, then lift away."
    FIELDS = [("spring", "Spring stiffness", 0.8, 0.2, 8, 0.1, "N m/rad"), ("throw", "Full swing", 30, 8, 60, 2, "degrees"),
              ("most", "Most force allowed", 8, 1, 60, 1, "N")]
    PRESETS = [("Stiff switch", dict(spring=8))]
    MOVES, THING, GRIPS = "switch", "switch", False

    def usual(self):
        return {"switch": np.array([0.48, 0.0, 0.057])}

    def build(self, w):
        b = fixed(w, "switch", self.usual()["switch"])
        box(b, (0.058, 0.04, 0.014), (0, 0, -0.043))
        for y in (-0.022, 0.022):
            box(b, (0.012, 0.004, 0.017), (0, y, -0.012), DARK)
        b.add_geom(type=CYL, size=(0.003, 0.027, 0), quat=(1, 1, 0, 0), contype=0, conaffinity=0)
        a, k = np.radians(self.s["throw"] / 2), self.s["spring"]
        rocker = b.add_body(name="rocker", quat=(np.cos(a / 2), 0, -np.sin(a / 2), 0))
        # Over-centre spring: torque k*q*(1 - q²/a²) snaps to either end once past level.
        rocker.add_joint(name="pivot", type=mujoco.mjtJoint.mjJNT_HINGE, axis=(0, 1, 0), ref=-a,
                         stiffness=(-k, 0, k / a**2), damping=0.008, range=(-a, a), limited=True)
        for x, color, end in ((-0.021, ORANGE, "off end"), (0.021, GREEN, "on end")):
            box(rocker, (0.021, 0.017, 0.006), (x, 0, 0), color, 0.025, name=end)

    def steps(self):
        at = lambda v, z: v.at("switch") + [0.029, 0, z + self.tip]
        return self.free_wrist([
            Step("Reach over the green end", lambda v: at(v, 0.12), grip=1),
            Step("Lower the fingers", lambda v: at(v, 0.033), grip=1, speed=0.15),
            Step("Tip the rocker", lambda v: at(v, 0.003), grip=1, speed=0.02, tol=0.001, wait=0.15, limit=2.4),
            Step("Lift clear", lambda v: at(v, 0.15), grip=1, speed=0.2),
        ])

    def measure(self, m, d):
        angle = np.degrees(d.joint("pivot").qpos[0])
        return dict(angle=angle, force=peak(self, lambda: self.load(m, "off end") + self.load(m, "on end")),
                    flipped=left(self, m, angle >= self.s["throw"] / 2 - 1))

    def checks(self):
        return [("Green end stays down", "angle", ">=", self.s["throw"] / 2 - 1, "degrees"),
                ("Peak force on the switch", "force", "never >", self.s["most"], "N"),
                ("Switch stays flipped with the hand clear", "flipped", ">=", 1, "switch")]
