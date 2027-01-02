"""An outer shell drives the inner disc only while the two sets of teeth overlap."""
import numpy as np

from ._finish import left
from ._peak import peak
from .base import BLUE, CYL, DARK, FIRM, GREEN, GREY, NO_TWIST, ORANGE, SLIDE, Step, Task, box, fixed


class PushTurn(Task):
    name = "Push down and turn the cap"
    about = "Press the orange cap to engage the teeth. Keep pressing as you turn the blue disc to the green mark, then release."
    MOVES, THING = "bottle", "bottle"
    APART = (("bottle", "shell"), ("bottle", "disc"))
    FIELDS = [("engage", "Push to engage the teeth", 5, 1, 35, 1, "N"),
              ("drag", "Resistance to turning", 0.1, 0.02, 1.5, 0.01, "N m"),
              ("stroke", "How far to press down", 6, 0, 8, 0.5, "mm"),
              ("most", "Most force on the return spring", 20, 1, 60, 1, "N")]
    PRESETS = [("Turn without pressing", dict(stroke=0)), ("Delicate spring", dict(most=6)),
               ("Stiff closure", dict(engage=25, drag=1.016, most=40))]
    UNITS = dict(outer="degrees", inner="degrees", travel="mm", angular_speed="degrees/s")

    def usual(self):
        return {"bottle": np.array([0.46, 0, 0.105])}

    def build(self, w):
        base = fixed(w, "bottle", self.usual()["bottle"])
        base.add_geom(type=CYL, size=(0.039, 0.032, 0), pos=(0, 0, -0.073), rgba=DARK)
        box(base, (0.003, 0.006, 0.002), (0, 0.032, -0.039), GREEN)
        disc = base.add_body(name="disc")
        disc.add_joint(name="turn", axis=(0, 0, 1), frictionloss=self.s["drag"], damping=0.003,
                       **FIRM)
        disc.add_geom(type=CYL, size=(0.028, 0.003, 0), pos=(0, 0, -0.037), rgba=BLUE, mass=0.025)
        box(disc, (0.005, 0.002, 0.0005), (0.023, 0, -0.0335), GREY, mass=0)

        shell = base.add_body(name="shell", gravcomp=1)
        shell.add_joint(name="press", type=SLIDE, axis=(0, 0, -1), stiffness=self.s["engage"] / 0.003,
                        limited=True, range=(0, 0.009), damping=1.5, solref_limit=(0.004, 1))
        shell.add_joint(name="spin", axis=(0, 0, 1), damping=0.0005, armature=0.00001)
        shell.add_geom(type=CYL, size=(0.016, 0.014, 0), rgba=ORANGE, mass=0.016, priority=2, condim=4,
                       friction=(0.9, NO_TWIST, 0.0001), solref=(0.004, 1))
        box(shell, (0.006, 0.0015, 0.0005), (0.008, 0, 0.0145), GREY, mass=0)
        # At rest the shell teeth end at -24 mm and pass above the disc teeth at -27 mm.
        # The small angular gap lets the teeth enter before the hand starts turning.
        for part, z, half, phase, color in [(shell, -0.019, 0.005, 0, ORANGE),
                                           (disc, -0.0305, 0.0035, 0.34, BLUE)]:
            for a in (phase, phase + np.pi):
                box(part, (0.003, 0.00125, half), (0.011 * np.cos(a), 0.011 * np.sin(a), z),
                    color, 0.0008, 0.05, euler=(0, 0, a))
        # Show the guide shared by the coaxial joints, inside the teeth. It carries no contact.
        shell.add_geom(type=CYL, size=(0.004, 0.011, 0), pos=(0, 0, -0.024), rgba=GREY,
                       mass=0, contype=0, conaffinity=0)
        self.begin = None
        self.held = 0

    def steps(self):
        start, end = -np.pi / 4, np.pi / 4
        down = self.s["stroke"] / 1000
        return [
            Step("Reach over the cap", lambda v: v.at("bottle") + [0, 0, 0.11], yaw=start, wait=0.4),
            Step("Lower the fingers", lambda v: v.at("bottle"), yaw=start, speed=0.15, tol=0.002, wait=0.2),
            Step("Grip the cap", grip=1, yaw=start, wait=1, feel=True),
            Step("Press the teeth together", lambda v: v.at("bottle") - [0, 0, down], grip=1, yaw=start,
                 speed=0.02, tol=0.0006, limit=0.7, wait=0.15),
            Step("Keep pressing and turn", grip=1, yaw=end, wait=2.2),
            Step("Let the spring lift the cap", yaw=end, wait=0.5),
            Step("Lift clear", lambda v: v.at("bottle") + [0, 0, 0.12], yaw=end),
        ]

    def measure(self, m, d):
        disc = d.joint("turn")
        inner, outer = np.degrees(disc.qpos[0]), np.degrees(d.joint("spin").qpos[0])
        speed = abs(np.degrees(disc.qvel[0]))
        travel = 1000 * d.joint("press").qpos[0]
        force = max(0, travel) * self.s["engage"] / 3
        if force < self.s["engage"]:
            self.begin = None
        else:
            if self.begin is None:
                self.begin = inner
            self.held = max(self.held, inner - self.begin)
        deepest = peak(self, lambda: 1000 * d.joint("press").qpos[0])
        return dict(outer=outer, inner=inner, angular_speed=speed, travel=deepest, pressed_turn=self.held,
                    error=abs(inner - 90), force=deepest * self.s["engage"] / 3, returned=abs(travel), clear=left(self, m, speed <= 2))

    def checks(self):
        return [("Inner disc turned in one held press", "pressed_turn", ">=", 80, "degrees"),
                ("Disc points at the mark", "error", "<=", 10, "degrees off"),
                ("Spring returned", "returned", "<=", 0.5, "mm"),
                ("Disc stopped with the hand clear", "clear", ">=", 1, "disc"),
                ("Peak spring force", "force", "never >", self.s["most"], "N"),
                ("Kept clear of the bottom stop", "travel", "never >", 8.5, "mm")]
