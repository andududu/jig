"""Clip a real spring clamp (YCB 050) onto the edge of a standing board: take it by both handles, squeeze, push it over the edge, let go."""
import numpy as np

from .. import props
from ._finish import left
from .base import DARK, WOOD, Step, Task, box, fixed, loose

CLAMP = "clamp_ycb_050"
USE = props.product(CLAMP)["use"]
JAW, (BACK, _) = USE["jaw"], USE["handle"]      # from the pin to the jaws' tips, and to where the handles are widest
EDGE = 0.075            # m. How high above the table the clamp goes on
OVER = 0.028            # m. How far past the board's edge the jaws go; they slide back a little as they close
READY = 0.6             # rad. How far the spring is wound up already with the jaws closed
USUAL = 0.3             # rad. How far the clamp is open round the usual board: there the spring's force is the setting
PADS = 0.5              # the grip of the jaws' pads on the board. An estimate
TWIST = 0.0006          # m. How firmly a touch resists turning on the spot. MuJoCo lets the curved handle touch a pad in too few points to hold by itself.
                        # An estimate: evenly pressed along its whole 15.7 mm the handle would get friction 0.4 x 15.7 / 4 = 1.6 mm, and a real gripper reached 39
                        # percent of such a sum at least (Waltersson and Karayiannidis, arXiv 2410.19660, table 9). With half of it the Panda and the UR5e pass 9 of 20
WIDEST = 0.75           # rad. Further the handles don't go


class Clamp(Task):
    START = dict(lookat=(0.52, -0.03, 0.14), distance=0.95, azimuth=128, elevation=-28)
    name = "Clip a clamp onto a board"
    about = "Squeeze the clamp's handles, push its open jaws over the board's edge and let go. The board is fixed to the table."
    MOVES, THING = "board", "board"
    TAKES = ("clamp",)
    PRODUCTS = (CLAMP,)
    FIELDS = [("rating", "Spring force at the jaws", 20, 5, 80, 1, "N"),
              ("thickness", "Board thickness", 12, 4, 25, 1, "mm"),
              ("grip", "Handle friction", 0.4, 0.05, 1.5, 0.05, "")]
    PRESETS = [("Strong spring", dict(rating=50)), ("Thick board", dict(thickness=22)), ("Slippery handles", dict(grip=0.1))]
    UNITS = dict(height="mm", speed="mm/s", opening="degrees")

    def usual(self):
        return {"clamp": np.array([0.47, -0.14, USE["half_height"]]), "board": np.array([0.55, 0.07, EDGE])}

    def build(self, w):
        u = self.usual()
        board = fixed(w, "board", u["board"])       # its middle is on the edge that faces the robot
        box(board, (0.06, self.s["thickness"] / 2000, EDGE - 0.004), (0.06, 0, -0.004 + 0.008), WOOD, name="edge", friction=0.4)
        box(board, (0.045, 0.045, 0.004), (0.075, 0, 0.004 - EDGE), DARK)
        clamp = loose(w, "clamp", u["clamp"])
        props.fit(self.spec, clamp, CLAMP, "near", friction=self.s["grip"])
        # The pin's heads and the pad of its jaw belong to this half.
        for part in ("pin", "near_jaw"):
            props.fit(self.spec, clamp.add_body(name=part), CLAMP, part, friction=self.s["grip"] if part == "pin" else PADS)
        wing = clamp.add_body(name="wing")
        stiff = self.s["rating"] * JAW / (READY + USUAL)
        wing.add_joint(name="hinge", axis=(0, 0, 1), stiffness=stiff, springref=-READY, range=(0, WIDEST), limited=True, damping=0.004, armature=0.00002, solref_limit=(0.002, 1))
        props.fit(self.spec, wing, CLAMP, "far", friction=self.s["grip"])
        props.fit(self.spec, wing.add_body(name="far_jaw"), CLAMP, "far_jaw", friction=PADS)
        for g in self.spec.geoms:
            if g.name == "edge" or g.name.startswith(CLAMP):
                g.friction = [g.friction[0], TWIST, g.friction[2]]

    def steps(self):
        up = self.tip + 0.0025 - USE["half_height"]        # the fingers reach down to just above the table: short ones slid over the handles

        def aim(v, past):
            """The hand, for a clamp whose jaws' tips are this far past the board's edge."""
            return v.at("board") + [past - JAW, 0, 0] - (v.carry("clamp") if v.live else np.array([-BACK, 0, -up]))

        return [
            Step("Reach over the handles", lambda v: v.at("clamp") + [BACK, 0, up + 0.11]),
            Step("Lower the fingers", lambda v: v.at("clamp") + [BACK, 0, up], speed=0.13, tol=0.002, wait=0.2),
            Step("Squeeze the handles", grip=1, wait=1, feel=True, settle=0.6),
            Step("Lift it", lambda v: [*v.tcp[:2], EDGE + up + 0.06], grip=1, speed=0.16),
            Step("Open jaws to the edge", lambda v: aim(v, -0.02), grip=1, speed=0.2, tol=0.003, wait=0.2),
            Step("Push it over the edge", lambda v: aim(v, OVER), grip=1, speed=0.06, tol=0.002, limit=1.5, wait=0.15),
            Step("Let go", wait=0.6),
            Step("Lift clear", lambda v: v.at("board") + [OVER - JAW + BACK, 0, up + 0.11]),
        ]

    def measure(self, m, d):
        edge, top, clamp, wing = m.geom("edge").id, self.pos(d, "board"), d.body("clamp"), d.body("wing")
        where = lambda g: m.body(m.geom_bodyid[g]).name
        contacts = self.sim.contacts()
        # Round a thick board the pads meet it at their back, together with the arm behind them.
        press = [sum(n for a, b, n in contacts for x, y in ((a, b), (b, a)) if x == edge and where(y) in half) for half in (("clamp", "near_jaw"), ("wing", "far_jaw"))]
        tips = [half.xpos + half.xmat.reshape(3, 3) @ [JAW, side * 0.004, 0] - top for half, side in ((clamp, -1), (wing, 1))]
        around = tips[0][1] < 0 < tips[1][1] and all(abs(t[2]) < EDGE - 0.005 for t in tips)
        speed = self.speed(d, "clamp")
        return dict(depth=1000 * min(t[0] for t in tips) if around else 0.0, squeeze=min(press), lean=float(np.degrees(np.arccos(np.clip(clamp.xmat[8], -1, 1)))),
                    opening=float(np.degrees(d.joint("hinge").qpos[0])), height=self.height(m, d, "clamp"), speed=speed,
                    fixed=left(self, m, speed <= 10 and min(press) >= 1))

    def checks(self):
        return [("Both jaws past the edge, one on each side", "depth", ">=", 10, "mm"),
                ("Each jaw presses the board", "squeeze", ">=", 1, "N"),
                ("Clamp sits level", "lean", "<=", 15, "degrees"),
                ("Clamp holds still after release", "fixed", ">=", 1, "clamp")]
