import mujoco
import numpy as np

from ._finish import left
from .base import CYL, DARK, FIRM, GREY, NO_TWIST, ORANGE, SLIDE, WOOD, Step, Task, box, fixed

BALL = mujoco.mjtGeom.mjGEOM_SPHERE


class Door(Task):
    UNITS = dict(angular_speed="degrees/s", depth="mm")
    ORDER = 80
    name, about = "Close the cupboard door", "Push the orange knob until the door clicks shut, then lift the hand off and back away."
    FIELDS = [("open", "Starts open by", 45, 15, 100, 5, "degrees"), ("drag", "Hinge friction", 0.08, 0, 4, 0.02, "N m"),
              ("latch", "Catch spring stiffness", 1, 0.2, 6, 0.2, "N/mm")]
    PRESETS = [("Stiff hinge", dict(drag=4))]
    MOVES, THING, GRIPS = "cupboard", "cupboard", False
    APART = (("cupboard", "catch"),)

    def usual(self):
        # Keep the back of the cupboard clear of the shoulder.
        return {"cupboard": np.array([self.spots.get("cupboard_x", 0.40), 0.108, 0])}

    def build(self, w):
        b = fixed(w, "cupboard", self.usual()["cupboard"])
        for z in (0.013, 0.165):
            box(b, (0.07, 0.115, 0.006), (-0.08, -0.108, z), WOOD)
        for y in (-0.217, 0.001):
            box(b, (0.07, 0.006, 0.08), (-0.08, y, 0.08), WOOD)
        box(b, (0.005, 0.115, 0.08), (-0.155, -0.108, 0.08), WOOD)
        box(b, (0.005, 0.004, 0.06), (-0.006, 0.002, 0.099), DARK, contype=0, conaffinity=0)
        b.add_geom(type=CYL, size=(0.006, 0.075, 0), pos=(0, 0, 0.099), rgba=DARK, contype=0, conaffinity=0)
        a = np.radians(self.s["open"])
        door = b.add_body(name="door", quat=(np.cos(a / 2), 0, 0, np.sin(a / 2)))
        door.add_joint(name="hinge", type=mujoco.mjtJoint.mjJNT_HINGE, axis=(0, 0, 1), ref=a,
                       range=(0, np.radians(100)), limited=True, damping=0.08, frictionloss=self.s["drag"],
                       **FIRM)
        box(door, (0.008, 0.105, 0.066), (0, -0.108, 0.099), GREY, 0.4)
        box(door, (0.017, 0.007, 0.007), (0.025, -0.17, 0.14), DARK, 0.02)
        box(door, (0.009, 0.010, 0.018), (0.05, -0.17, 0.14), ORANGE, 0.03)
        # A bead on the door must ride over a spring-loaded ball on the sill.
        box(b, (0.022, 0.018, 0.009), (0.009, -0.19, 0.009), DARK)
        catch = b.add_body(name="catch", pos=(0.009, -0.19, 0.016), gravcomp=1)
        catch.add_joint(type=SLIDE, name="plunger", axis=(0, 0, -1), stiffness=1000 * self.s["latch"], damping=10)
        for body, pos in ((catch, (0, 0, 0)), (door, (0, -0.19, 0.029))):
            body.add_geom(type=BALL, size=(0.009, 0, 0), pos=pos, mass=0.05, rgba=DARK,
                          friction=(0.05, NO_TWIST, 0.001), solref=(0.004, 1), solimp=(0.98, 0.999, 0.0005, 0.5, 2))

    def steps(self):
        def arc(v, angle, reach):
            a = np.radians(angle)
            x, y = np.cos(a), np.sin(a)
            return v.at("cupboard") + [reach * x + 0.17 * y, reach * y - 0.17 * x, 0.13 + self.tip]

        # At full stretch the fingers can meet the knob before reaching the target.
        limit = self.spots.get("door_approach", 4.0)
        start = lambda v: arc(v, self.s["open"], 0.108)

        return self.free_wrist([
            Step("Reach past the knob", lambda v: start(v) + [0, 0, 0.12], grip=1, limit=limit),
            Step("Lower the fingers", start, grip=1, speed=0.18, limit=limit),
            Step("Swing the door in", lambda v: arc(v, self.s["open"] / 2, 0.071), grip=1, speed=0.14, limit=2),
            Step("Press past the catch", lambda v: arc(v, 0, 0.074), grip=1, speed=0.1, wait=0.15, limit=1.25),
            # Up first: a finger beside the knob would pull the door open again on the way back.
            Step("Lift off the knob", lambda v: arc(v, 0, 0.074) + [0, 0, 0.12], grip=1, speed=0.15),
            Step("Back off", lambda v: arc(v, 0, 0.13) + [0, 0, 0.12], grip=1),
        ])

    def measure(self, m, d):
        hinge = d.joint("hinge")
        angle = abs(np.degrees(hinge.qpos[0]))
        speed = abs(np.degrees(hinge.qvel[0]))
        depth = 1000 * d.joint("plunger").qpos[0]
        return dict(angle=angle, angular_speed=speed, depth=depth,
                    shut=left(self, m, angle <= 1 and speed <= 1 and depth >= 1))

    def checks(self):
        return [("Door is past the catch", "angle", "<=", 1, "degrees"),
                ("Door stays shut on the catch with the hand clear", "shut", ">=", 1, "door")]
