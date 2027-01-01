import numpy as np

from ._finish import left
from .base import BLUE, CYL, DARK, FIRM, GREY, ORANGE, SLIDE, Step, Task, box, fixed


class Bolt(Task):
    name = "Slide the bolt"
    about = "Grip the orange knob and slide the door bolt into the loop on the other plate."
    FIELDS = [("drag", "Force to slide the bolt", 8, 1, 55, 1, "N"),
              ("width", "Knob width", 30, 6, 48, 2, "mm"),
              ("grip", "Knob friction", 0.55, 0.05, 1.5, 0.05, "")]
    PRESETS = [("Stiff bolt with a slippery knob", dict(drag=55, grip=0.05))]
    MOVES, THING = "plate", "bolt"
    APART = (("plate", "bolt"),)

    def usual(self):
        return {"plate": np.array([0.42, 0, 0.054])}

    def build(self, w):
        plate = fixed(w, "plate", self.usual()["plate"])
        for x, length in ((0.04, 0.069), (0.137, 0.021)):
            box(plate, (length, 0.034, 0.004), (x, 0, -0.05), DARK)
            for y in (-0.025, 0.025):
                for end in (-1, 1):
                    plate.add_geom(type=CYL, size=(0.004, 0.001, 0), pos=(x + end * (length - 0.01), y, -0.045), rgba=GREY)
        for x in (0.08, 0.134):
            for side in (-1, 1):
                box(plate, (0.012, 0.004, 0.009), (x, 0.016 * side, -0.037), BLUE)
            box(plate, (0.012, 0.02, 0.003), (x, 0, -0.025), BLUE)
        bolt = plate.add_body(name="bolt")
        bolt.add_joint(name="slide", type=SLIDE, axis=(1, 0, 0), limited=True, range=(0, 0.05),
                       frictionloss=self.s["drag"], damping=3, solref_limit=(0.004, 1),
                       **FIRM)
        box(bolt, (0.057, 0.011, 0.008), (0.039, 0, -0.037), GREY, 0.14)
        box(bolt, (0.012, self.s["width"] / 2000, 0.022), (0, 0, -0.007), ORANGE, 0.04, friction=self.s["grip"], name="knob")
        self.held = 0.0

    def steps(self):
        return [
            Step("Reach over the bolt", lambda v: v.at("plate") + [0, 0, 0.12]),
            Step("Lower the fingers", lambda v: v.at("plate"), speed=0.16, wait=0.2, limit=1.5),
            Step("Grip the knob", grip=1, wait=1.0, feel=True),
            Step("Slide the bolt", lambda v: v.at("plate") + [0.054, 0, 0], grip=1, speed=0.07, wait=0.3, limit=1.1),
            Step("Let go", wait=0.4),
            Step("Lift away", lambda v: v.at("plate") + [0.054, 0, 0.12]),
        ]

    def measure(self, m, d):
        travel = 1000 * d.joint("slide").qpos[0]
        knob = m.geom("knob").id
        fingers = {m.geom_bodyid[b if a == knob else a] for a, b, _ in self.sim.contacts() if knob in (a, b)}
        if len(fingers) >= 2:
            self.held = max(self.held, travel)
        return dict(depth=travel - 26, travel_held=self.held, latched=left(self, m, travel >= 44))

    def checks(self):
        return [("Both fingers on the knob as it enters the loop", "travel_held", ">=", 26, "mm along"),
                ("Bolt is inside the loop", "depth", ">=", 18, "mm"),
                ("Bolt stays in the loop with the hand clear", "latched", ">=", 1, "bolt")]
