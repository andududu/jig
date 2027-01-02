import re

import numpy as np

from .. import props
from ._finish import left
from ._peak import peak
from .base import DARK, FIRM, GREY, SLIDE, WOOD, Step, Task, box, fixed

PRODUCT = "handle_ganter_528"     # everything about it is read from its file
USE = props.product(PRODUCT)["use"]
FRONT, HEIGHT = 0.0, 0.090      # the middle of the front board, 16 mm thick, and how high the handle sits on it. At 80 mm the Panda's hand pressed on the top of the cabinet with 72 to 104 N (31 December 2026)
MOST = 30       # N, on the cabinet and the front together. Our own choice: a short brush of a small arm's jaw is 26 N, the Panda's hand on the cabinet's edge was 72 to 104
RUNNERS = 150   # mm, how far they let the drawer out
ASIDE, INSIDE, ABOVE_FOOT = 0.012, 0.012, 0.040     # m: how far beside the handle counts as beside it; lower than this over its middle the fingers are around the bar already; at this height they clear its foot
# m. The SO-101's moving jaw opens towards the drawer's front and knocked on it with 32 to 38 N. With up to 6 mm more room it still did, from 8 mm on not at all (20 starts each).
ROOM = dict(so101=0.010)
OWN = ("drawer", "slider", "handle", "pull", "world")
# What a visitor calls the part of the robot that pressed. The first that fits its name in the model counts.
PARTS = ((r"thumb|_th_|link_1_\d", "thumb"), (r"index|_ff_|link_2_\d", "index finger"), (r"middle|_mf_|link_3_\d", "middle finger"), (r"(?<![a-z])ring|_rf_|link_4_\d", "ring finger"),
         (r"little|pinky|link_5_\d", "little finger"), (r"finger|jaw|follower|coupler|driver|pad|tip", "gripper's finger"), (r"hand|palm|grip|_g_", "hand"))


def part(name):
    return next((said for find, said in PARTS if re.search(find, name.lower())), "arm")


