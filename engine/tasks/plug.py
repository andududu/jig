import numpy as np

from ._finish import left
from .base import BLUE, DARK, FIRM, GREY, ORANGE, SLIDE, Step, Task, box, fixed, loose


class Plug(Task):
    UNITS = dict(height="mm", speed="mm/s")
    name, about = "Plug it in", "Lift the plug from its stand, turn it to match the socket and push both pins home."
    FIELDS = [("gap", "Extra width of each hole", 4, 0.1, 6, 0.1, "mm"),
              ("angle", "Socket turned by", 35, 0, 165, 5, "degrees"),
              ("force", "Push needed per pin", 1, 0.2, 30, 0.2, "N")]
    PRESETS = [("Stiff socket contacts", dict(force=30))]
    MOVES, THING = "socket", "socket"
    TAKES = ("plug", "stand")
    APART = (("socket", "left"), ("socket", "right"))

    def usual(self):
        a = np.deg2rad(self.s["angle"])
        socket = np.array([0.47, 0.11, 0.035])
        return {"plug": np.array([0.47, -0.14, 0.055]), "socket": socket,
                "stripe": socket + 0.04 * np.array([np.cos(a), np.sin(a), 0])}

    def build(self, w):
        def part(*args, **kwargs):
            geom = box(*args, **kwargs)
            geom.solref[:] = (0.004, 1)
            return geom

        u = self.usual()
        stand = fixed(w, "stand", u["plug"] - [0, 0, 0.055])
        box(stand, (0.034, 0.024, 0.003), (0, 0, 0.003), DARK)
        plug = loose(w, "plug", u["plug"])
        grip = part(plug, (0.024, 0.016, 0.025), rgba=ORANGE, mass=0.08)
        grip.solimp[:] = (0.95, 0.99, 0.001, 0.5, 2)
        box(plug, (0.006, 0.003, 0.0005), (0.017, 0, 0.0255), GREY, mass=0)
        for sign in (-1, 1):
            box(stand, (0.006, 0.022, 0.012), (sign * 0.024, 0, 0.018), DARK)
            part(plug, (0.003, 0.004, 0.011), (sign * 0.012, 0, -0.036), GREY, mass=0.004, friction=0.65)

        socket = fixed(w, "socket", u["socket"])
        a = np.deg2rad(self.s["angle"]) / 2
        socket.quat = (np.cos(a), 0, 0, np.sin(a))
        box(socket.add_body(name="stripe", pos=(0.04, 0, 0)), (0.006, 0.003, 0.0005), (0, 0, 0.0005), GREY)
        x, y = np.array([0.003, 0.004]) + self.s["gap"] / 2000
        part(socket, (0.012 - x, y, 0.0175), (0, 0, -0.0175), BLUE, friction=0.65)
        for sign, name in [(-1, "left"), (1, "right")]:
            part(socket, (0.05, (0.04 - y) / 2, 0.0175), (0, sign * (0.04 + y) / 2, -0.0175), BLUE, friction=0.65)
            part(socket, ((0.038 - x) / 2, y, 0.0175), (sign * (0.062 + x) / 2, 0, -0.0175), BLUE, friction=0.65)
            # Each pin must slide its own contact down against friction.
            contact = socket.add_body(name=name, pos=(sign * 0.012, 0, -0.006), gravcomp=1)
            contact.add_joint(name=name, type=SLIDE, axis=(0, 0, -1), limited=True, range=(0, 0.019),
                              frictionloss=self.s["force"], damping=1, **FIRM)
            part(contact, (x - 0.0001, y - 0.0001, 0.003), rgba=DARK, mass=0.02)

    def steps(self):
        def over(v, z):
            return v.at("socket") + [0, 0, z]

        # Finish turning before the pins reach the edge of the holes.
        turn_time = self.spots.get("plug_turn_time", 0.65)
        place = [
            Step("Turn to match the socket", lambda v: over(v, 0.057), grip=1, wait=turn_time, limit=0.1),
            Step("Push both pins in", lambda v: over(v, 0.017), grip=1, speed=0.055, wait=0.25, limit=1.3),
            Step("Let go", wait=0.45),
            Step("Lift away", lambda v: v.at("socket") + [0, 0, 0.18]),
        ]

        def lift(v):
            stripe = v.at("stripe") - v.at("socket")
            for step in place:
                step.yaw = np.arctan2(stripe[1], stripe[0])
            return np.array([0.47, -0.14, 0.19])

        return [
            Step("Reach over the plug", lambda v: v.at("plug") + [0, 0, 0.15]),
            Step("Lower the fingers", lambda v: v.at("plug"), speed=0.2, tol=0.003, wait=0.15),
            Step("Grip the plug", grip=1, wait=1.0, feel=True, settle=0.2),
            Step("Lift it off the stand", lift, grip=1, speed=0.2, wait=0.2, tol=0.005),
            Step("Carry it over the socket", lambda v: over(v, 0.057), grip=1, speed=0.24, tol=0.003),
        ] + place

    def measure(self, m, d):
        socket, plug = d.body("socket"), d.body("plug")
        # Check each tip in the socket frame, so swapping the pins cannot pass.
        pins = np.array([[-0.012, 0, -0.047], [0.012, 0, -0.047]])
        tips = (pins @ plug.xmat.reshape(3, 3).T + plug.xpos - socket.xpos) @ socket.xmat.reshape(3, 3)
        off = np.max(np.abs((tips - pins)[:, :2]))
        depth = max(0, -np.max(tips[:, 2])) if off < self.s["gap"] / 2000 + 0.0005 else 0
        travel = min(d.joint(name).qpos[0] for name in ("left", "right"))
        speed = self.speed(d, "plug")
        seated = depth >= 0.019 and travel >= 0.016 and speed <= 10
        return dict(depth=1000 * depth, travel=1000 * travel, speed=speed, height=self.height(m, d, "plug"),
                    seated=left(self, m, seated))

    def checks(self):
        return [("Both pins are in", "depth", ">=", 19, "mm"),
                ("Both contacts are pushed down", "travel", ">=", 16, "mm"),
                ("Plug stays in with the hand clear", "seated", ">=", 1, "plug")]
