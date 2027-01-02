"""Start a real M20 nut on a real bolt: set it on the bolt's end, find the thread, one right-hand turn on, let go."""
import mujoco
import numpy as np

from .. import props
from ._finish import left
from .base import CYL, FIRM, GREY, SLIDE, Step, Task, box, fixed, loose

NUT, BOLT = "nut_ganter_6330_m20", "bolt_ganter_787_m20"
N, B = props.product(NUT)["use"], props.product(BOLT)["use"]
HALF, PITCH = N["height"] / 2, N["pitch"]
SITS = N["mouth"] - B["minor"]      # m. How deep the bolt's turned-off end stands in the nut's wide opening before the thread begins
LIP, FLOOR = 0.020, 0.005           # m. The T-slot block: how thick it is over the bolt's head, and under it
TOP = FLOOR + 0.001 + B["head_height"] + B["length"]        # the bolt's end above the table
NEAR = 0.0006                       # m. The nut has to be this near to where it sits on the end for the thread to take it


class Nut(Task):
    START = dict(lookat=(0.47, -0.02, 0.15), distance=0.95, azimuth=128, elevation=-26)
    name = "Thread a nut onto a bolt"
    about = ("Set the nut on the end of the bolt, turn it clockwise once and let go. Each turn takes it 2.5 mm further down. "
             "The faces of the threads do not touch in this model, so they cannot cross or jam.")
    MODEL_LIMIT = "Threads here cannot jam or cross. Each turn lowers the nut by 2.5 mm, once it stands straight on the bolt's end."
    MOVES, THING = "nut", "nut"
    PRODUCTS = (NUT, BOLT)
    APART = (("bolt", "guide"),)  # the moving seat lies inside the bolt's end
    FIELDS = [("drag", "Resistance to turning", 0.05, 0.01, 3, 0.01, "N m"),
              ("grip", "Nut friction", 0.5, 0.05, 1.5, 0.05, "")]
    PRESETS = [("Nut turns hard", dict(drag=0.8)), ("Oily, and turns hard", dict(grip=0.15, drag=1))]
    HALF = HALF
    UNITS = dict(speed="mm/s", spin="degrees/s", thread_turn="degrees")

    def usual(self):
        return {"nut": np.array([0.45, -0.15, HALF]), "bolt": np.array([0.45, 0.12, TOP])}

    def checks(self):
        return [("Clockwise turn on the thread", "angle", ">=", 350, "degrees"),
                ("Nut further down the bolt", "down", ">=", 2.2, "mm"),
                ("Nut centred on the bolt", "off", "<=", 1, "mm"),
                ("Nut level", "lean", "<=", 2, "degrees"),
                ("Nut stays with the hand clear", "released", ">=", 1, "nut")]

    def measure(self, m, d):
        nut = d.body("nut")
        delta = nut.xpos - d.body("bolt").xpos
        off = 1000 * np.linalg.norm(delta[:2])
        down = 1000 * (HALF - SITS - delta[2])      # how far below the place where it only sits on the bolt's end
        lean = np.degrees(np.arccos(np.clip(nut.xmat[8], -1, 1)))
        yaw = np.arctan2(nut.xmat[3], nut.xmat[0])
        lock = m.equality("engage").id
        thread = -np.degrees(d.joint("turn").qpos[0])
        if not d.eq_active[lock] and off <= 1 and lean <= 3 and abs(down) <= 1000 * NEAR:
            # Keep the nut's actual orientation at entry. No prescribed turn or change to its pose.
            phase = (yaw - d.joint("turn").qpos[0]) / 2
            m.eq_data[lock, 6:10] = [np.cos(phase), 0, 0, np.sin(phase)]
            d.eq_active[lock] = True
            self.last, self.angle, self.start = yaw, 0., thread
        if d.eq_active[lock]:
            # The hand can turn in air, regrip or unwind. Count only the nut's net turn on this thread.
            self.angle += np.degrees((self.last - yaw + np.pi) % (2 * np.pi) - np.pi)
            self.last = yaw
            if thread - self.start < -5 or off > 2 or lean > 5 or abs(down - 1000 * PITCH * thread / 360) > 1:
                d.eq_active[lock] = False
        angle = min(self.angle, thread - self.start) if d.eq_active[lock] else 0.
        speed = self.speed(d, "nut")
        spin = np.degrees(np.linalg.norm(d.joint("nut").qvel[3:]))
        on = d.eq_active[lock] and off <= 1
        return dict(angle=angle, thread_turn=thread, off=off, lean=lean, down=down if on else 0.0, speed=speed, spin=spin,
                    released=left(self, m, bool(d.eq_active[lock]) and speed <= 2 and spin <= 5))

    def build(self, w):
        u = self.usual()
        bolt = fixed(w, "bolt", u["bolt"] + [0, -self.s["shift"] / 2000, 0])
        props.show(self.spec, bolt, BOLT)
        foot, lip = FLOOR - TOP, B["slot"] / 2 + 0.0005
        box(bolt, (0.035, 0.035, FLOOR / 2), (0, 0, foot - FLOOR / 2))
        for side in (-1, 1):        # the block, with its slot along x
            box(bolt, (0.035, 0.008, 0.0075), (0, side * 0.027, foot + 0.0075))
            box(bolt, (0.035, (0.035 - lip) / 2, LIP / 2), (0, side * (0.035 + lip) / 2, foot + 0.015 + LIP / 2))
        # What holds the nut straight is the bolt's core. It is a little thinner than the nut's bore all the way.
        bolt.add_geom(type=CYL, size=(B["minor"] - 0.00005, 0.029, 0), pos=(0, 0, -0.029), friction=(0.1, props.NO_TWIST, 0.0001), **props.NOTHING, **props.TOUCH)

        nut = loose(w, "nut", u["nut"])
        props.fit(self.spec, nut, NUT, friction=self.s["grip"])

        # The bolt's turned-off end as the nut's opening meets it. It goes round and down with the thread, so a nut can't be pushed through it.
        guide = bolt.add_body(name="guide", pos=(0, 0, HALF - SITS), gravcomp=1)
        guide.add_geom(type=CYL, size=(0.01, 0.01, 0), mass=0.12, group=3, contype=0, conaffinity=0)
        a = np.arange(36) * np.pi / 18
        cone = np.vstack([np.column_stack((r * np.cos(a), r * np.sin(a), np.full(36, z))) for r, z in ((B["minor"], 0), (B["major"], B["minor"] - B["major"]), (B["major"], -0.004))])
        self.spec.add_mesh(name="seat", uservert=cone.reshape(-1))
        guide.add_geom(name="seat", type=mujoco.mjtGeom.mjGEOM_MESH, meshname="seat", pos=(0, 0, SITS - HALF), mass=0, friction=(0.1, props.NO_TWIST, 0.0001), **props.NOTHING, **dict(props.TOUCH, solref=(0.003, 1)))
        guide.add_joint(name="rise", type=SLIDE, axis=(0, 0, 1))
        guide.add_joint(name="turn", axis=(0, 0, 1), damping=0.002, frictionloss=self.s["drag"], **FIRM)
        hard = dict(solref=(0.0015, 1), solimp=(0.9999, 0.9999, 0.001, 0.5, 2))
        # MuJoCo 3.17 added a twelfth equality field, which stays zero for a joint link.
        self.spec.add_equality(name="screw", type=mujoco.mjtEq.mjEQ_JOINT, name1="rise", name2="turn",
                               data=[0, PITCH / (2 * np.pi)] + [0] * (mujoco.mjNEQDATA - 2), **hard)
        # MuJoCo 3.17 uses the last field to mark inferred weld poses. This pose is explicit.
        weld = [0] * 6 + [1, 0, 0, 0, 0.03]
        self.spec.add_equality(name="engage", type=mujoco.mjtEq.mjEQ_WELD, name1="guide", name2="nut",
                               objtype=mujoco.mjtObj.mjOBJ_BODY, active=False, data=weld + [0] * (mujoco.mjNEQDATA - len(weld)), **hard)

    def steps(self):
        start = np.pi / 3
        grip = max(0.003, self.tip - HALF + 0.003)

        def above(v, z):
            """The hand, for a nut that is this far above its place on the bolt's end."""
            return v.at("bolt") + [0, 0, HALF - SITS + grip + z]

        def carried(v):
            # The jaws can carry it a little lower than the original grip point, and a little beside their middle.
            return v.carry("nut") + [0, 0, grip] if v.live else np.zeros(3)

        steps = [
            Step("Reach over the nut", lambda v: v.at("nut") + [0, 0, 0.12], yaw=start, wait=0.4),
            Step("Lower the fingers", lambda v: v.at("nut") + [0, 0, grip], yaw=start, speed=0.16, wait=0.2),
            Step("Take the nut", grip=1, yaw=start, wait=1, feel=True),
            Step("Lift the nut", lambda v: [*v.tcp[:2], TOP + HALF + grip + 0.05], grip=1, yaw=start, speed=0.22),
            Step("Centre over the bolt", lambda v: above(v, 0.03) - carried(v), grip=1, yaw=start, speed=0.22, tol=0.002, wait=0.3),
            Step("Set it on the end", lambda v: above(v, 0.001) - carried(v), grip=1, yaw=start, speed=0.04, tol=0.001, wait=0.1, limit=1.5),
            Step("Find the thread", lambda v: above(v, -0.0003) - carried(v), grip=1, yaw=start, speed=0.01, tol=0.0008, wait=0.25, limit=1),
        ]
        for i in range(3):
            end = -start - (0.1 if i == 2 else 0)
            if i:
                steps += [Step("Turn the open hand back", yaw=start, wait=2),
                          Step("Grip the next flats", grip=1, yaw=start, wait=1, feel=True)]
            steps += [Step("Turn clockwise", lambda v, z=-PITCH * (i + 1) / 3: above(v, z), grip=1, yaw=end, speed=0.002, wait=2.2, limit=0.1),
                      Step("Let go", yaw=end, wait=0.5)]
        return steps + [Step("Lift clear", lambda v: above(v, 0.10), yaw=end)]