class Drawer(Task):
    VIEW = dict(lookat=(0.32, 0, 0.33), distance=1.32, azimuth=67, elevation=-22)
    ORDER = 40
    name, about = "Open the drawer", "Pull on the handle. The runners stop at 150 mm. The robot may press on the cabinet and the drawer's front with 30 N at most, a limit we chose."
    FIELDS = [("open", "Open it by", 120, 40, 160, 10, "mm"), ("drag", "Drag with the drawer empty", 4, 0, 40, 1, "N"),
              ("load", "Weight inside", 500, 0, 5000, 100, "g")]
    PRESETS = [("Stiff and full", dict(drag=40, load=5000)), ("Heavy load", dict(load=5000))]
    PRODUCTS = (PRODUCT,)
    MOVES, THING = "drawer", "drawer"
    APART = (("drawer", "slider"), ("drawer", "handle"))

    def usual(self):
        # Leave room behind the cabinet for an arm on the far side of the table.
        x = self.spots.get("drawer_x", 0.62)
        return {"drawer": np.array([x, 0.0, 0.0]), "handle": np.array([x + FRONT - 0.008 + USE["grip"][0], 0.0, HEIGHT]),
                "slider": np.array([x, 0.0, 0.0])}

    def build(self, w):
        c = fixed(w, "drawer", self.usual()["drawer"])
        for size, pos in (((0.11, 0.006, 0.055), (0.11, 0.126, 0.055)), ((0.11, 0.006, 0.055), (0.11, -0.126, 0.055)),
                          ((0.11, 0.132, 0.005), (0.11, 0, 0.115)), ((0.005, 0.132, 0.055), (0.225, 0, 0.055))):
            box(c, size, pos, WOOD)
        s = c.add_body(name="slider", pos=(0, 0, 0))
        # The load presses on the runners. We chose a sliding friction coefficient of 0.45.
        load = self.s["load"] / 1000
        s.add_joint(type=SLIDE, name="slider", axis=(-1, 0, 0), range=(0, RUNNERS / 1000), limited=True, solref_limit=(0.004, 1),
                    frictionloss=self.s["drag"] + 0.45 * 9.81 * load, damping=5, **FIRM)
        box(s, (0.008, 0.116, 0.048), (0, 0, 0.055), GREY, 0.5)
        box(s, (0.10, 0.11, 0.004), (0.10, 0, 0.012), GREY, 0.3)
        if load:
            h = 0.006 * load
            box(s, (0.075, 0.085, h), (0.1, 0, 0.016 + h), DARK, load)
        # The real handle is screwed to the front and doesn't give. `handle` is the middle of its bar, where a hand takes it.
        handle = s.add_body(name="handle", pos=(FRONT - 0.008 + USE["grip"][0], 0, HEIGHT))
        props.fit(self.spec, handle.add_body(name="pull", pos=(-USE["grip"][0], 0, 0)), PRODUCT)

    def steps(self):
        goal = min(self.s["open"], RUNNERS) / 1000
        turn, offset = self.spots.get("hook", (np.pi / 2, (0, 0, 0)))
        # There is only so much room between the bar and the drawer: open just far enough to pass the bar, with 8 mm on each side.
        width = self.opening[0] if self.opening else 0
        part = max(0.45, 1 - (2 * USE["grip_half_size"][0] + 0.016) / width) if width else 0.45
        self.pulled, self.last, self.more = None, None, 0.0
        back = ROOM.get(self.body, self.spots.get("drawer_free", 0.0))      # m: how far towards the robot the hand goes as it lets go

        def holding(v):
            return np.linalg.norm(v.at("handle") - v.tcp) < 0.04

        def out(v):
            if self.pulled is None:
                self.pulled = v.at("handle") - [goal + 0.012, 0, 0] + offset
            if v.live:
                # Watch the drawer front as the hand finishes its pull.
                opened = v.at("drawer")[0] - v.at("slider")[0]
                if opened < goal and holding(v):
                    # A weak arm can come to a stop before that: then aim a little farther with every look, until it moves again
                    # (the Koch stood still with the drawer 117 mm open, 1 January 2027).
                    still = self.last is not None and abs(v.tcp[0] - self.last) < 0.0001
                    self.more = min(self.more + 0.001, 0.020) if still else 0.0
                    self.pulled[0] = min(self.pulled[0], v.tcp[0] - 0.008 - self.more)
                self.last = v.tcp[0]
            return self.pulled

        def reach(v, z):
            self.pulled = self.last = self.freed = None
            return v.at("handle") + [0, 0, z] + offset

        def down(v):
            # A knock during the way down moves the handle aside. Go no lower until the hand is over it again: it would land on the
            # handle's foot and stick 19 mm too high (31 December 2026). Once the fingers are around the bar they can slide along it.
            to = reach(v, 0.0)
            if v.live and abs(to[1] - v.tcp[1]) > ASIDE and v.tcp[2] - to[2] > INSIDE:
                to[2] += ABOVE_FOOT
            return to

        def free(v):
            if self.freed is None:
                self.freed = v.tcp - [back, 0, 0]
            return self.freed
        self.freed = None
        return [
            Step("Reach over the handle", lambda v: reach(v, 0.12), grip=part, yaw=turn),
            Step("Go down around it", down, grip=part, yaw=turn, speed=0.2, tol=0.005),
            Step("Close the gripper", grip=1, yaw=turn, wait=0.6),
            Step("Pull", out, grip=1, yaw=turn, speed=0.15, wait=0.3, limit=1.7, ok=holding),
            Step("Let go", free if back else None, grip=part, yaw=turn, wait=0.4),
            Step("Back away", lambda v: np.array([*v.tcp[:2], 0.22]), grip=part, yaw=turn, tol=0.03),
        ]

    def measure(self, m, d):
        travel = d.joint("slider").qpos[0] * 1000
        if not hasattr(self, "_body"):
            self._body, self.hardest = [m.body(m.geom_bodyid[g]).name for g in range(m.ngeom)], (0.0, {})
            self.farthest = 0.0
        self.farthest, self.ended = max(self.farthest, travel), travel
        return dict(open=travel, speed=abs(d.joint("slider").qvel[0]) * 1000, press=peak(self, self._presses),
                    pulled=left(self, m, travel >= self.s["open"]))

    def _presses(self):
        by = {}         # (part of the robot, cabinet or front): newtons. The handle is there to be pulled and doesn't count
        for a, b, n in self.sim.contacts():
            a, b = self._body[a], self._body[b]
            thing, mine = (a, b) if a in OWN else (b, a)
            if thing in ("drawer", "slider") and mine not in OWN:
                key = part(mine), "cabinet" if thing == "drawer" else "front"
                by[key] = by.get(key, 0.0) + float(n)
        press = sum(by.values())
        if press > self.hardest[0]:
            self.hardest = press, by
        return press

    def checks(self):
        return [("Drawer is open far enough", "open", ">=", self.s["open"], "mm"),
                ("Drawer speed at the end", "speed", "<=", 5, "mm/s"),
                ("Drawer stays open with the hand clear", "pulled", ">=", 1, "drawer"),
                ("Force on the cabinet and the drawer's front", "press", "never >", MOST, "N")]

    def failure_detail(self):
        """How far the drawer did come, when it isn't far enough: "closed on nothing" alone hid that it was open 111 of 120 mm (the G1, 31 December 2026)."""
        far, end, asked = round(getattr(self, "farthest", 0)), round(getattr(self, "ended", 0)), self.s["open"]
        if far < 3 or self.ended >= asked:
            return ""
        return f"The drawer was {end} mm open at the end, {asked:g} asked." if far - end < 3 else f"The drawer came out {far} mm at most and was {end} mm open at the end, {asked:g} asked."

    def words(self, check):
        """The failed press in a sentence: which part of the robot, on what, how hard. And a drawer that came out all the way, when more was asked than its runners have."""
        if check["key"] in ("open", "pulled") and self.s["open"] > RUNNERS and getattr(self, "ended", 0) > RUNNERS - 1:
            return f"The drawer opened as far as it goes, {RUNNERS} mm. {self.s['open']:g} were asked."
        if check["key"] != "press":
            return None
        press, by = self.hardest
        who, on = ({k[i]: sum(n for q, n in by.items() if q[i] == k[i]) for k in by} for i in (0, 1))
        first = max(who, key=who.get)
        where = " and the ".join(k for k in ("cabinet", "front") if on.get(k, 0) > 0.05 * press)
        n = f"{check['got']:.0f}" if round(check["got"]) > check["limit"] else f"{check['got']:g}"       # 30.02 stays 30.02
        said = f"The {first} pressed on the {where} with {n} N, {check['limit']:g} allowed."
        return said if who[first] > 0.95 * press else f"The robot{said[len(first) + 4:-1]}, hardest with the {first}."
