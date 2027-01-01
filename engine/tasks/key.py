import numpy as np

from ._finish import left
from .base import BLUE, CYL, DARK, FIRM, GREEN, GREY, ORANGE, Step, Task, box, fixed, loose


class Key(Task):
    UNITS = dict(height="mm")
    name = "Turn the key"
    about = "Lift the key from its stand, push it into the lock and turn the barrel a quarter turn. The slot drives the barrel."
    FIELDS = [("gap", "Extra width of the keyhole", 3, 0.2, 10, 0.2, "mm"),
              ("stiff", "Resistance to turning", 0.05, 0.01, 3, 0.01, "N m"),
              ("turn", "Turn the lock at least", 90, 45, 120, 5, "degrees")]
    PRESETS = [("A stiff lock", dict(stiff=3))]
    MOVES, THING = "lock", "lock"
    TAKES = ("key", "stand")
    APART = (("lock", "barrel"),)

    def usual(self):
        return {"key": np.array([0.46, -0.14, 0.068]), "lock": np.array([0.46, 0.14, 0.052])}

    def build(self, w):
        u = self.usual()
        stand = fixed(w, "stand", u["key"] - [0, 0, 0.068])
        box(stand, (0.04, 0.032, 0.004), (0, 0, 0.004), DARK)
        for side in (-1, 1):
            box(stand, (0.006, 0.015, 0.015), (side * 0.02, 0, 0.023), GREY)
        key = loose(w, "key", u["key"])
        box(key, (0.027, 0.011, 0.019), rgba=ORANGE, mass=0.045)
        box(key, (0.011, 0.004, 0.023), (0, 0, -0.042), (0.94, 0.69, 0.22, 1), 0.025, 0.3)
        for side in (-1, 1):
            box(key, (0.005, 0.011, 0.005), (side * 0.022, 0, 0.024), ORANGE, 0.002)
        box(key, (0.027, 0.011, 0.003), (0, 0, 0.032), ORANGE, 0.005)

        lock = fixed(w, "lock", u["lock"])
        lock.add_geom(type=CYL, size=(0.062, 0.008, 0), pos=(0, 0, -0.044), rgba=DARK)
        box(lock, (0.004, 0.01, 0.002), (0, 0.051, -0.034), GREEN)
        barrel = lock.add_body(name="barrel")
        barrel.add_joint(name="turn", axis=(0, 0, 1), frictionloss=self.s["stiff"], damping=0.01,
                         **FIRM)
        x, y = np.array([0.011, 0.004]) + self.s["gap"] / 2000
        for side in (-1, 1):
            box(barrel, (0.029, (0.029 - y) / 2, 0.018), (0, side * (0.029 + y) / 2, -0.018), BLUE, 0.05, 0.3)
            box(barrel, ((0.029 - x) / 2, y, 0.018), (side * (0.029 + x) / 2, 0, -0.018), GREY, 0.02, 0.3)
        box(barrel, (0.005, 0.003, 0.001), (0.024, 0, 0.001), GREEN, 0.001)

    def steps(self):
        # Allow a little wrist travel to take up the play between the blade and the slot.
        turn = np.deg2rad(102)
        return [
            Step("Reach over the key", lambda v: v.at("key") + [0, 0, 0.14]),
            Step("Lower the fingers", lambda v: v.at("key"), speed=0.17, wait=0.2),
            Step("Grip the key", grip=1, wait=1.0, feel=True),
            Step("Lift it off the stand", lambda v: [*v.tcp[:2], 0.175], grip=1, speed=0.22),
            Step("Line up the blade", lambda v: v.at("lock") + [0, 0, 0.085], grip=1, speed=0.24, wait=0.3),
            Step("Push the key in", lambda v: v.at("lock") + [0, 0, 0.032], grip=1, speed=0.045, wait=0.2, limit=1.6),
            Step("Turn the key", yaw=turn, grip=1, wait=1.5),
            Step("Let go", yaw=turn, wait=0.45),
            Step("Lift away", lambda v: v.at("lock") + [0, 0, 0.17], yaw=turn),
        ]

    def measure(self, m, d):
        key, barrel = d.body("key"), d.body("barrel")
        tip = key.xpos - 0.065 * key.xmat.reshape(3, 3)[:, 2]
        x, y, z = barrel.xmat.reshape(3, 3).T @ (tip - barrel.xpos)
        depth = max(0, -1000 * z) if max(abs(x), abs(y)) <= 0.006 and key.xmat[8] > 0.97 else 0
        angle = np.degrees(d.joint("turn").qpos[0])
        return dict(depth=depth, angle=angle, height=self.height(m, d, "key"),
                    seated=left(self, m, depth >= 28 and self.speed(d, "key") <= 10))

    def checks(self):
        return [("Key pushed into the slot", "depth", ">=", 28, "mm"),
                ("Lock turned", "angle", ">=", self.s["turn"], "degrees"),
                ("Key stays in with the hand clear", "seated", ">=", 1, "key")]
