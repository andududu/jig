"""A place laid with real things: a mug, a fork, a knife and a plate, all scans from the YCB set."""
import numpy as np

from .. import props
from ._finish import left
from .base import Step, Task, box, fixed, loose

PRODUCT = {"fork": "fork_ycb_030", "knife": "knife_ycb_032", "mug": "mug_ycb_025"}
PLATE = "plate_ycb_029"
USE = {key: props.product(name)["use"] for key, name in PRODUCT.items()}
FLAT = props.product(PLATE)["use"]
MAT = 0.004         # the mat's top above the table


def surface(key):
    data, name = props.shape(PRODUCT[key]), PRODUCT[key]
    seen = [data[f"{part['name']}_v"] for part in props.product(name)["part"]]
    return np.vstack([*seen, *(data[f"touch_{i}"] for i in range(len(data["touch_names"])))])


SURFACE = {key: surface(key) for key in PRODUCT}


class Table(Task):
    PRODUCTS = (*PRODUCT.values(), PLATE)
    UNITS = dict(fork_height="mm", knife_height="mm", mug_height="mm", tilt="degrees", speed="mm/s")
    name, about = "Set the table", "Put the fork to the left of the plate, the knife to the right and the mug above the knife."
    FIELDS = [("tol", "How far off is allowed", 12, 0.1, 25, 0.1, "mm"),
              ("grip", "Friction of mug, fork and knife", USE["fork"]["friction"], 0.1, 1.0, 0.01, ""),
              ("stray", "Fork and knife off their spots", 5, 0, 15, 1, "mm")]
    MOVES, THING = "mug", "mug"
    # The plate is 261 mm across. Fork and knife lie 20 mm beside it, the ends of their handles in one line just inside the mat, and the mug stands behind the
    # knife's tip, its handle pointing away from the arm. In that order: what comes later never passes over what stands already.
    MIDDLE = np.array([0.49, 0.095])
    PLACES = {"mug": (0.625, -0.072), "knife": (0.340 - USE["knife"]["ends"][0], -0.066), "fork": (0.340 - USE["fork"]["ends"][0], 0.256)}

    def usual(self):
        return {"mug": np.array([0.570, -0.25, USE["mug"]["base"]]),
                "fork": np.array([0.45, 0.340, USE["fork"]["grip_height"]]),
                "knife": np.array([0.492 - USE["knife"]["ends"][1], -0.215, USE["knife"]["grip_height"]])}

    def scatter(self, seed):
        """Fork and knife each lie `stray` mm off their spot, every start in a direction of its own."""
        way = np.random.default_rng([seed, 31]).uniform(0, 2 * np.pi, 2)
        return {n: self.s["stray"] / 1000 * np.array([np.cos(a), np.sin(a)]) for n, a in zip(("fork", "knife"), way)}

    def build(self, w):
        # From behind the handles to behind the mug's handle, and from the mug's side to beyond the fork.
        near, far, right, side = 0.330, 0.705, -0.125, 0.277
        mat = fixed(w, "mat", ((near + far) / 2, (right + side) / 2, 0))
        box(mat, ((far - near) / 2, (side - right) / 2, MAT / 2), (0, 0, MAT / 2), (0.18, 0.52, 0.46, 1), rank=3)
        # The plate lies there already. Its file has it standing on its rim, the dish facing -y; here it lies on its foot.
        plate = fixed(w, "plate", (*self.MIDDLE, MAT + FLAT["half_depth"]))
        plate.quat = (np.sqrt(0.5), -np.sqrt(0.5), 0, 0)
        props.put(self.spec, plate, PLATE, friction=FLAT["friction"])

        u = self.usual()
        for key, name in PRODUCT.items():
            thing = loose(w, key, u[key])
            props.put(self.spec, thing, name, friction=self.s["grip"], twist=props.SOME_TWIST if key == "knife" else props.NO_TWIST)      # without, the knife turns in the xArm 7's fingers, 1 of 20
            if key == "mug":        # its scan bulges inwards: the sheet's own weight, not the volume's (tasks/mug.py)
                part, = props.product(name)["part"]
                thing.mass, thing.ipos, thing.fullinertia, thing.explicitinertial = part["mass"], part["com"], part["inertia"], True

    def steps(self):
        return [*self.set_mug(), *(step for n in ("knife", "fork") for step in self.lay(n, self.PLACES[n]))]

    def set_mug(self):
        """By its near wall below the rolled rim, as when it is hung up; around it with a hand that opens wide enough."""
        use = USE["mug"]
        aside = 0.0 if self.opening and self.opening[0] >= use["diameter"] else -use["pinch_radius"]
        # Fingers that end at the grip point (xArm 7) would hold only the rim, and the mug turns over it as over a hinge. So their tips go as deep as the UR5e's.
        deep = use["pinch_z"] if self.tip > 0.005 else self.tip + 0.0103
        grasp, high = np.array([0, aside, deep]), 0.17

        def over(v, lift):
            """The hand where the mug stands on its place, or `lift` above it."""
            carried = v.carry("mug") if v.live else -grasp
            return np.array([*self.PLACES["mug"], MAT + use["base"] + 0.002 + lift]) - carried

        return [
            Step("Reach over the mug", lambda v: v.at("mug") + grasp + [0, 0, 0.09], speed=0.48, tol=0.01, limit=2),
            Step("Take the rim", lambda v: v.at("mug") + grasp, speed=0.2, tol=0.003, limit=1.5),
            Step("Take hold", grip=1, wait=1.0, feel=True),
            Step("Lift", lambda v: np.array([*v.tcp[:2], high]), grip=1, speed=0.25, tol=0.012, limit=1.5),
            Step("Carry the mug into place", lambda v: over(v, 0.09), grip=1, speed=0.30, tol=0.004, limit=2),
            Step("Set it down", lambda v: over(v, 0), speed=0.12, grip=1, tol=0.002, wait=0.1, limit=1.6),
            Step("Let go", wait=0.3),
            Step("Lift the hand", lambda v: np.array([*v.tcp[:2], 0.19]), speed=0.25, tol=0.012, limit=1.5),
        ]

    def lay(self, n, xy):
        h, clear = self.usual()[n][2], 0.065
        grip = self.tip + 0.0015        # as low as the fingertips allow: at the middle of the handle the xArm 7 had it 1.6 mm from the end of its pads
        place = lambda v, z: np.array([*xy, z]) - v.carry(n) * [1, 1, 0]
        return [
            Step(f"Reach over the {n}", lambda v: v.at(n) + [0, 0, clear - h], speed=0.48, tol=0.01, limit=2),
            Step("Go down", lambda v: v.at(n) + [0, 0, grip - h], speed=0.28, tol=0.003, limit=1.5),
            Step("Take hold", grip=1, wait=1.0, feel=True),
            Step("Lift", lambda v: np.array([*v.tcp[:2], clear]), grip=1, tol=0.012, limit=1.5),
            Step(f"Carry the {n} into place", lambda v: place(v, clear), grip=1, speed=0.39, tol=0.004, limit=2),
            Step("Set it down", lambda v: place(v, grip + 0.011), speed=0.22, grip=1, tol=0.003, wait=0.05, limit=1.6),
            Step("Let go", wait=0.16),
            Step("Lift the hand", lambda v: np.array([*v.tcp[:2], clear]), tol=0.012, limit=1.2),
        ]

    def measure(self, m, d):
        result, u = {}, self.usual()
        for n, xy in self.PLACES.items():
            off = self.pos(d, n) - [*xy, u[n][2] + MAT]
            # Check both ends, so cutlery laid across the plate won't count.
            turn = d.body(n).xmat[::3] - [1, 0, 0]
            ends = (0,) if n == "mug" else USE[n]["ends"]
            result[f"{n}_from_place"] = float(max(np.linalg.norm(off + x * turn) for x in ends) * 1000)
            result[f"{n}_height"] = 1000 * (d.body(n).xpos[2] + (SURFACE[n] @ d.body(n).xmat[6:]).min())
        result["tilt"] = float(np.degrees(np.arccos(np.clip(d.body("mug").xmat[8], -1, 1))))
        result["speed"] = max(self.speed(d, n) for n in self.PLACES)
        in_place = all(result[f"{n}_from_place"] <= self.s["tol"] for n in self.PLACES)
        result["placed"] = left(self, m, in_place and result["tilt"] <= 8 and result["speed"] <= 10)
        return result

    def checks(self):
        return [(label, f"{n}_from_place", "<=", self.s["tol"], "mm from its place") for n, label in
                (("fork", "Fork on the left"), ("knife", "Knife on the right"), ("mug", "Mug above the knife"))] + [
            ("Table set with the mug upright and the hand clear", "placed", ">=", 1, "place setting")]
