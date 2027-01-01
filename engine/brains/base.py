"""What every brain shares: the readings it gets, the command it gives back, and the step-by-step kind.

Distances are metres. The table top is z = 0 and the arm stands at the origin, facing +x.
"""
from typing import NamedTuple

import numpy as np


class Now:
    """The readings at one moment.

    t       seconds since the attempt began
    hand    where the point between the fingers is, (x, y, z)
    seen    {name: (x, y, z)} for each object, as a position sensor with the chosen camera error reports it
    photo() a picture from a camera above the table, rows x columns x 3, 0 to 255. Drawn only when asked for.
    depth() distances from a depth camera from the sensor catalogue, if the robot carries one
    joints  the arm's joint angles in radians, from the base outwards
    fingers how far the gripper's drive has moved, in that gripper's own units. Compare it with itself only.
    touch   how many places the arm is touching an object at
    contacts  number of robot parts touching job objects; on a robot with two arms the finger parts, per hand
    yaw     the hand's measured turn in radians
    grip    how far shut the gripper measures, 0 open to 1 shut
    wrench  what a wrist force sensor from the catalogue reports, if the robot carries one: (fx, fy, fz) in newtons and
            (tx, ty, tz) in newton metres along the sensor's own axes, z out of the flange, zeroed at the start. Else None.
    kit     what the robot carries from the sensor catalogue: {"force": ..., "camera": ...}, each the product's numbers as the
            simulation uses them (rate, range, noise or resolution; picture size, nearest distance). Empty if nothing.
    """

    def __init__(self, t, hand, seen, eye=None, joints=(), fingers=0.0, touch=0, yaw=0.0, grip=0.0, joint_names=(), contacts=(0, 0), wrench=None, kit=None):
        self.t, self.hand, self.seen, self._eye, self.wrench, self.kit = t, hand, seen, eye, wrench, kit or {}
        self.joints, self.fingers, self.touch = joints, fingers, touch
        self.contacts = contacts
        self.yaw, self.grip, self.joint_names = yaw, grip, joint_names

    def photo(self, camera="top"):
        """camera: top, front, top_close, wrist, or carried for a camera from the sensor catalogue on the hand, which gives
        its own picture size and a new picture only as often as the product does."""
        return self._eye(camera)

    def depth(self):
        """Distances from a carried depth camera in metres along its view, rows x columns, 0 where it has no answer."""
        return self._eye.depth()

    def camera(self):
        """Where the carried camera is and how it sees: pos, rot (columns: right, up, back), focal (pixels, for colour and
        depth), rows, columns, fps. None if the robot carries none."""
        return self._eye.where() if self._eye is not None and self._eye.carried else None


class Move(NamedTuple):
    """What a brain answers. Only pos is required."""
    pos: tuple              # where the hand should go, (x, y, z) in metres
    yaw: float = 0.0        # its turn in radians
    grip: float = 0.0       # 0 open, 1 shut
    speed: float = 0.35     # top speed in m/s
    tilt: float = 0.0       # lean away from straight down, in radians
    hand: int = 0           # which hand moves, starting at zero


class NoAnswer(Exception):
    """The brain runs elsewhere and gave no answer in time. That says nothing about the job, so there is no result to save."""


class Brain:
    """Answer act(now) with a Move. Set done when finished; the attempt stops soon after, or at 40 s."""
    ORDER = 100                 # place in the list, lowest first
    name = about = ""
    key = None                  # the file name, unless the file holds several brains
    SWEEP = True                # scored when every brain is tried at once. False for one that needs something outside the engine
    GROUP = "Scripts"          # where the menu puts it: "Robot model", "Small network", "Language model", "Your own" or "Scripts"
    CARD = {}                   # what a model is: size, sees, trained_on, recordings, licence. Short plain text, only what is true
    JOBS = None                 # the jobs it knows, by key. None means any
    ALONE = False               # in a batch its runs go one after the other: it leans on a server that thinks about one thing at a time
    ONCE = False                # looks at the start and never again, so it can't know about anything that happens later
    PACE = 0                    # seconds of computing one run may take on this computer, when that is long. 0: not worth saying
    ASK = []                    # what the page asks for when this brain is picked: (key, label, the text it starts with)
    failure = ""                # set to a plain sentence if the brain could not do its part; the attempt then fails with it

    def __init__(self, task, usual, **told):
        self.task, self.usual, self.told = task, usual, told                # the job, where its objects usually are, the answers to ASK
        self.done, self.tries, self.log, self.belief = False, 1, [], {}     # log: (seconds, what it started doing)
                                                                            # belief: where it thinks things are, if it has a view
        self.handling = None    # which of those things it is going to at the moment, if it works step by step
        self.notes = []     # shown with the result: (title, some text), (title, a picture as rows x columns x 3)
                            # or (title, a table as a list of rows, the first row being the headings)

    @classmethod
    def ready(cls):
        return True

    def act(self, now):
        raise NotImplementedError


