import numpy as np

from .. import props
from ._finish import left
from .base import CYL, DARK, FIRM, GREEN, GREY, Step, Task, box, fixed

PRODUCT = "knob_ganter_726_1"     # everything about it is read from its file


class Knob(Task):
    UNITS = dict(angular_speed="degrees/s")
    name, about = "Turn the knob", "Turn the control knob until its white arrow points at the green mark."
    FIELDS = [("angle", "How far to turn", 90, 30, 270, 15, "degrees"),
              ("drag", "How hard it is to turn", 0.12, 0.02, 1.5, 0.02, "N m"),
              ("grip", "Knob friction", 0.8, 0.05, 1.5, 0.05, "")]
    PRESETS = [("A stiff, slippery knob", dict(drag=1.5, grip=0.1))]
    PRODUCTS = (PRODUCT,)
    NOTES = dict(drag="Our choice. The maker doesn’t say how hard it is to turn.")
    # None of 20 starts with the real knob.
    NOT_FOR = dict.fromkeys(("allegro", "dg5f", "koch", "leap"), "It doesn’t turn this knob as far as the mark")
    MOVES, THING = "dial", "knob"
    APART = (("dial", "knob"),)

    def usual(self):
        return {"dial": np.array([0.48, 0.0, 0.045])}

    def build(self, w):
        dial = fixed(w, "dial", self.usual()["dial"])
        dial.add_geom(type=CYL, size=(0.061, 0.012, 0), pos=(0, 0, -0.033), rgba=DARK)
        for degree in range(0, 271, 15):
            a = np.deg2rad(degree)
            box(dial, (0.005, 0.001, 0.0005), (0.049 * np.cos(a), 0.049 * np.sin(a), -0.0205),
                GREY, euler=(0, 0, a))
        a = np.deg2rad(self.s["angle"])
        box(dial, (0.014, 0.005, 0.001), (0.045 * np.cos(a), 0.045 * np.sin(a), -0.02),
            GREEN, euler=(0, 0, a))
        knob = dial.add_body(name="knob", pos=(0, 0, -0.021))        # on the plate; its ridges are then at the height of `dial`
        knob.add_joint(name="knob", axis=(0, 0, 1), frictionloss=self.s["drag"], damping=0.01,
                       **FIRM)
        props.fit(self.spec, knob, PRODUCT, friction=self.s["grip"])

    def steps(self):
        angle = np.deg2rad(self.s["angle"])
        strokes = int(np.ceil(angle / 2.1))
        half = angle / (2 * strokes)
        # Roll the wrist in on approach to leave room for the turn.
        approach, centre = self.spots.get("dial", (-half, 0))
        start, end = centre - half, centre + half
        steps = [
            Step("Reach over the knob", lambda v: v.at("dial") + [0, 0, 0.15], yaw=approach, wait=0.4),
            Step("Lower the fingers", lambda v: v.at("dial"), yaw=start, speed=0.2, tol=0.003, wait=0.2),
        ]
        for i in range(strokes):
            if i:
                steps.append(Step("Turn the open hand back", yaw=start, wait=half))
            steps.extend([Step("Grip the knob", grip=1, yaw=start, wait=1.0, feel=True),
                          Step("Turn", grip=1, yaw=end, wait=2 * half + 0.35),
                          Step("Let go", yaw=end, wait=0.4)])
        steps.append(Step("Lift away", lambda v: v.at("dial") + [0, 0, 0.16], yaw=end))
        return steps

    def measure(self, m, d):
        j = d.joint("knob")
        error = abs(np.rad2deg(j.qpos[0]) - self.s["angle"])
        speed = abs(np.rad2deg(j.qvel[0]))
        return dict(angle_error=error, angular_speed=speed, dialled=left(self, m, error <= 7.5 and speed <= 2))

    def checks(self):
        return [("Line points at the mark", "angle_error", "<=", 7.5, "degrees off"),
                ("Knob stopped at the mark with the hand clear", "dialled", ">=", 1, "knob")]
