import numpy as np

from ._finish import left
from .base import GREEN, ORANGE, Step, Task, box, fixed, loose


class Handover(Task):
    UNITS = dict(centre_z="mm", height="mm", speed="mm/s")
    HANDS = 2
    name = "Pass the block from one hand to the other"
    about = "Take one end, let the other hand grip the free end in midair, then set the block on the green mark. Needs two arms."
    MOVES = "block"
    FIELDS = [("mass", "Block weight", 70, 20, 1500, 10, "g"),
              ("grip", "Block friction", 0.8, 0.02, 1.5, 0.02, "")]
    PRESETS = [("Heavy and slippery", dict(mass=500, grip=0.1))]

    def usual(self):
        return {"block": np.array([0.46, -0.14, 0.021]), "mark": np.array([*self.spots.get("far", (0.86, 0.41)), 0.001])}

    def build(self, w):
        u = self.usual()
        box(loose(w, "block", u["block"]), (0.018, 0.082, 0.021), rgba=ORANGE, name="block",
            mass=self.s["mass"] / 1000, friction=self.s["grip"])
        box(fixed(w, "mark", u["mark"]), (0.045, 0.11, 0.001), rgba=GREEN, name="mark")
        self.shared = 0

    def steps(self):
        end = np.array([0, self.spots.get("end", 0.059), 0])
        meet = np.array(self.spots.get("meet", (0.49, 0, 0.14)))

        def reach(name, to=None, **kw):
            return Step(name, to, yaw=-np.pi / 2, **kw)

        return [
            reach("Reach over one end", lambda v: v.at("block") - end + [0, 0, 0.15], wait=0.8),
            reach("Lower the first hand", lambda v: v.at("block") - end, speed=0.18, tol=0.004),
            reach("Grip the block", grip=1, wait=1.0, feel=True),
            reach("Lift", lambda v: np.array([*v.tcp[:2], meet[2]]), grip=1, speed=0.18),
            reach("Offer the free end", lambda v: meet - end, grip=1, wait=0.25),
            reach("Bring the other hand over", lambda v: meet + end + [0, 0, 0.10], hand=1, wait=0.75, limit=1.6),
            reach("Lower it around the free end", lambda v: meet + end, hand=1, speed=0.14, limit=1.2),
            reach("Grip with both hands", hand=1, grip=1, wait=1.0, feel=True),
            reach("Let go with the first hand", wait=0.45),
            reach("Move the first hand clear", lambda v: meet - end + [0, -0.08, 0.12]),
            reach("Carry it to the mark", lambda v: v.at("mark") + end + [0, 0, 0.14], hand=1, grip=1, speed=0.24, limit=3),
            reach("Set it down", lambda v: v.at("mark") + end + [0, 0, 0.029], hand=1, grip=1, speed=0.16, limit=1.4),
            reach("Let go", hand=1, wait=0.45),
            reach("Lift away", lambda v: v.at("mark") + end + [0, 0, 0.16], hand=1, limit=1.2),
        ]

    def measure(self, m, d):
        p, mark = self.pos(d, "block"), self.pos(d, "mark")
        block = m.geom("block").id
        if self.holds(m, 0, "block") and self.holds(m, 1, "block"):
            self.shared = max(self.shared, 1000 * p[2])
        # The ends must fit too, even if the block spun during the pass.
        extent = abs(d.geom("block").xmat.reshape(3, 3)[:2]) @ m.geom_size[block]
        over = abs(p[:2] - mark[:2]) + extent - m.geom("mark").size[:2]
        gap = np.hypot(np.linalg.norm(np.maximum(0, over)), p[2] - 0.023)
        speed = self.speed(d, "block")
        return dict(shared_centre_z=self.shared, overhang=1000 * max(0, *over), from_place=1000 * gap,
                    centre_z=1000 * p[2], height=self.height(m, d, "block"),
                    speed=speed, placed=left(self, m, gap <= 0.003 and max(over) <= 0 and speed <= 10))

    def checks(self):
        return [("Both hands held the block in the air", "shared_centre_z", ">=", 80, "mm above the table at the block centre"),
                ("Block fits over the green mark", "overhang", "<=", 0, "mm beyond the mark"),
                ("Block lies flat on the mark", "from_place", "<=", 3, "mm from its resting place"),
                ("Block stays on the mark with both hands clear", "placed", ">=", 1, "block")]
