"""One coarse right-hand turn. A free nut picks up a screw constraint at the lead-in."""
import mujoco
import numpy as np

from ._finish import left
from .base import BLUE, CYL, DARK, FIRM, GREY, ORANGE, SLIDE, Step, Task, box, fixed, loose


class Nut(Task):
    name = "Thread a nut onto a bolt"
    about = ("Lower the orange nut onto the upright bolt. Turn it clockwise once and leave it seated. "
             "Once aligned, each turn lowers it by the set pitch. Thread faces do not touch in this model, "
             "so threads cannot cross or jam. All settings are estimates.")
    MODEL_LIMIT = ("Threads here cannot jam or cross. Each turn lowers the nut by a fixed distance. "
                   "The xArm missed twice in 20 starts with an assumed 1 mm of play. Check yours with a feeler gauge.")
    MOVES, THING = "nut", "nut"
    APART = (("bolt", "guide"),)  # the moving thread lip lies inside the bolt
    FIELDS = [("pitch", "Travel per turn", 8, 4, 10, 0.5, "mm"),
              ("drag", "Resistance to turning", 0.05, 0.01, 1, 0.01, "N m"),
              ("grip", "Nut friction", 0.9, 0.05, 1.5, 0.05, "")]
    PRESETS = [("Stiff thread, slippery nut", dict(drag=1, grip=0.1))]
    HALF = 0.016
    UNITS = dict(speed="mm/s", spin="degrees/s", thread_turn="degrees")

    def usual(self):
        return {"nut": np.array([0.45, -0.15, self.HALF]), "bolt": np.array([0.45, 0.12, 0.04])}

    def checks(self):
        return [("Clockwise turn on the thread", "angle", ">=", 350, "degrees"),
                ("Nut centred on the bolt", "off", "<=", 1, "mm"),
                ("Nut level", "lean", "<=", 2, "degrees"),
                ("Nut against the seat", "gap", "<=", 0.2, "mm"),
                ("Nut still with the hand clear", "released", ">=", 1, "nut")]

    def measure(self, m, d):
        nut = d.body("nut")
        delta = nut.xpos - d.body("bolt").xpos
        off = 1000 * np.linalg.norm(delta[:2])
        gap = 1000 * (delta[2] - self.HALF)
        lean = np.degrees(np.arccos(np.clip(nut.xmat[8], -1, 1)))
        yaw = np.arctan2(nut.xmat[3], nut.xmat[0])
        lock = m.equality("engage").id
        thread = -np.degrees(d.joint("turn").qpos[0])
        if not d.eq_active[lock] and off <= 2 and lean <= 3 and abs(gap - self.s["pitch"]) <= 0.5:
            # Keep the nut's actual orientation at entry. No prescribed turn or change to its pose.
            phase = (yaw - d.joint("turn").qpos[0]) / 2
            m.eq_data[lock, 6:10] = [np.cos(phase), 0, 0, np.sin(phase)]
            d.eq_active[lock] = True
            self.last, self.angle, self.start = yaw, 0., thread
        if d.eq_active[lock]:
            # The hand can turn in air, regrip or unwind. Count only the nut's net turn on this thread.
            self.angle += np.degrees((self.last - yaw + np.pi) % (2 * np.pi) - np.pi)
            self.last = yaw
            if thread - self.start < -5 or off > 3 or lean > 5 or abs(gap - self.s["pitch"] * (1 - thread / 360)) > 1:
                d.eq_active[lock] = False
        angle = min(self.angle, thread - self.start) if d.eq_active[lock] else 0.
        speed = self.speed(d, "nut")
        spin = np.degrees(np.linalg.norm(d.joint("nut").qvel[3:]))
        return dict(angle=angle, thread_turn=thread, off=off, lean=lean, gap=abs(gap), speed=speed, spin=spin,
                    released=left(self, m, speed <= 2 and spin <= 5))

    def build(self, w):
        u = self.usual()
        pitch = self.s["pitch"] / 1000
        bolt = fixed(w, "bolt", u["bolt"] + [0, -self.s["shift"] / 2000, 0])
        bolt.add_geom(type=CYL, size=(0.044, 0.016, 0), pos=(0, 0, -0.024), rgba=BLUE)
        bolt.add_geom(type=CYL, size=(0.032, 0.004, 0), pos=(0, 0, -0.004), rgba=DARK, solref=(0.003, 1))
        bolt.add_geom(type=CYL, size=(0.010, 0.018, 0), pos=(0, 0, 0.018), rgba=GREY)
        # Visual ridges only. The pilot is solid. A guide supplies the thread reaction.
        for z in np.arange(pitch, 0.036, pitch):
            bolt.add_geom(type=CYL, size=(0.011, 0.0008, 0), pos=(0, 0, z), rgba=DARK, contype=0, conaffinity=0)
        nut = loose(w, "nut", u["nut"])
        for a in np.arange(6) * np.pi / 3:
            box(nut, (0.012, 0.0055, self.HALF), (-0.0185 * np.sin(a), 0.0185 * np.cos(a), 0),
                ORANGE, 0.02, self.s["grip"], euler=(0, 0, a))
        box(nut, (0.0015, 0.005, 0.0003), (0, 0.0185, self.HALF), DARK, 0, contype=0, conaffinity=0)
        guide = bolt.add_body(name="guide", pos=(0, 0, self.HALF + pitch), gravcomp=1)
        guide.add_geom(type=CYL, size=(0.01, 0.01, 0), mass=0.12, group=3, contype=0, conaffinity=0)
        # A moving lip under the bore blocks a straight push through the thread.
        guide.add_geom(type=CYL, size=(0.015, 0.0008, 0), pos=(0, 0, -self.HALF - 0.0008), mass=0,
                       rgba=GREY, solref=(0.003, 1), friction=(0.1, 0.001, 0.0001))
        guide.add_joint(name="rise", type=SLIDE, axis=(0, 0, 1))
        guide.add_joint(name="turn", axis=(0, 0, 1), damping=0.002, frictionloss=self.s["drag"],
                        **FIRM)
        hard = dict(solref=(0.0015, 1), solimp=(0.9999, 0.9999, 0.001, 0.5, 2))
        # MuJoCo 3.17 added a twelfth equality field, which stays zero for a joint link.
        self.spec.add_equality(name="screw", type=mujoco.mjtEq.mjEQ_JOINT, name1="rise", name2="turn",
                               data=[0, pitch / (2 * np.pi)] + [0] * (mujoco.mjNEQDATA - 2), **hard)
        # MuJoCo 3.17 uses the last field to mark inferred weld poses. This pose is explicit.
        weld = [0] * 6 + [1, 0, 0, 0, 0.03]
        self.spec.add_equality(name="engage", type=mujoco.mjtEq.mjEQ_WELD, name1="guide", name2="nut",
                               objtype=mujoco.mjtObj.mjOBJ_BODY, active=False, data=weld + [0] * (mujoco.mjNEQDATA - len(weld)), **hard)

    def steps(self):
        start = np.pi / 3
        pitch = self.s["pitch"] / 1000
        grip = max(0.003, self.tip - self.HALF + 0.003)

        def above(v, z):
            return v.at("bolt") + [0, 0, self.HALF + grip + z]

        def entry(v):
            # The jaws can carry it a little lower than the original grip point.
            extra = grip + v.carry("nut")[2] if v.live else 0
            return above(v, pitch - 0.0001 - extra)

        steps = [
            Step("Reach over the nut", lambda v: v.at("nut") + [0, 0, 0.12], yaw=start, wait=0.4),
            Step("Lower the fingers", lambda v: v.at("nut") + [0, 0, grip], yaw=start, speed=0.16, wait=0.2),
            Step("Take the nut", grip=1, yaw=start, wait=1, feel=True),
            Step("Lift the nut", lambda v: [*v.tcp[:2], 0.16], grip=1, yaw=start, speed=0.22),
            Step("Centre over the bolt", lambda v: above(v, 0.08), grip=1, yaw=start, speed=0.22, wait=0.2),
            Step("Lower over the pilot", lambda v: above(v, pitch + 0.008), grip=1, yaw=start, speed=0.08, tol=0.002),
            Step("Find the thread", entry, grip=1, yaw=start, speed=0.015, tol=0.001, wait=0.2, limit=1),
        ]
        for i in range(3):
            end = -start - (0.1 if i == 2 else 0)
            if i:
                steps += [Step("Turn the open hand back", yaw=start, wait=2),
                          Step("Grip the next flats", grip=1, yaw=start, wait=1, feel=True)]
            steps += [Step("Turn clockwise", lambda v, z=pitch * (2 - i) / 3: above(v, z), grip=1, yaw=end,
                           speed=0.002, wait=2.2, limit=0.1),
                      Step("Let go", yaw=end, wait=0.5)]
        return steps + [Step("Lift clear", lambda v: above(v, 0.12), yaw=end)]
