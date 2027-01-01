import numpy as np

from .. import props
from ._finish import left
from .base import GREY, SLIDE, Step, Task, box, fixed
from .button import aim

BUTTONS = dict(blue="button_adafruit_476", green="button_adafruit_475", red="button_adafruit_473")      # in the order they are pressed
USE = props.product(BUTTONS["blue"])["use"]
RIM = USE["rim_radius"]
WEIGHT = 9.81 * next(p["mass"] for p in props.product(BUTTONS["blue"])["part"] if p["name"] == "cap")


class Sequence(Task):
    START = dict(lookat=(0.44, 0, 0.17), distance=1.1, azimuth=128, elevation=-28)
    UNITS = dict(blue_depth="mm", green_depth="mm", red_depth="mm", presses="presses", wrong="errors", held="buttons")
    ORDER = 90
    name, about = "Press the buttons in order", "Press blue, then green, then red. Release each one before the next."
    FIELDS = [("travel", "Press each button in by", 1.5, 0.4, 2.2, 0.1, "mm"), ("spring", "Spring stiffness", 0.6, 0.2, 3.0, 0.1, "N/mm"),
              ("gap", "Gap between buttons", 30, 1, 90, 1, "mm")]
    PRESETS = [("Buttons far apart", dict(gap=90)), ("Stiff springs", dict(spring=3.0))]
    PRODUCTS = tuple(BUTTONS.values())
    MOVES, THING, GRIPS = "panel", "button panel", False
    COLORS = tuple(BUTTONS)
    APART = (("panel", "blue"), ("panel", "green"), ("panel", "red"))

    def usual(self):
        return {"panel": np.array([0.505, 0.0, 0.05])}

    def offsets(self):
        pitch = 2 * RIM + self.s["gap"] / 1000
        return 0, -pitch, pitch

    def build(self, w):
        panel = fixed(w, "panel", self.usual()["panel"])
        box(panel, (max(self.offsets()) + 0.03, 0.04, 0.025), (0, 0, -0.025), GREY)
        for name, x in zip(self.COLORS, self.offsets()):
            props.fit(self.spec, panel.add_body(name=name + "_shell", pos=(x, 0, 0)), BUTTONS[name], "shell")
            cap = panel.add_body(name=name, pos=(x, 0, 0))
            # As in "Press the button": its tabs stop it, and the spring carries the cap at rest.
            cap.add_joint(type=SLIDE, name=name, axis=USE["axis"], range=(0, USE["max_travel"]), limited=True, solref_limit=(0.001, 1),
                          solimp_limit=(0.9999, 0.9999, 0.001, 0.5, 2), stiffness=1000 * self.s["spring"], damping=2,
                          springref=-WEIGHT / (1000 * self.s["spring"]))
            props.fit(self.spec, cap, BUTTONS[name], "cap")
        self.down, self.presses, self.errors = set(), [], 0

    def steps(self):
        hand, aside = dict(grip=1, yaw=np.pi / 2), (0, 0)
        # A hand whose closed fingers stay wider apart than a button presses with one of them, as in "Press the button".
        one = self.spots.get("one_finger")
        if one:
            hand, aside = dict(grip=self.spots.get("pinch", 1), yaw=self.spots.get("neutral", 0.0)), (-one[0], -one[1])
        top = USE["top"] + self.spots.get("closed_tip", self.tip)       # where the fingertips meet a cap
        press = top - aim(self.s["travel"])
        steps = [Step("Reach over the panel", lambda v: v.at("panel") + [0, 0, 0.14], **hand)]
        for name, x in zip(self.COLORS, self.offsets()):
            at = lambda v, z, x=x: v.at("panel") + [x + aside[0], aside[1], z]
            steps.extend([
                Step("Line up over " + name, lambda v, p=at: p(v, top + 0.045), **hand, speed=0.2, tol=0.002),
                Step("Touch " + name, lambda v, p=at: p(v, top + 0.004), **hand, speed=0.15),
                Step("Press " + name, lambda v, p=at: p(v, press), **hand, speed=0.01, wait=1.2, tol=0.001, limit=2.0),       # slowly, or a heavy arm hits the stop; held as long as in "Press the button": ALOHA gives way and still gains 0.2 mm in the last second
                Step("Lift off", lambda v, p=at: p(v, top + 0.045), **hand, speed=0.16),
            ])
        return steps

    def measure(self, m, d):
        depths = {name: float(d.joint(name).qpos[0] * 1000) for name in self.COLORS}
        # Count a new press only after the spring has brought that button back up.
        self.down = {n for n in self.down if depths[n] >= self.s["travel"] / 2}
        for name, depth in depths.items():
            if depth >= self.s["travel"] and name not in self.down:
                i = len(self.presses)
                if self.down or i >= len(self.COLORS) or name != self.COLORS[i]:
                    self.errors += 1
                self.presses.append(name)
                self.down.add(name)
        # Only a complete, error-free sequence counts, including the final release.
        released = len(self.presses) - len(self.down) if not self.errors else 0
        return dict({f"{name}_depth": depth for name, depth in depths.items()},
                    presses=len(self.presses), wrong=self.errors, held=len(self.down),
                    released=released if left(self, m, released) else 0)

    def checks(self):
        return [("Pressed and released blue, green, then red", "released", ">=", 3, "presses")]
