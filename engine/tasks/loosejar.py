import numpy as np

from ._keeps import keeps
from . import jar
from .base import BLUE, CYL, DARK, GREY, Step, box, loose


class LooseJar(jar.Jar):
    UNITS = dict(jar.Jar.UNITS, held="degrees", lean="degrees")
    HANDS = 2
    SPOT = (0.43, -0.30)
    ON = 0      # nobody has tried a sealed one in the other hand
    name = "Hold the jar and unscrew the lid"
    about = "The jar stands loose on the table. Hold it steady with one hand while the other takes off the lid."

    # A shorter stroke keeps a bent wrist inside its limits.
    FIELDS = [(*jar.Jar.FIELDS[0][:4], 2, *jar.Jar.FIELDS[0][5:]),       # nobody has tried a sealed one held in the other hand
              ("turns", "Turns to come free", 0.5, 0.25, 0.65, 0.05, "turns"), jar.Jar.FIELDS[2]]
    NOTES = {}
    PRESETS = jar.Jar.PRESETS[1:]      # not the sealed one: nobody has tried it in the other hand

    def usual(self):
        return {"jar": np.array([0.44, -0.08, 0.16])}

    def container(self, w):
        body = loose(w, "jar", self.usual()["jar"])
        box(body, (0.04, 0.04, 0.006), (0, 0, -0.154), DARK, 0.2, friction=0.18)
        box(body, (0.022, 0.022, 0.057), (0, 0, -0.091), BLUE, 0.18, name="glass")
        body.add_geom(type=CYL, size=(0.018, 0.012, 0), pos=(0, 0, -0.022), rgba=GREY, mass=0.025)
        self.held = self.waiting = 0       # turned in hand; turned since the last touch, which counts once the touch is back
        return body

    def steps(self):
        # Approach direction, wrist angles and grip offset for the supporting hand.
        direction, yaw, tilt, gap = self.spots.get("jar_grip", ((1, 0, 0), 0, np.pi / 2, 0))
        beside = lambda v, distance, z: v.at("jar") + distance * np.array(direction) + [0, 0, z]

        def side(name, to=None, **kw):
            return Step(name, to, hand=1, yaw=yaw, tilt=tilt, **kw)

        if self.spots.get("jar_side"):
            return self._side_steps()

        return [
            side("Turn the second hand sideways", lambda v: beside(v, 0.09, 0.01), wait=1.6),
            side("Go down beside the jar", lambda v: beside(v, 0.07, -0.09), speed=0.14),
            side("Slide around the jar", lambda v: beside(v, gap, -0.09), speed=0.10),
            side("Hold the jar", grip=1, wait=1.0, feel=True),
            *super().steps(),
            side("Let go of the jar", wait=0.45),
            side("Draw the second hand back", lambda v: beside(v, 0.09, -0.09), speed=0.12),
        ]

    def _side_steps(self):
        # Approach across the table with the left palm already sideways.
        at = lambda y, z: lambda v: v.at("jar") + [0, y, z]
        turns = self.s["turns"]
        strokes = int(np.ceil(6 * turns))
        neutral = self.spots["neutral"]
        start = neutral + 0.30
        finish = start + (2 * np.pi * turns + 0.16) / strokes
        steps = [
            Step("Reach beside the jar", at(0.14, -0.065), hand=1, yaw=neutral, wait=0.22),
            Step("Lower the left hand", at(0.09, -0.09), hand=1, yaw=neutral, speed=0.25),
            Step("Slide around the jar", at(0, -0.09), hand=1, yaw=neutral, speed=0.21, limit=1.15),
            Step("Hold the jar", hand=1, yaw=neutral, grip=self.spots.get("pinch", 1), wait=1.0, feel=True),
            Step("Reach over the jar", at(0, 0.05), yaw=neutral + 0.65, speed=0.4, wait=0.04, limit=1.15),
            Step("Lower the fingers", at(0, 0.006), yaw=start, speed=0.16, tol=0.003, wait=0.1, limit=0.48),
        ]
        for i in range(strokes):
            if i:
                steps.extend([Step("Let go", yaw=finish, wait=0.1),
                              Step("Turn the open hand back", yaw=start, wait=0.62)])
            rise = self.PITCH * turns * (i + 1) / strokes
            steps.extend([Step("Grip the lid", grip=1, yaw=start, wait=1.0, feel=True),
                          Step("Unscrew", at(0, 0.006 + rise), grip=1, yaw=finish, speed=0.003, wait=0.68, limit=0.1)])
        return steps + [
            Step("Lift the lid", at(0, 0.065), grip=1, yaw=finish, speed=0.2, limit=1.15),
            Step("Move beside the jar", lambda v: np.array([*self.SPOT, 0.206]), grip=1, yaw=neutral + 0.2, speed=0.38, limit=1.15),
            Step("Set it down", lambda v: np.array([*self.SPOT, 0.03]), grip=1, yaw=neutral + 0.2, speed=0.32, limit=1.15),
            Step("Let go", yaw=neutral + 0.2, wait=0.1),
            Step("Lift away", lambda v: np.array([*self.SPOT, 0.115]), yaw=neutral + 0.2, limit=1.15),
            Step("Let go of the jar", hand=1, yaw=neutral, wait=0.12),
            Step("Draw the left hand back", at(0.085, -0.09), hand=1, yaw=neutral, speed=0.27, limit=1.15),
        ]

    def measure(self, m, d):
        before = self.turned
        row = super().measure(m, d)
        kept, on = keeps(self, m, 1, "glass")
        self.waiting = self.waiting + (self.turned - before) * 360 if kept else 0
        if on:
            self.held, self.waiting = self.held + self.waiting, 0
        lean = np.degrees(np.arccos(np.clip(d.body("jar").xmat[8], -1, 1)))
        return dict(row, held=self.held, lean=lean, held_turn_upright=self.held if lean <= 5 else 0)

    def checks(self):
        return super().checks() + [
            ("Held the jar while turning and left it upright", "held_turn_upright", ">=", self.s["turns"] * 360 * 0.95, "degrees turned"),
        ]
