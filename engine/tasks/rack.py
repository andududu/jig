import numpy as np

from .. import props
from ._finish import left
from .base import CYL, DARK, GREEN, GREY, Step, Task, box, fixed, loose

PRODUCT = "plate_ycb_029"
USE = props.product(PRODUCT)["use"]
RADIUS, PINCH, ROLL = USE["radius"], np.array(USE["pinch"]), np.radians(USE["pinch_roll"])
PRONG_X, PRONG_R, PRONG_H = 0.044, 0.004, 0.074
LEAN = 12       # degrees. By itself the plate rests at up to 10.3 in the usual slot, at 16.7 in one of 44 mm (31 December 2026)


def surface():
    data = props.shape(PRODUCT)
    return np.vstack([data["plate_v"], *(data[f"touch_{i}"] for i in range(len(data["touch_names"])))])


SURFACE = surface()


class Rack(Task):
    PRODUCTS = (PRODUCT,)
    UNITS = dict(height="mm", speed="mm/s")
    name = "Put the plate in the rack"
    about = "Take the plate by its top rim and stand it between the green prongs. It starts upright in a small stand."
    FIELDS = [("width", "Slot width", 36, 8, 58, 2, "mm"),
              ("grip", "Rim friction", USE["friction"], 0.005, 1.5, 0.005, "")]
    PRESETS = [("Slot narrower than the plate", dict(width=8))]
    MOVES, THING = "plate", "plate"
    UPRIGHT = ROLL
    # Tried with the real plate, 20 starts each or not even able to start with the hand tipped (31 December 2026).
    NOT_FOR = {**dict.fromkeys(("piper", "rby1", "koch", "so100", "so101"), "Its hand can’t tip to the plate’s rim")}

    def usual(self):
        return {"plate": np.array([0.47, -0.16, RADIUS]), "rack": np.array([0.47, 0.15, 0.008])}

    def build(self, w):
        u = self.usual()
        plate = loose(w, "plate", u["plate"])
        props.put(self.spec, plate, PRODUCT, friction=self.s["grip"])
        part, = props.product(PRODUCT)["part"]
        plate.mass, plate.ipos, plate.fullinertia, plate.explicitinertial = part["mass"], part["com"], part["inertia"], True
        # The plate has no flat edge. Support it with a second pair of posts
        # on each side at the starting spot. A knock still acts on the plate.
        stand = fixed(w, "stand", u["plate"] + [0, self.s["shift"] / 1000, -RADIUS])
        rack = fixed(w, "rack", u["rack"])
        box(rack, (0.095, 0.088, 0.004), (0, 0, -0.004), DARK)
        for side in (-1, 1):
            for x in (-PRONG_X, PRONG_X):
                for support, y, color in ((stand, USE["half_depth"] + 0.001 + PRONG_R, GREY),
                                          (rack, self.s["width"] / 2000 + PRONG_R, GREEN), (rack, 0.078, GREY)):
                    support.add_geom(type=CYL, size=(PRONG_R, PRONG_H / 2, 0), pos=(x, side * y, PRONG_H / 2), rgba=color)

    def steps(self):
        # The rim slopes. Between flat, upright fingers the whole plate turns as it is lifted, until the rim lies flat against
        # them: 17 to 31 degrees measured. So the hand tips to the slope, as a person's does, and the plate hangs upright.
        back = np.array([0, -np.sin(ROLL), np.cos(ROLL)])       # out of the grip, along the fingers
        rim = RADIUS + PINCH[2]
        clear = rim + PRONG_H + 0.04
        return [
            Step("Reach over the rim", lambda v: v.at("plate") + PINCH + 0.093 * back, wait=0.35),
            Step("Lower the fingers", lambda v: v.at("plate") + PINCH, speed=0.17, wait=0.14),
            Step("Grip the rim", grip=1, wait=1.0, feel=True),
            Step("Lift clear of the prongs", lambda v: [*v.tcp[:2], clear], grip=1, speed=0.2),
            Step("Carry it over the slot", lambda v: v.at("rack") + [0, PINCH[1], clear - 0.008], grip=1, speed=0.25, wait=0.15),
            Step("Lower the plate", lambda v: v.at("rack") + [0, PINCH[1], rim + 0.004], grip=1, speed=0.14, wait=0.12),
            Step("Let go", wait=0.45),
            Step("Lift away", lambda v: v.at("rack") + [0, PINCH[1], rim] + 0.093 * back),
        ]

    def measure(self, m, d):
        p = self.pos(d, "plate") - self.pos(d, "rack")
        rot = d.body("plate").xmat.reshape(3, 3)
        lean = round(float(np.degrees(np.arccos(np.clip(abs(rot[1, 1]), 0, 1)))), 10)
        # Check the actual cross-section between each pair of prongs. The
        # bottom rim is offset from the foot, and the plate can lean.
        points = props.shape(PRODUCT)["plate_v"] @ rot.T + p
        outside = max(0, abs(p[0]) * 1000 - 15)
        for x in (-PRONG_X, PRONG_X):
            dx = points[:, 0] - x
            near = (abs(dx) < PRONG_R) & (points[:, 2] <= PRONG_H)
            if near.any():
                edge = abs(points[near, 1]) + np.sqrt(PRONG_R**2 - dx[near]**2) - PRONG_R
                outside = max(outside, float(edge.max()) * 1000 - self.s["width"] / 2)
            else:
                # Above or away from the prongs, report lateral clearance at the current position.
                outside = max(outside, (abs(p[1]) + USE["half_depth"]) * 1000 - self.s["width"] / 2)
        speed = self.speed(d, "plate")
        # A plate tilted within the allowed angle can stand on its rim with
        # its centre several mm lower than when vertical. Test the gap itself.
        height = 1000 * float(d.body("plate").xpos[2] + (SURFACE @ rot[2]).min())
        return dict(outside_slot=outside, lean=lean, resting_height_error=abs(height - self.pos(d, "rack")[2] * 1000),
                    height=height, speed=speed,
                    placed=left(self, m, outside <= 0.5 and speed <= 10))

    def checks(self):
        return [("Plate between the green prongs", "outside_slot", "<=", 0.5, "mm outside the slot"),
                ("Plate stands upright", "lean", "<=", LEAN, "degrees"),
                ("Plate down on the rack", "resting_height_error", "<=", 2, "mm above or below its resting height"),
                ("Plate stays put with the hand clear", "placed", ">=", 1, "plate")]
