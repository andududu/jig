import numpy as np

from .base import BLUE, GREEN, Step, Task, box, fixed, loose


class Wipe(Task):
    UNITS = dict(height="mm")
    name, about = "Wipe the surface", "Pick up the sponge and sweep every crumb out of the blue rectangle."
    FIELDS = [("crumbs", "Number of crumbs", 5, 2, 18, 1, ""), ("width", "Sponge width", 120, 50, 160, 5, "mm"),
              ("friction", "Crumb friction", 0.4, 0.1, 2.5, 0.1, "")]
    PRESETS = [("Narrow sponge", dict(width=50))]
    MOVES, THING = "sponge", "sponge"

    def usual(self):
        return {"sponge": np.array([0.44, -0.18, 0.03]), "patch": np.array([0.46, 0.09, 0.0])}

    def build(self, w):
        u = self.usual()
        h = self.s["width"] / 2000
        sponge = loose(w, "sponge", u["sponge"])
        box(sponge, (h, 0.022, 0.022), rgba=(1, 0.81, 0.17, 1), mass=0.06)
        box(sponge, (h, 0.022, 0.004), (0, 0, -0.026), GREEN, 0.02, friction=0.25, rank=1)

        patch = fixed(w, "patch", u["patch"])
        for side in (-1, 1):
            box(patch, (0.002, 0.092, 0.0001), (side * 0.08, 0, 0), BLUE, contype=0, conaffinity=0)
            box(patch, (0.078, 0.002, 0.0001), (0, side * 0.09, 0), BLUE, contype=0, conaffinity=0)
        # Scatter the first handful near the middle, then fill out to the edges.
        spots = [(-32, -61), (28, -44), (-9, -27), (-39, 13), (35, 65), (41, -7), (13, 23), (-22, 47),
                 (-47, -32), (49, 38), (4, -64), (55, -57), (-58, 57), (64, 8), (-65, -9), (2, 63), (-22, 0), (17, -7)]
        self.crumbs = []
        for i, (x, y) in enumerate(spots[:round(self.s["crumbs"])]):
            name = f"crumb{i}"
            self.crumbs.append(name)
            crumb = loose(w, name, u["patch"] + [x / 1000, y / 1000, 0.006])
            box(crumb, (0.007, 0.006, 0.006), rgba=(0.55, 0.25, 0.08, 1), mass=0.002,
                rank=3, friction=self.s["friction"])

    def steps(self):
        # Cover the central 100 mm where the first handful lies. Leave
        # 5 mm on each side for aim and overlap strokes by half the width.
        width = self.s["width"]
        count = 1 + max(0, int(np.ceil((110 - width) / (width / 2))))
        reach = (count - 1) * width / 4000
        steps = [
            Step("Reach over the sponge", lambda v: v.at("sponge") + [0, 0, 0.07]),
            Step("Lower the hand", lambda v: v.at("sponge"), speed=0.25, tol=0.004, wait=0.06, limit=1.1),
            Step("Grip the sponge", grip=1, wait=1.0, feel=True),
            Step("Lift", lambda v: np.array([*v.tcp[:2], 0.08]), grip=1, tol=0.01),
        ]

        def stroke(x):
            at = lambda v, y, z: v.at("patch") + [x, y, z]
            return [
                Step("Move to the edge", lambda v: at(v, -0.12, 0.08), grip=1),
                Step("Lower the sponge", lambda v: at(v, -0.12, 0.028), grip=1, speed=0.2, wait=0.08, limit=0.7),
                Step("Wipe across", lambda v: at(v, 0.105, 0.028), grip=1, speed=0.22, wait=0.08, limit=1.6),
                Step("Lift the sponge", lambda v: at(v, 0.105, 0.12), grip=1, tol=0.01),
            ]

        for x in np.linspace(-reach, reach, count):
            steps.extend(stroke(x))
        return steps

    def measure(self, m, d):
        centre = self.pos(d, "patch")
        left = 0
        for name in self.crumbs:
            delta = abs(self.pos(d, name)[:2] - centre[:2])
            edge = abs(d.body(name).xmat.reshape(3, 3)[:2]) @ [0.007, 0.006, 0.006]
            left += int(all(delta - edge < [0.08, 0.09]))

        # The sponge extends 30 mm below its grip and 22 mm above. Even a corner can still be touching.
        sponge = d.body("sponge")
        up = sponge.xmat[6:]
        bottom = sponge.xpos[2] * 1000 - 4 * up[2] - abs(up) @ [self.s["width"] / 2, 22, 26]
        return dict(left=left, height=bottom, cleared=len(self.crumbs) - left if bottom >= 50 else 0)

    def checks(self):
        return [("Crumbs left in the rectangle", "left", "<=", 0, "crumbs"),
                ("Swept clear and sponge lifted 50 mm", "cleared", ">=", round(self.s["crumbs"]), "crumbs")]
