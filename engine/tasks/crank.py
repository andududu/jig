"""A crank with a loaded shaft and a separate, optionally fixed, handle."""
from itertools import combinations

import mujoco
import numpy as np

from ._finish import left
from ._peak import peak
from .base import BLUE, CYL, DARK, FIRM, GREEN, GREY, NO_TWIST, ORANGE, Step, Task, box, fixed


class Crank(Task):
    name = "Wind the crank one full turn"
    about = "Keep hold of the orange handle all the way round. Stop at the green mark and lift clear."
    MOVES, THING = "stand", "crank"
    APART = (("stand", "crank"), ("crank", "handle"))
    FIELDS = [("radius", "Shaft to handle", 80, 63, 160, 1, "mm"),
              ("diameter", "Handle diameter", 18, 16, 32, 1, "mm"),
              ("drag", "Shaft resistance", 0.2, 0.02, 3, 0.01, "N m"),
              ("pin", "Handle pin resistance", 0.005, 0, 0.5, 0.005, "N m"),
              ("swivel", "Handle travel each way on pin", 450, 0, 720, 15, "degrees"),
              ("grip", "Handle friction", 0.8, 0.05, 1.5, 0.05, ""),
              ("most", "Side load limit on shaft", 30, 1, 150, 1, "N")]
    PRESETS = [("Fixed handle", dict(swivel=0)), ("Stiff shaft", dict(drag=2.17)),
               ("Long crank", dict(radius=160)), ("Stiff handle pin", dict(pin=0.5))]
    # First panel: recovered dips <0.008 mm clear, deliberate opening >28 mm.
    # Allow 0.1 mm for contact noise. A 1 mm opening would already be visible free play.
    GAP_READINGS, CLEARANCE = 3, 0.0001
    UNITS = dict(loaded_turn="degrees", loaded_slip="mm", loaded_ok="grip", bridged="readings",
                 separation="mm", angle="degrees", spin="degrees", radial="N", regrips="holds", holding="grip")

    def usual(self):
        return {"stand": np.array([0.45, 0, 0.078])}

    def build(self, w):
        r, a = self.s["radius"] / 1000, self.s["diameter"] / 2000
        stand = fixed(w, "stand", self.usual()["stand"])
        stand.add_geom(type=CYL, size=(r + 0.023, 0.006, 0), pos=(0, 0, -0.072), rgba=DARK)
        stand.add_geom(type=CYL, size=(0.019, 0.007, 0), pos=(0, 0, -0.059), rgba=GREY)
        for i in range(12):
            angle = i * np.pi / 6
            box(stand, (0.01, 0.005 if not i else 0.001, 0.0005),
                ((r + 0.009) * np.cos(angle), (r + 0.009) * np.sin(angle), -0.0655),
                GREY if i else GREEN, euler=(0, 0, angle))

        hinge = dict(axis=(0, 0, 1), **FIRM)
        arm = stand.add_body(name="crank")
        arm.add_joint(name="shaft", frictionloss=self.s["drag"], damping=0.004, **hinge)
        box(arm, (r / 2, 0.011, 0.006), (r / 2, 0, -0.046), BLUE, 0.09)
        for x in (0, r):
            arm.add_geom(type=CYL, size=(0.012, 0.007, 0), pos=(x, 0, -0.046), rgba=BLUE, mass=0.012)
        arm.add_geom(type=CYL, size=(0.007, 0.002, 0), pos=(0, 0, -0.037), rgba=GREY, mass=0.01)
        arm.add_geom(type=CYL, size=(0.004, 0.006, 0), pos=(r, 0, -0.033), rgba=GREY, mass=0.005)
        handle = arm.add_body(name="handle", pos=(r, 0, 0))
        travel = np.radians(self.s["swivel"])
        if travel:
            handle.add_joint(name="pin", limited=True, range=(-travel, travel), solref_limit=(0.004, 1),
                             frictionloss=self.s["pin"], damping=0.0005, armature=0.00001, **hinge)
        handle.add_geom(name="sleeve", type=CYL, size=(a, 0.027, 0), rgba=ORANGE, mass=0.04,
                        priority=2, condim=4, friction=(self.s["grip"], NO_TWIST, 0.0001),
                        solref=(0.004, 1), solimp=(0.95, 0.99, 0.001, 0.5, 2))
        box(handle, (0.45 * a, 0.0015, 0.0005), (0.45 * a, 0, 0.0275), GREY,
            mass=0, contype=0, conaffinity=0)
        self.previous = {}
        self.holds_taken = 0
        self.distance, self.loaded_distance = {}, {}
        self.gap = self.bridged = 0
        self.loaded_turn = self.loaded_slip = self.separation = 0.0
        self.pending = {}
        self.carried = self.slip = 0.0

    def steps(self):
        r = self.s["radius"] / 1000
        steps = [
            Step("Reach over the handle", lambda v: v.at("stand") + [r, 0, 0.12]),
            Step("Lower the fingers", lambda v: v.at("stand") + [r, 0, 0.006], speed=0.14, tol=0.002, wait=0.2),
            Step("Grip the handle", grip=1, wait=1, feel=True, settle=0.42),
        ]
        for i, a in enumerate(np.linspace(0, np.radians(364), 49)[1:]):
            offset = [r * np.cos(a), r * np.sin(a), 0.006]
            steps.append(Step(f"Wind to {np.degrees(a):.0f} degrees", lambda v, p=offset: v.at("stand") + p,
                              grip=1, speed=0.06 if not i else 0.115, tol=0.005, limit=0.25))
        return self.free_wrist(steps + [
            Step("Stop at the mark", grip=1, wait=0.35),
            Step("Release the handle", wait=0.5),
            Step("Lift clear", lambda v: v.at("stand") + [r, 0, 0.12]),
        ])

    def _grip(self, m, d, angle):
        # A single pushing jaw cannot earn a turn. Keep the same two opposing
        # fingers throughout. Choose the strongest contact on each pad.
        sleeve, handle = m.geom("sleeve").id, d.body("handle")
        pads = {}
        for i, (a, b, force) in enumerate(self.sim.contacts()):
            if sleeve not in (a, b) or force < 0.1:
                continue
            g = a if b == sleeve else b
            finger = m.geom_bodyid[g]
            if m.geom_priority[g] != 1 or (self.jaws[0] and m.body(finger).name not in self.jaws[0]):
                continue
            if finger not in pads or pads[finger][0] < force:
                c = d.contact[i]
                pads[finger] = force, c.pos, c.frame[:3] * (1 if a == sleeve else -1), g
        pairs = [(p, q) for p, q in combinations(sorted(pads), 2) if pads[p][2][:2] @ pads[q][2][:2] < -0.5]
        pair = tuple(self.previous)
        if not pairs:
            if not pair or self.gap >= self.GAP_READINGS:
                self.previous = {}
                return 0
            # Check actual surface separation, even if the contact force is zero.
            distance = max(mujoco.mj_geomDistance(m, d, self.previous[f][2], sleeve, 0.01, None) for f in pair)
            if distance > self.CLEARANCE:
                self.previous = {}
                return 0
            self.gap += 1
            self.opened = max(self.opened, distance)
        elif pair not in pairs:
            pair = pairs[0]
            self.previous = {}
            self.gap = 0
            self.begin = self.loaded_begin = angle
            self.holds_taken += 1
            self.pending = dict.fromkeys(pair, 0.0)
        elif self.gap:
            self.loaded_begin = angle
            self.bridged += self.gap
            self.separation = max(self.separation, self.opened * 1000)

        for f in pair:
            rot = d.xmat[f].reshape(3, 3).T
            origin = rot @ (handle.xpos - d.xpos[f])
            axes = rot @ handle.xmat.reshape(3, 3)
            if pairs:
                _, point, normal, geom = pads[f]
                local = handle.xmat.reshape(3, 3).T @ (point - handle.xpos)
                n = rot @ normal
            else:
                # Follow the last patch while unloaded. Only commit its travel
                # if these same fingers resume pressing within the time limit.
                _, _, geom, local, n = self.previous[f]
            if f in self.previous:
                old, basis = self.previous[f][:2]
                delta = origin - old + (axes - basis) @ local
                slide = 1000 * np.linalg.norm(delta - n * (n @ delta))
                self.pending[f] += slide
                if pairs:
                    self.distance[f] = self.distance.get(f, 0) + self.pending[f]
                    self.slip = max(self.slip, self.distance[f])
                    self.pending[f] = 0
                    if not self.gap:
                        self.loaded_distance[f] = self.loaded_distance.get(f, 0) + slide
                        self.loaded_slip = max(self.loaded_slip, self.loaded_distance[f])
            self.previous[f] = origin, axes, geom, local, n
        if not pairs:
            return 0
        self.gap = self.opened = 0
        self.loaded_turn = max(self.loaded_turn, angle - self.loaded_begin)
        self.carried = max(self.carried, self.loaded_turn, angle - self.begin)
        return 1

    def measure(self, m, d):
        shaft = d.joint("shaft")
        angle = np.degrees(shaft.qpos[0])
        holding = self._grip(m, d, angle)
        # Parent reaction at the shaft, in world axes. Summing jaw pressures
        # would include the squeeze even when the forces cancel.
        mujoco.mj_rnePostConstraint(m, d)
        force = d.cfrc_int[m.body("crank").id, 3:5]
        radial = abs(force @ d.body("crank").xmat.reshape(3, 3)[:2, 0])
        spin = np.degrees(d.joint("pin").qpos[0]) if self.s["swivel"] else 0

        def side():
            mujoco.mj_rnePostConstraint(m, d)
            return np.linalg.norm(d.cfrc_int[m.body("crank").id, 3:5])
        return dict(angle=angle, spin=spin, holding=holding, regrips=max(0, self.holds_taken - 1),
                    loaded_turn=self.loaded_turn, loaded_slip=self.loaded_slip, bridged=self.bridged,
                    loaded_ok=int(self.loaded_turn >= 360 and self.loaded_slip <= 5), separation=self.separation,
                    carried=self.carried, error=abs(angle - 360), speed=abs(np.degrees(shaft.qvel[0])),
                    clear=left(self, m, True), slip=self.slip, side=peak(self, side), radial=radial)

    def checks(self):
        return [("Turn in one continuous grip", "carried", ">=", 360, "degrees"),
                ("Back at the mark after one turn", "error", "<=", 8, "degrees off"),
                ("Shaft stopped", "speed", "<=", 2, "degrees/s"),
                ("Hand clear", "clear", ">=", 1, "release"),
                ("Sliding at either finger", "slip", "never >", 5, "mm"),
                ("Peak side load on shaft", "side", "never >", self.s["most"], "N")]
