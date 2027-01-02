import numpy as np

from .. import props
from ._finish import left
from .base import BLUE, CYL, NO_TWIST, WOOD, Step, Task, box, fixed, loose

PRODUCT = "mug_ycb_025"
USE = props.product(PRODUCT)["use"]
LOOP = np.array(USE["loop"])
NEXT = np.roll(LOOP, -1, axis=0)
# All the shape's points move together. One projection includes the inner
# and outer surfaces and avoids traversing every handle piece at each tick.
def vertices():
    a = props.shape(PRODUCT)
    return np.vstack([a["mug_v"], *(a[f"touch_{i}"] for i in range(len(a["touch_names"])))])


POINTS = vertices()


def inside(x, z):
    """Odd crossing count to the right in the handle's own plane."""
    crosses = (LOOP[:, 1] > z) != (NEXT[:, 1] > z)
    a, b = LOOP[crosses], NEXT[crosses]
    return np.count_nonzero(a[:, 0] + (z - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1]) > x) % 2


class Mug(Task):
    UNITS = dict(centre_z="mm", height="mm", speed="mm/s")
    name = "Hang the mug"
    about = ("Slide the handle over the peg and let go. The mug has to stay hanging. "
             "Jig uses a scan of a real mug from the YCB set, maker unknown.")
    PRODUCTS = (PRODUCT,)
    FIELDS = [("length", "Peg length", 110, 40, 140, 5, "mm"),
              ("grip", "Rim friction", USE["friction"], 0.1, 1.0, 0.01, "")]
    MOVES, THING = "rack", "rack"
    TAKES = ("mug",)
    # An angled rack makes a sideways knock move the peg across the opening.
    YAW = -np.pi / 6
    QUAT = (np.cos(YAW / 2), 0, 0, np.sin(YAW / 2))

    def usual(self):
        return {"mug": np.array([0.47, -0.17, USE["base"]]), "rack": np.array([0.59, 0.14, 0.17])}

    def build(self, w):
        u, length = self.usual(), self.s["length"] / 1000
        rack = fixed(w, "rack", u["rack"])
        rack.quat = self.QUAT
        box(rack, (0.085, 0.065, 0.008), (0, -0.025, -0.162), WOOD)
        box(rack, (0.022, 0.016, 0.09), (0, 0.016, -0.064), WOOD)
        rack.add_geom(name="peg", type=CYL, size=(0.009, length / 2, 0), pos=(0, -length / 2, 0),
                      euler=(np.pi / 2, 0, 0), rgba=BLUE, priority=3, condim=6, friction=(0.9, NO_TWIST, 0.004), solref=(0.006, 1))

        mug = loose(w, "mug", u["mug"])
        mug.quat = self.QUAT
        props.put(self.spec, mug, PRODUCT, friction=self.s["grip"])
        # Collision volumes include the scan’s interior bulge. Exclude it from the sheet mass.
        part, = props.product(PRODUCT)["part"]
        mug.mass, mug.ipos, mug.fullinertia, mug.explicitinertial = part["mass"], part["com"], part["inertia"], True

    def steps(self):
        centre, height = USE["peg_target"]
        # Pinch the near wall below the rolled lip. A jaw on each side of
        # the handle would block the peg where it has to pass through.
        rim = USE["pinch_radius"] * np.array([np.sin(self.YAW), -np.cos(self.YAW), 0])
        if self.opening and self.opening[0] >= USE["diameter"]:
            rim[:] = 0
        grasp = rim + [0, 0, USE["pinch_z"]]
        length = self.s["length"] / 1000
        approach = max(0.17, length + 0.06)
        release = max(0.055, length - 0.03)

        def aim(v, y, z):
            c, s = np.cos(self.YAW), np.sin(self.YAW)
            x, y = -centre * c - y * s, -centre * s + y * c
            offset = v.carry("mug") if v.live else -grasp
            return v.at("rack") + [x, y, z - height] - offset

        held = lambda v: np.linalg.norm(v.at("mug") + grasp - v.tcp) < 0.05
        return [
            Step("Reach over the mug", lambda v: v.at("mug") + rim + [0, 0, 0.15], yaw=self.YAW),
            Step("Take the rim", lambda v: v.at("mug") + grasp, speed=0.18, tol=0.003, limit=1.4, yaw=self.YAW),
            Step("Take hold", grip=1, wait=1.0, feel=True, yaw=self.YAW),
            Step("Lift", lambda v: np.array([*v.tcp[:2], 0.17]), grip=1, speed=0.2, tol=0.01, ok=held, yaw=self.YAW),
            Step("Line up the handle", lambda v: aim(v, -approach, 0), grip=1, speed=0.22, tol=0.003, wait=0.15, yaw=self.YAW),
            Step("Slide it onto the peg", lambda v: aim(v, -release, 0), grip=1, speed=0.1, tol=0.003, limit=1.6, yaw=self.YAW),
            Step("Lower it onto the peg", lambda v: aim(v, -release, -USE["lower"]), grip=1, speed=0.05, wait=0.15, limit=0.6, yaw=self.YAW),
            Step("Let go", wait=0.5, yaw=self.YAW),
            Step("Lift the hand clear", lambda v: np.array([*v.tcp[:2], 0.32]), tol=0.02, wait=2.5, yaw=self.YAW),
        ]

    def measure(self, m, d):
        # Intersect the peg axis with the plane of the loop in the moving mug's own coordinates.
        mug = d.body("mug")
        rot = mug.xmat.reshape(3, 3)
        root = (self.pos(d, "rack") - mug.xpos) @ rot
        axis = d.body("rack").xmat[1::3] @ rot
        depth = 0.0
        if abs(axis[1]) > 0.1:
            along = root[1] / axis[1]
            x, _, z = root - along * axis
            if along > 0 and inside(x, z):
                depth = self.s["length"] - 1000 * along
        centre_z = mug.xpos[2] * 1000
        speed = self.speed(d, "mug")
        # A shallow catch still has a height. The depth check stands on its own.
        hanging = left(self, m, speed <= 20)
        return dict(depth=depth, centre_z=centre_z, height=centre_z + 1000 * float((POINTS @ rot[2]).min()),
                    hanging_centre_z=centre_z if hanging else 0, speed=speed)

    def checks(self):
        # A settled mug stayed on this peg from 1 mm past centre in all eight 0.2 m/s push directions, even at peg friction 0.3.
        return [("Peg passes through the handle", "depth", ">=", 1, "mm past the middle"),
                ("Mug hangs still after release", "hanging_centre_z", ">=", 85, "mm above the table at the mug centre")]
