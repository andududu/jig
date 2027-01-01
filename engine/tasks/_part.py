"""Shared settings and geometry for a loose part, standing on the table."""
import numpy as np

from .. import scans
from .base import CYL, box, loose


def dimensions(width=40, depth=0, height=0, shape=0, largest=120, deepest=None, tallest=160):
    # Zero follows width so a saved job with only "size" still gives the same cube.
    # deepest and tallest: a job whose steps cope with a long or a tall part (tray and stack take a tall one above its
    # middle) allows more than the others, up to a cracker box.
    return [("shape", "Shape", shape, 0, 1, 1, ""),
            ("size", "Width or diameter", width, 20, largest, 1, "mm"),
            ("depth", "Depth", depth, 0, deepest or largest, 1, "mm"),
            ("height", "Height", height, 0, tallest, 1, "mm"),
            ("offset", "Weight off centre, along the longer side", 0, -50, 50, 1, "mm")]


# A turned hand holds worse on many robots, so a block a few millimetres off square is taken like a square one. The hand
# turns only for a block clearly longer than wide: the side it would close on is more than LONG times the other. And it
# keeps its grip only while that side goes between the open fingers with ROOM mm to spare.
LONG, ROOM = 1.5, 2


class Part:
    def __init__(self, settings, tip=0.01):
        super().__init__(settings, tip)
        self.round = settings.get("shape", 0)
        if self.round not in (0, 1):
            raise ValueError("Choose 0 for a box or 1 for a cylinder.")
        self.width = settings.get("size", 40)
        self.depth = self.width if self.round else settings.get("depth") or self.width
        self.tall = settings.get("height") or self.width
        self.half = np.array([self.width, self.depth, self.tall]) / 2000
        self.offset = settings.get("offset", 0)
        limit = max(self.width, self.depth) / 2
        self.outside = ""
        if abs(self.offset) >= limit:       # can't be built: the run ends at once and says so
            self.outside = f"The weight would sit outside the part. Keep it less than {limit:g} mm from the centre."
            self.offset = 0

    def taken(self):
        """Where the hand takes a scanned shape, found from the shape itself (engine/scans.py grip): two faces opposite each
        other that the pads fit on, inside the opening, as near the centre of mass as they come. None for a block."""
        if not self.scan or self.take == "box" or not self.GRIPS or self.opening is None or getattr(self, "body", None) in scans.FINGERED:
            return None
        # opening[1] is how tall a thing the hand reaches the middle of: the fingers go half of that down past its top
        return scans.grip(self.scan, self.opening[0], self.least() / 1000, self.opening[1] / 2, self.s.get("grip", 1.0))

    def spot(self):
        """Where the hand goes on the part, sideways from its middle, in metres: 0 for a block, the found grip for a scan."""
        found = self.taken()
        return np.array([*found["spot"][:2], 0]) if found and found["ok"] else np.zeros(3)

    def fit(self):
        """A sentence if no side of the part goes between the open fingers. A tall part isn't refused: the hand takes it a
        little above the middle, and where the palm is in the way the run shows it. A scanned shape: the sentence of the
        search for a grip on the shape itself, if it found none."""
        if not self.GRIPS or self.opening is None:
            return ""
        if found := self.taken():       # and who can, since that is worked out from the shape as well
            job = getattr(type(self), "KIND", type(self)).__module__.rsplit(".", 1)[-1]
            return "" if found["ok"] else f"{found['why']} {scans.can(self.scan, job, self.s.get('grip', 1.0), getattr(self, 'body', None))}"
        gap, narrow = self.opening[0] * 1000, min(self.width, self.depth)
        if narrow > gap:
            side = "diameter" if self.round else "narrowest side"
            return f"The part’s {side} is {narrow:g} mm but the fingers on the {self.hand_name} open only {gap:g} mm."
        wide = max(self.width, self.depth)
        if wide < self.least():
            side = "diameter" if self.round else "widest side"
            return f"The part’s {side} is {wide:g} mm but the fingers on the {self.hand_name} close only to {self.least():g} mm."
        return ""

    def least(self):
        """The narrowest thing this hand can close on, in mm: a third number in its opening, for jaws that don't meet."""
        return self.opening[2] * 1000 if self.GRIPS and self.opening is not None and len(self.opening) > 2 else 0

    def high(self):
        """How far above the part's middle the hand has to hold it, in mm, because the palm meets the top first.
        A scanned shape: how far above the middle of its box the found grip is (not below: the steps take a part at its middle or higher)."""
        if (found := self.taken()) and found["ok"]:
            return max(0, found["spot"][2] * 1000)
        return max(0, (self.tall - self.opening[1] * 1000) / 2) if self.GRIPS and self.opening else 0

    def hint(self):
        """What else to know when the grip was lost."""
        high = self.high()
        return f"The fingers don't reach the middle of a part {self.tall:g} mm tall: the hand held it {high:.0f} mm above, so it can tip." if high > 5 else ""

    def part(self, w, name, pos, color, friction=1.0, scan=True):
        """scan=False: this part stays a block of the same size, where the run's scanned shape is another part."""
        self.failure = self.outside or self.fit()
        body = loose(w, name, pos)
        self.parts = [*getattr(self, "parts", ()), name]
        mass = self.s["mass"] / 1000
        if scan and self.scan:      # its own surface, outline and centre of mass; width, depth and height are the box around it
            return scans.add(self.spec, body, self.scan, mass, friction, color)
        geom = box(body, self.half, rgba=color, mass=mass, friction=friction)
        x, y, z = self.half
        if self.round:
            geom.type, geom.size = CYL, (x, z, 0)
        if self.offset:
            # Move a fraction of the uniform mass to the long end. The shape and
            # its position sensor stay centred. Use the parallel axis theorem.
            axis = np.array([1, 0, 0]) if x >= y else np.array([0, 1, 0])
            shift, end = self.offset / 1000, max(x, y)
            variance = self.half ** 2 / ([4, 4, 3] if self.round else 3)
            variance = variance * (1 - abs(shift) / end) + axis * abs(shift) * (end - abs(shift))
            body.explicitinertial = True
            body.mass, body.ipos = mass, axis * shift
            body.inertia = mass * (sum(variance) - variance)
        return geom

    def extent(self, d, name):
        """Distances from the centre to the outermost points along the world axes, in metres."""
        rotation = abs(d.body(name).xmat.reshape(3, 3))
        if self.round:
            return np.linalg.norm(rotation[:, :2], axis=1) * self.half[0] + rotation[:, 2] * self.half[2]
        return rotation @ self.half

    def grasp(self, steps):
        """Keep the usual grip while the block fits the hand that way and is not clearly longer than wide: LONG and ROOM say
        how long and how much room. Otherwise turn before descending, to take a rectangle by its narrow side.
        A hand with a line of its own (spots: keep_grip, in mm) keeps its grip up to that width instead.
        A hand whose jaws don't meet takes the wider side where the narrow one would fall through."""
        steps = self.free_wrist(steps)
        if (found := self.taken()) and found["ok"]:      # a scanned shape: the hand closes along the line found on the shape, LONG and ROOM are for blocks
            # At no turn the fingers close along y (along x on a hand that says grip_across_x). Of the two turns that put them on the line, the one nearer the hand's usual quarter turn.
            along = found["yaw"] + (0 if self.spots.get("grip_across_x", False) else -np.pi / 2)
            near = self.spots.get("quarter", -np.pi / 2) if abs(np.sin(along)) > 0.5 else 0.0
            yaw = min((along + k * np.pi for k in (-2, -1, 0, 1, 2)), key=lambda a: abs(a - near))
            if abs(yaw - steps[0].yaw) > 0.05:
                steps[0].wait += 0.6
            for step in steps:
                step.yaw = yaw
            return steps
        # Which side the hand closes on when it is not turned: the width if the yaw the rule gives a block deeper than wide
        # is the hand's own usual yaw, else the depth.
        usual = -np.pi / 2 if not self.spots.get("grip_across_x", False) else 0
        mine, other = (self.width, self.depth) if np.isclose(np.cos(usual - self.spots.get("neutral", 0.0)) ** 2, 1) else (self.depth, self.width)
        keep = self.spots.get("keep_grip")
        if keep is None and self.opening is not None:
            keep = min(self.opening[0] * 1000 - ROOM, LONG * other)
        if self.width != self.depth and not (keep and other < mine <= keep):
            across_x = self.width < self.depth
            if min(self.width, self.depth) < self.least():       # jaws that don't meet take it by the side they can close on
                across_x = not across_x
            # The quarter turn goes the way that keeps the wrist off its stop (spots: quarter, for a wrist that can't go the usual way).
            yaw = self.spots.get("quarter", -np.pi / 2) if across_x != self.spots.get("grip_across_x", False) else 0
            if steps[0].yaw != yaw:
                steps[0].wait += 0.6
            for step in steps:
                step.yaw = yaw
        return steps
