import mujoco
import numpy as np

from ._finish import left
from .base import BLUE, CYL, DARK, FIRM, GREY, NO_TWIST, ORANGE, SLIDE, Step, Task, box, fixed


class Jar(Task):
    UNITS = dict(lid_origin_z="mm", height="mm", speed="mm/s")
    name, about = "Unscrew the jar lid", "The jar is clamped to the table. Unscrew the orange lid and set it down beside the jar."
    FIELDS = [("tight", "How tight the lid is", 0.1, 0.02, 11, 0.02, "N m"),
              ("turns", "Turns to come free", 0.5, 0.25, 1.5, 0.25, "turns"),
              ("grip", "Lid friction", 0.9, 0.05, 1.5, 0.05, "")]
    PRESETS = [("A sealed jar", dict(tight=4.1)), ("A lid screwed on tight", dict(tight=2, grip=0.2))]      # 4.1: the least that sealed jars with a 65 mm lid needed (presets.json)
    NOTES = dict(tight="Sealed jars with a 65\u00a0mm lid needed at least 4.1\u00a0N\u00a0m. The lid here is 50\u00a0mm wide.")
    MOVES, THING = "jar", "jar"
    PITCH = 0.006
    SPOT = (0.47, 0.16)
    ON = np.radians(15)     # how much further the last turn goes than a loose lid needs: the wrist gives a few degrees under a stiff one

    def usual(self):
        return {"jar": np.array([0.47, -0.08, 0.106])}

    def container(self, w):
        jar = fixed(w, "jar", self.usual()["jar"])
        for radius, height, z, color in [(0.05, 0.006, -0.1, DARK), (0.035, 0.026, -0.068, BLUE),
                                         (0.035, 0.01, -0.032, GREY), (0.018, 0.006, -0.016, BLUE),
                                         (0.015, 0.0002, -0.0098, DARK)]:
            jar.add_geom(type=CYL, size=(radius, height, 0), pos=(0, 0, z), rgba=color)
        return jar

    def build(self, w):
        # Attach the jar with its joint constraints as one assembly.
        spec = mujoco.MjSpec()
        jar = self.container(spec.worldbody)
        lid = jar.add_body(name="lid")
        lid.add_geom(type=CYL, size=(0.025, 0.014, 0), pos=(0, 0, 0.005), mass=0.025, rgba=ORANGE,
                     priority=2, friction=(self.s["grip"], NO_TWIST, 0.0001), condim=4, solref=(0.004, 1),
                     solimp=(0.95, 0.99, 0.001, 0.5, 2))
        box(lid, (0.011, 0.003, 0.0005), (0.011, 0, 0.0195), GREY, mass=0)
        for a in np.arange(12) * np.pi / 6:
            box(lid, (0.002, 0.0065, 0.005), (0.0215 * np.cos(a), 0.0215 * np.sin(a), -0.014),
                ORANGE, mass=0.0003, quat=(np.cos(a / 2), 0, 0, np.sin(a / 2)))

        for name, axis in zip(("across", "along", "rise"), np.eye(3)):
            lid.add_joint(name=name, type=SLIDE, axis=axis)
        lid.add_joint(name="turn", axis=(0, 0, 1), frictionloss=self.s["tight"], damping=0.008, armature=0.00002,
                      **FIRM)
        lid.add_joint(name="roll", damping=0.0003, armature=0.000005, axis=(1, 0, 0))
        lid.add_joint(name="tilt", damping=0.0003, armature=0.000005, axis=(0, 1, 0))
        self.lift = self.turned = 0.0
        self.thread = ("across", "along", "roll", "tilt", "rise")
        for name in self.thread:
            screw = dict(name2="turn", data=[0, self.PITCH / (2 * np.pi)] + [0] * (mujoco.mjNEQDATA - 2)) if name == "rise" else {}
            spec.add_equality(name=name, type=mujoco.mjtEq.mjEQ_JOINT, name1=name, solref=(0.004, 1),
                              solimp=(0.9999, 0.9999, 0.001, 0.5, 2), **screw)
        w.add_frame().attach_body(jar, prefix="")

    def steps(self):
        turns = self.s["turns"]
        # A bent wrist has less room to turn. Take shorter strokes and carry the lid lower.
        short = "jar_turn" in self.spots
        center = self.spots.get("jar_turn", 0)
        strokes = int(np.ceil((6 if short else 3) * turns))
        # Turned far enough, a robot takes the other, equivalent grip. While it holds a threaded lid the direction matters,
        # so long turns are split.
        if "jar_stroke" in self.spots:
            strokes = max(strokes, int(np.ceil((turns * 2 * np.pi + 0.16) / self.spots["jar_stroke"])))
        half = (turns * np.pi + 0.08) / strokes
        start, finish = center - half, center + half
        end = finish + self.ON
        carry, lift = (center, 0.07) if short else (end, 0.1)
        height = 0.106 + lift if short else 0.206
        clear = self.spots.get("jar_clear")
        # A hand with one fixed jaw comes down with that jaw at the very edge of the lid and winds it back. So it comes down this
        # far to the side of the fixed jaw, in m, and moves in when it is down. The fixed jaw is on the hand's left (+y at yaw 0).
        aside = self.spots.get("jar_aside", 0) * np.array([-np.sin(start), np.cos(start), 0])
        steps = [Step("Reach over the jar", lambda v: v.at("jar") + [0, 0, 0.13] + aside, yaw=start, wait=0.5),
                 Step("Lower the fingers", lambda v: v.at("jar") + [0, 0, 0.006] + aside, yaw=start, speed=0.16, tol=0.003, wait=0.2)]
        if aside.any():
            steps.append(Step("Move in", lambda v: v.at("jar") + [0, 0, 0.006], yaw=start, speed=0.05, wait=0.2))
        for i in range(strokes):
            if i:
                steps.append(Step("Let go", yaw=finish, wait=0.4))
                # A fixed jaw would otherwise turn the lid back with the wrist.
                if clear:
                    steps.append(Step("Lift clear of the lid", lambda v: v.at("jar") + [0, 0, clear], yaw=finish, wait=0.1))
                steps.append(Step("Turn the open hand back", yaw=start, wait=0.7 if short else 1.0))
                if clear:
                    z = 0.006 + self.PITCH * turns * i / strokes
                    if aside.any():
                        steps += [Step("Move to the side of the lid", lambda v: v.at("jar") + [0, 0, clear] + aside, yaw=start, tol=0.003),
                                  Step("Lower the fingers", lambda v, z=z: v.at("jar") + [0, 0, z] + aside, yaw=start, wait=0.1),
                                  Step("Move in", lambda v, z=z: v.at("jar") + [0, 0, z], yaw=start, speed=0.05, wait=0.2)]
                    else:
                        steps.append(Step("Lower the fingers", lambda v, z=z: v.at("jar") + [0, 0, z], yaw=start, wait=0.2))
            rise = self.PITCH * turns * (i + 1) / strokes
            last = i == strokes - 1
            steps.extend([Step("Grip the lid", grip=1, yaw=start, wait=1.0, feel=True),
                          Step("Unscrew", lambda v, z=0.006 + rise: v.at("jar") + [0, 0, z], grip=1,
                               yaw=end if last else finish, speed=0.003,
                               wait=(half + 0.25 if short else 2 * half + 0.35) + (self.ON if last else 0), limit=0.1)])
        return steps + [
            Step("Lift the lid", lambda v: v.at("jar") + [0, 0, lift], grip=1, yaw=carry, speed=0.15, limit=1.3),
            Step("Move beside the jar", lambda v: np.array([*self.SPOT, height]), grip=1, yaw=carry, speed=0.3 if short else 0.2),
            Step("Set it down", lambda v: np.array([*self.SPOT, 0.03]), grip=1, yaw=carry, speed=0.2 if short else 0.13),
            Step("Let go", yaw=carry, wait=0.4),
            Step("Lift away", lambda v: np.array([*self.SPOT, 0.19]), yaw=carry),
        ]

    def measure(self, m, d):
        # At the end of the thread, release the constraints without changing the lid's pose or velocity.
        threaded = d.eq_active[m.equality("rise").id]
        if threaded:
            self.turned = d.joint("turn").qpos[0] / (2 * np.pi)
        if threaded and self.turned >= self.s["turns"]:
            for name in self.thread:
                d.eq_active[m.equality(name).id] = False
            turn = m.joint("turn").dofadr[0]
            m.dof_frictionloss[turn] = 0
        p = self.pos(d, "lid")
        if not threaded:
            self.lift = max(self.lift, 1000 * (p[2] - self.pos(d, "jar")[2]))
        off = 1000 * np.linalg.norm(p[:2] - self.SPOT)
        # The lid's lower edge sits 19 mm below its centre.
        gap = np.hypot(max(0, off - 40), p[2] * 1000 - 19)
        speed = 1000 * np.linalg.norm(d.body("lid").cvel[3:])
        return dict(angle=self.turned * 360, lift=self.lift, lid_origin_z=1000 * p[2],
                    height=self.height(m, d, "lid"), off=off, from_place=gap,
                    speed=speed, placed=left(self, m, not threaded and gap <= 3 and off <= 40 and speed <= 10))

    def checks(self):
        return [("Lid is off the thread", "angle", ">=", self.s["turns"] * 360, "degrees"),
                ("Lifted clear of the jar", "lift", ">=", 40, "mm"),
                ("Lid is beside the jar", "off", "<=", 40, "mm from the spot"),
                ("Lid is down beside the jar", "from_place", "<=", 3, "mm from its resting place"),
                ("Lid rests in place after release", "placed", ">=", 1, "lid")]