class View:
    """What a step-by-step brain believes while it works out where to go."""

    def __init__(self, places, tcp, live):
        self.places, self.tcp, self.live = places, tcp, live
        self.asked = []     # the things whose place was asked for, in order

    def at(self, name):
        self.asked.append(name)
        return self.places[name].copy()

    def carry(self, name):
        """How far the held object sits from the middle of the fingers, if the brain can see it."""
        if not self.live:
            return np.zeros(3)
        gap = self.places[name] - self.tcp
        return gap if np.linalg.norm(gap) < 0.08 else np.zeros(3)


class Step:
    def __init__(self, name, to=None, grip=0.0, speed=0.35, wait=0.0, tol=0.006, yaw=0.0, ok=None, limit=4.0, tilt=0.0, hand=0, feel=False, settle=0.16):
        self.hand, self.feel, self.settle = hand, feel, settle
        self.name, self.to, self.grip, self.speed = name, to, grip, speed
        self.wait, self.tol, self.yaw, self.ok, self.limit, self.tilt = wait, tol, yaw, ok, limit, tilt


class Scripted(Brain):
    """Carries out the job's own list of steps. The kinds differ in where they think things are."""
    TRIES = 3
    LIVE = False        # keeps checking, and starts over if a step went wrong

    def __init__(self, task, usual, **told):
        super().__init__(task, usual, **told)
        self.steps = task.steps()
        self.targets = {}
        self.i, self.since, self.arrived, self.first, self.hold = 0, 0.0, None, None, None

    def places(self, now):
        raise NotImplementedError

    def aim(self, step, view):
        """Where this step goes. The first thing whose place it asks for is the thing the brain is handling now."""
        del view.asked[:]
        self.hold = np.asarray(step.to(view), float)
        if view.asked:
            self.handling = view.asked[0]

    def act(self, now):
        t, tcp = now.t, now.hand
        if self.first is None:
            self.first = {k: v.copy() for k, v in now.seen.items()}
            self.hold = None if self.steps[0].hand else tcp.copy()
            self.log.append((0.0, self.steps[0].name))
        self.belief = self.places(now)
        view = View(self.belief, tcp, self.LIVE)
        step = self.steps[self.i]
        if step.to is not None:
            self.aim(step, view)
        near = step.to is None or np.linalg.norm(tcp - self.hold) < step.tol
        if self.LIVE and step.feel:
            if now.contacts[step.hand] < 2:
                self.arrived = None
            elif self.arrived is None:
                self.arrived = t
            ready = t - self.since >= 1 or (self.arrived is not None and t - self.arrived >= step.settle)
        else:
            if self.arrived is None and (near or t - self.since > step.limit):
                self.arrived = t
            ready = self.arrived is not None and t - self.arrived >= step.wait
        if ready and not self.done:
            missed = self.LIVE and step.ok is not None and not step.ok(view)
            if missed and self.tries < self.TRIES:
                self.tries += 1
                self.i = 0
                self.log.append((t, f"Missed. Try {self.tries}"))
            elif self.i + 1 < len(self.steps):
                self.i += 1
            else:
                self.done = True
            self.since, self.arrived = t, None
            if not self.done:
                self.log.append((t, self.steps[self.i].name))
        self.targets[step.hand] = self.hold
        step = self.steps[self.i]
        self.hold = self.targets.get(step.hand)
        if self.hold is None and step.to is None:  # grip in place before the first reach
            return Move(tcp, step.yaw, step.grip, 0, step.tilt, step.hand)
        if self.hold is None:
            self.aim(step, view)
        return Move(self.hold, step.yaw, step.grip, step.speed, step.tilt, step.hand)
