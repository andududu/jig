"""One attempt: a body, a brain, a job and its settings in; a recording and a verdict out."""
import base64
import json
import os
import re
import subprocess
import time
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import mujoco
import numpy as np

from . import motors, scans, sensors, uses
from .arm_state import Hand
from .bodies import ARMS, AWAY, BODIES, GET, GRIPPERS, HANDS, Arm, add_body, grip_force, pairs, spots, standing_clear
from .brains import BRAINS, KINDS, Move, Now, make, told
from .eyes import CARRIED, LOOKS_AT, Eye, add_cameras, moved, png
from .props import NO_TWIST
from .sims import SIMS, make as simulator
from .sims.push import Push, refused
from .tasks import COMMON, SITUATIONS, TASKS
from .tasks.base import believing

# At 2 ms a firmly held part crept up to 5 mm in the Panda's fingers. The creep halves with the step, so
# it came from the simulator. At 0.5 ms it is about 1 mm or less on all five arms.
REFUSED = "not_possible", "gave_up"     # causes of a run that never did the job at all: the task can't be done with this body, or the brain stopped. No line of a job file makes that a pass.
ASIDE = "pressed", "knocked", "at_knock", "push", "older_collisions", "box_as_mesh", "ghost_contact", "waited", "still_moving", "final_positions_mm"      # what a result says beside its verdict, where it applies
DT, TICK, FPS, LONGEST = 0.0005, 0.02, 25, 40.0


LEANS, TIPPED = 8, 45     # degrees. A part that stood upright and that no hand holds: from here it is tipping, from here it has tipped over
SLIDE = 5       # mm. A pass is clean if nothing was dropped, it took one try, and the thing slid no further than this in the hand


def fields(task):
    return list(TASKS[task].FIELDS) + COMMON


_record = json.loads((Path(__file__).parent / "never.json").read_text())
NEVER, SOLID = _record["pairs"], _record["solid"]      # {robot: tasks it passed from none of 20 starts}, and from at least 19 of them


def lacks(body):
    """The tasks a robot has no pose for yet (its row says posed=True if only a pose somebody looked at will do), and the ones made for other robots only."""
    row = BODIES[body]
    return [t for t in TASKS if TASKS[t].refuses(body)
            or row.get("posed") and t not in row["stance"] and not os.environ.get("ENGINE_DRAFTS")]


def none_of_20(body):
    """The jobs a robot is offered and passed from 0 of 20 starts with Script, live tracking (never.json, some). The menu says just that, "0 of 20 passed": another script may have
    passed, which is why these aren't in the list of pairs that never did (pairs). A real product brings its count into some, so its line comes by itself."""
    none = {t for rows in _record.get("some", {}).values() for t, passed in rows.get(body, {}).items() if not passed}
    return sorted(t for t in none if t in TASKS and t not in lacks(body) and BODIES[body].get("hands", 1) >= TASKS[t].HANDS)


def catalog():
    from . import presets, props       # presets reads check_job, which reads this file
    row = lambda f: dict(zip(("key", "label", "default", "low", "high", "step", "unit"), f))
    # arm and gripper, in words, where a body is a pair of the two; pairs: per arm the bodies to choose a gripper from, the usual one first
    return dict(grippers=GRIPPERS, slide=SLIDE, away=AWAY, bodies={k: dict(name=v["name"], about=v["about"], hands=v.get("hands", 1), force=grip_force(k), lacks=lacks(k), never=NEVER.get(k, []), none=none_of_20(k),
                                                               **(dict(arm=ARMS[v["arm"]], gripper=HANDS[v["gripper"]]) if "arm" in v else {})) for k, v in BODIES.items()},
                pairs={ARMS[arm]: keys for arm, keys in pairs().items()},
                brains={k: dict(v, **uses.takes(k)) for k, v in BRAINS.items()}, sims=SIMS, named=presets.catalog(),       # positions: is it told where things are; cameras: the ones it looks through
                # sensors: the products a robot can carry (run setting "sensors": [keys]); fits: per body the ones it can, in MuJoCo
                sensors=dict(products=sensors.describe(), fits={k: [p for p in sensors.CATALOGUE if not sensors.problem(k, "mujoco", [p], BODIES)] for k in BODIES}),
                tasks={k: dict(name=t.name, about=t.about, hands=t.HANDS, hold=t.HOLD, own=[dict(row(f), **({"note": t.NOTES[f[0]]} if f[0] in getattr(t, "NOTES", ()) else {}), **({"choice": t.CHOICES[f[0]]} if f[0] in t.CHOICES else {}), **({"more": True} if t.SHOWN and f[0] not in t.SHOWN else {})) for f in t.FIELDS], common=[row(f) for f in COMMON],
                               presets=[dict(name=n, settings=v) for n, v in SITUATIONS + t.PRESETS],
                               **(dict(start=t.START) if t.START else {}),
                               **(dict(model_limit=t.MODEL_LIMIT) if getattr(t, "MODEL_LIMIT", "") else {}),
                               **(dict(products=[props.card(p) for p in t.PRODUCTS]) if t.PRODUCTS else {}), **(dict(why_not=no) if (no := {b: t.refuses(b) for b in BODIES if t.refuses(b)}) else {}), **(dict(held=True) if t.HELD else {}))
                       for k, t in TASKS.items()})


def clean(config):
    """Accept only listed choices and numbers inside their limits."""
    for key, options in (("body", BODIES), ("brain", BRAINS), ("task", TASKS)):
        if key == "body" and config.get(key) in AWAY:
            raise ValueError(f"The {AWAY[config[key]]}'s model isn't downloaded. Run {GET}, then start Jig again.")
        if config.get(key) not in options:
            raise ValueError(f"unknown {key}")
    if config["task"] in lacks(config["body"]):
        raise ValueError(f"The {BODIES[config['body']]['name']}: {why[0].lower() + why[1:]}. Pick another robot." if (why := TASKS[config["task"]].refuses(config["body"])) else f"The {BODIES[config['body']]['name']} can't do this task yet. Pick another robot.")
    given, settings = config.get("settings") or {}, {}
    scan = config.get("scan")           # a scanned shape in place of the block (engine/scans.py): its key. Width, depth and height are then the scan's
    if scan is not None:
        given = scans.fitted(scan, config["task"], given, config.get("sim", "mujoco"), {f[0]: (f[3], f[4]) for f in TASKS[config["task"]].FIELDS})
    take = config.get("take")           # where the hand takes a scan: "shape", the grip found on the shape itself (the usual), or "box", where it would take the box around it
    if take is not None and (scan is None or take not in ("shape", "box")):
        raise ValueError("take is shape or box, and only a scanned shape has it.")
    has = {f[0]: f[1] for f in fields(config["task"])}
    if odd := [k for k in given if k not in has]:       # a mistyped name would otherwise run with the usual value and say nothing
        raise ValueError(f"This task has no setting called {odd[0]}. It has: " + ", ".join(f"{k} ({label.lower()})" for k, label in has.items()) + ".")
    for key, label, default, low, high, step, unit in fields(config["task"]):
        value = given.get(key, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            raise ValueError(f"{label} must be between {low} and {high} {unit}".strip())
        if key in ("look", "knock_push") and value not in (0, 1):
            raise ValueError(f"Choose 0 or 1 for {key}")
        settings[key] = round(value, 4)
    believed, own = {}, {f[0]: f for f in TASKS[config["task"]].FIELDS}
    for key, value in (config.get("believed") or {}).items():       # numbers the brain has in mind, where they differ from the real ones
        if key not in own:
            raise ValueError(f"A brain can't believe something else about {key}. For this task it can about: " + ", ".join(f"{k} ({f[1].lower()})" for k, f in own.items()) + ".")
        _, label, _, low, high, _, unit = own[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            raise ValueError(f"{label}, as the brain believes it, must be between {low} and {high} {unit}".strip())
        if round(value, 4) != settings[key]:
            believed[key] = round(value, 4)
    misplaced = moved(config.get("misplaced"))
    thing = config.get("object")        # what the part is called, for people to read. Its size, weight and friction are settings like any other
    if thing is not None and (not isinstance(thing, str) or not 0 < len(thing.strip()) <= 40 or not thing.isprintable()):
        raise ValueError("An object's name has 1 to 40 letters, on one line.")
    seed = config.get("seed", 0)
    if type(seed) is not int or not 0 <= seed < 10 ** 6:
        raise ValueError("seed must be a whole number")
    extra = told(config["brain"], config.get("told"))       # what this brain asked for on the page, if anything
    sim = config.get("sim", "mujoco")
    if sim not in SIMS:
        raise ValueError("unknown simulator")
    arms = SIMS[sim].get("arms")
    if arms and config["body"] not in arms:
        raise ValueError(f"{SIMS[sim]['name']} can only run the {', '.join(BODIES[a]['name'] for a in arms)} so far. Pick that arm, or MuJoCo.")
    jobs = SIMS[sim].get("jobs")
    if jobs and config["task"] not in jobs:
        raise ValueError(f"{SIMS[sim]['name']} cannot run this job yet. Pick another job, or MuJoCo.")
    if settings["knock"] and settings["knock_push"] and (why := refused(config["task"], sim)):       # only a loose part can be pushed
        raise ValueError(why)
    if "motors" in config and (issue := motors.problem(config["body"], sim, config["motors"])):
        raise ValueError(issue)
    carries = config.get("sensors") or []
    if carries and (issue := sensors.problem(config["body"], sim, carries, BODIES)):
        raise ValueError(issue)
    force = config.get("force")
    if force is not None and TASKS[config["task"]].HELD:
        raise ValueError("The grip force changes nothing in this task: the tool is fixed to the hand. Leave it out")
    if force is not None:
        known = grip_force(config["body"]) or {}
        if "low" not in known:
            raise ValueError(f"The grip force of the {BODIES[config['body']]['name']} can't be changed" + (f" ({known['source']})." if known else ": none is set for this hand."))
        if isinstance(force, bool) or not isinstance(force, (int, float)) or not known["low"] <= force <= known["high"]:
            raise ValueError(f"The grip force must be between {known['low']} and {known['high']} N ({known['source']})")
        force = None if force == known["now"] else round(force, 1)
    training = config.get("training")        # which of several trainings of the same model; without it, the one the page uses
    if training is not None and not hasattr(KINDS[config["brain"]], "TRAININGS"):
        raise ValueError(f"{BRAINS[config['brain']]['name']} has no trainings to choose from. Leave out the training line, or pick a robot model.")
    if training is not None and (not isinstance(training, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,60}", training)):
        raise ValueError("A training's name has 1 to 60 letters, digits, dots or dashes, like wide44-4975.")
    # A MuJoCo run with the usual grip is described exactly as before; any other simulator or force is named.
    return dict(body=config["body"], brain=config["brain"], task=config["task"], settings=settings, seed=seed,
                **(dict(object=thing.strip()) if thing else {}), **(dict(scan=scan) if scan else {}), **(dict(take="box") if take == "box" else {}), **(dict(motors=config["motors"]) if "motors" in config else {}), **(dict(sensors=sorted(carries)) if carries else {}), **(dict(training=training) if training else {}),
                **(dict(believed=believed) if believed else {}), **(dict(misplaced=misplaced) if misplaced else {}), **(dict(told=extra) if extra else {}), **({} if sim == "mujoco" else dict(sim=sim)), **(dict(force=force) if force else {}))


def build(config, dress=None, dt=DT, solid=False):
    """dress, if given, may add lights and a backdrop to the scene before it is compiled (used for filming)."""
    task = TASKS[config["task"]](config["settings"])
    s = mujoco.MjSpec()
    s.option.timestep, s.option.integrator = dt, mujoco.mjtIntegrator.mjINT_IMPLICITFAST
    s.option.cone, s.option.impratio = mujoco.mjtCone.mjCONE_ELLIPTIC, 10
    s.compiler.degree = False
    s.worldbody.add_geom(name="table", type=mujoco.mjtGeom.mjGEOM_BOX, size=(0.55, 0.6, 0.02), pos=(0.4, 0, -0.02),
                         rgba=(0.93, 0.94, 0.95, 1), friction=(0.8, NO_TWIST, 0.001))
    s.worldbody.add_body(name="looks_at", pos=LOOKS_AT)
    add_cameras(s.worldbody)
    for k in config.get("sensors", ()):     # room for a carried camera's picture, which is larger than the others
        jig = sensors.CATALOGUE[k]["jig"]
        if "columns" in jig:
            s.visual.global_.offwidth, s.visual.global_.offheight = max(640, jig["columns"]), max(480, jig["rows"])
    info = add_body(s, config["body"], config["task"], config.get("force"), config["settings"] | config.get("believed", {}), config.get("sensors", ()))      # how to stand is the brain's idea too
    task.body = config["body"]
    task.tip = info["tip"]
    if task.UPRIGHT:
        info["upright"] = task.UPRIGHT      # the first hand's; Arm (bodies.py) stands it that way
    row = BODIES[config["body"]]
    task.opening, task.hand_name = row.get("hand", row).get("opening"), row["name"]      # so a job can tell whether a part fits this hand
    task.jaws = (info.get("fingers", ()), info.get("other", {}).get("fingers", ()))     # each hand's finger bodies
    task.spots = spots(config["body"], config["task"])           # where this body wants a job laid out
    task.spec = s       # for a job that needs more than bodies: a clamp between a hand and a tool
    task.scan, task.take = config.get("scan"), config.get("take", "shape")
    task.build(s.worldbody)
    if solid:
        _as_meshes(s)
    for a, b in task.APART:
        s.add_exclude(bodyname1=a, bodyname2=b)
    _hold_still(s, leave=getattr(task, "LEAVE", ()))        # a job may name shapes the guard leaves alone
    if dress:
        dress(s)
    model = s.compile()
    if config.get("motors") == "maker":
        motors.apply(model, config["body"])
    return task, model, info


def _as_meshes(s):
    """Let the job's loose boxes meet everything but the robot as meshes with the same eight corners, so that MuJoCo's
    box-against-box contact is not used there. For a run that contact has spoilt (see Ghosts). The fingers go on meeting the
    box itself: against a mesh they hold it worse (sorting on the xArm 7 and the KUKA lost every block that way)."""
    to_box, to_mesh, n = 1 << 20, 1 << 21, 0
    free = lambda b: any(j.type == mujoco.mjtJoint.mjJNT_FREE for j in b.joints)
    for body in list(s.bodies):
        robot = body.name.startswith("r_")
        for g in list(body.geoms):
            if not (g.contype or g.conaffinity):
                continue
            if robot:
                g.conaffinity |= to_box
            elif free(body) and g.type == mujoco.mjtGeom.mjGEOM_BOX:
                x, y, z = g.size
                mesh, n = s.add_mesh(name=f"box_as_mesh_{n}"), n + 1
                mesh.uservert = [v for a in (-x, x) for b in (-y, y) for c in (-z, z) for v in (a, b, c)]
                body.add_geom(type=mujoco.mjtGeom.mjGEOM_MESH, meshname=mesh.name, pos=g.pos, quat=g.quat, mass=0, group=4, contype=to_mesh, conaffinity=to_mesh,
                              friction=g.friction, condim=g.condim, priority=g.priority, solref=g.solref, solimp=g.solimp, margin=g.margin, gap=g.gap)
                g.contype, g.conaffinity = to_box, 0
            else:
                g.conaffinity |= to_mesh


def _hold_still(s, damping=1500, leave=()):
    """Stop a held part drifting along the fingers while the arm moves.

    MuJoCo lets two touching things slide past each other a little, even when the grip is far stronger than needed.
    How much goes with one over the contact's damping: at the usual 505 a held block drifted about 1 mm per lift, at 1500 0.3 mm.
    Only the sideways part of finger-on-object contacts gets the higher value. Pressing, knocks and everything else stay as they were.
    """
    solid = lambda g: g.contype or g.conaffinity
    pads = [g for g in s.geoms if g.priority == 1 and solid(g)]
    things = [g for g in s.geoms if g.priority >= 2 and solid(g) and g.name not in leave]
    for i, g in enumerate(pads + things):
        g.name = g.name or f"touch_{i}"
    for a in pads:
        for b in things:
            f = b.friction
            s.add_pair(geomname1=a.name, geomname2=b.name, condim=max(b.condim, 3), friction=(f[0], f[0], f[1], f[2], f[2]),
                       solref=b.solref, solreffriction=(-1, -damping), solimp=b.solimp)


def _place(m, d, name, offset):
    b = m.body(name)
    if m.body_mocapid[b.id] >= 0:
        d.mocap_pos[m.body_mocapid[b.id]] += offset
    else:
        d.joint(name).qpos[:3] += offset


def put_in_place(m, d, task, s, more=0.0, seed=0):
    """The start: the job's place moved by shift, and by `more` mm, what the hand takes moved by taken, and what a job lays down a little off its spot."""
    _place(m, d, task.MOVES, np.array([0, (s["shift"] + more) / 1000, 0]))
    for name, (x, y) in task.scatter(seed).items():
        _place(m, d, name, np.array([x, y, 0]))
    if s.get("taken"):
        for b in range(1, m.nbody):
            name = m.body(b).name
            if name in task.TAKES or name.rstrip("0123456789") in task.TAKES:
                _place(m, d, name, np.array([0, s["taken"] / 1000, 0]))


def stands(m, d, info, task):
    """The arm at its start. A job that drives the arm its own way takes it over here (takes_over)."""
    arm = standing_clear(m, d, info, (0.42, 0.0, 0.28))
    return task.takes_over(arm) if hasattr(task, "takes_over") else arm


def scene(config):
    """The chosen robot and task before anything moves, in the form of a run with a single frame."""
    config = clean(config)
    task, m, info = build(config)
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    put_in_place(m, d, task, config["settings"], seed=config["seed"])
    stands(m, d, info, task)
    mujoco.mj_kinematics(m, d)
    return dict(config=config, steps=[], seconds=0, fps=FPS, frames=1, geoms=geoms(m, config["body"]),
                poses=base64.b64encode(np.hstack([d.xpos, d.xquat]).astype(np.float32).tobytes()).decode())


class BlewUp(RuntimeError):
    """The simulator's numbers ran away, so this run says nothing about the robot."""


class Rest:
    """When a run is read: once everything of the job has come to rest, as a person would look at it. Until 30 December 2026
    it was read 0.8 s after the brain was done, and a tall box that stood where it should and still swayed failed by its speed.

    At rest: no point of any part that can move, loose or hinged, went faster than 10 mm/s (the limit the tray and the stack
    have for their blocks) in the time the checks are read over. It holds for every run, also for one that would pass at
    once: a part that stands for a moment and then falls has not been put down. What still moves after WAIT is read as it is.
    A ball that turns about its own middle goes nowhere, so of a ball only the way counts (a poured bead never stops turning).
    Read two ways: how far each part got since the last reading, and how fast a loose one goes at this moment. A block that
    rattles gets nowhere from reading to reading and is still fast in between (three tall blocks on the KUKA, found)."""
    SPEED, WAIT = 0.010, 6.0      # s. Of 126 runs that waited and came to rest within 8 s, 125 had by then (counted 30 December 2026)

    def __init__(self, m, d):
        self.d, self.usual, self.moved, self.was, self.waiting = d, None, 0.0, None, False
        self.parts = [b for b in range(1, m.nbody) if not (m.body(b).name or "").startswith("r_") and m.body_weldid[b]]
        loose = [j for j in range(m.njnt) if m.jnt_type[j] == mujoco.mjtJoint.mjJNT_FREE and int(m.jnt_bodyid[j]) in self.parts]
        self.go = np.array([m.jnt_dofadr[j] + np.arange(3) for j in loose], int).reshape(-1, 3)
        ball = int(mujoco.mjtGeom.mjGEOM_SPHERE)
        self.far = np.array([max((np.linalg.norm(m.geom_pos[g]) + m.geom_rbound[g] * (m.geom_type[g] != ball) for g in range(m.ngeom) if m.geom_bodyid[g] == b), default=0.0) for b in self.parts])

    def look(self, t):
        """Every tick from the moment the brain is done."""
        if not self.parts:
            return
        at, turn = self.d.xpos[self.parts].copy(), self.d.xmat[self.parts].reshape(-1, 3, 3).copy()
        if self.was is not None:
            way = np.linalg.norm(at - self.was[0], axis=1) + np.linalg.norm(turn - self.was[1], axis=(1, 2)) / np.sqrt(2) * self.far
            if way.max() > self.SPEED * TICK or np.linalg.norm(self.d.qvel[self.go], axis=1).max(initial=0.0) > self.SPEED:
                self.moved = t
        self.was = at, turn

    def over(self, t, hold):
        """At the usual end or later: has it been at rest for long enough, or has it had its time?"""
        # The checks read from t - hold on, that reading included, so the last movement has to lie before it.
        return self.moved < t - hold - TICK / 2 or t >= min(self.usual + self.WAIT, LONGEST)


class Ghost(RuntimeError):
    """MuJoCo reported two parts deep inside each other, which they never were, and threw them apart."""
    boxes = True        # a box against a box; otherwise some other two shapes


class Ghosts:
    """Watches for a fault in MuJoCo 3.8.1's contact of a box against a box: for a step or two a box that stands in the tray is
    reported 50 to 120 mm deep in it and pushed out with over 1,000 N (found 30 December 2026 on a visitor's box: it stood,
    then flew 754 mm. Of 80 starts with tall boxes 36 passed, and all 80 with the same boxes given as meshes).

    A round part can be thrown too, by another fault: a cylinder 25 mm wide and 220 mm tall stood in the tray, was reported 97 mm
    deep in it and left at 15 m/s. MuJoCo's older collision routine doesn't do that, so there the run is done again with it. Both
    faults are gone in MuJoCo 3.12.0.

    What counts as a ghost: two parts, neither of them the robot's, reported 10 mm or more deeper inside each other than one
    step (half a millisecond) before. No real contact gets there: the two would have to close at 20 m/s. Counted on 1,480
    usual runs of every job, the most a real contact did was 0.93 mm (the clamp's board); the smallest of 49 false ones was 65.
    The robot is left out: a finger does close fast, and the repair leaves the fingers' contacts as they are.
    The fault needs no robot: one pose of two boxes, asked once, is 74 mm deep or 0.1 mm, by which box is named first
   ."""
    JUMP = 0.010
    FAULTY = tuple(int(n) for n in mujoco.__version__.split(".")[:2]) < (3, 12)       # both faults are gone from there on; the watch stays, and finds nothing

    def __init__(self, m, d):
        self.m, self.d, self.box, self.last = m, d, m.geom_type == int(mujoco.mjtGeom.mjGEOM_BOX), None
        self.robot, self.boxes = np.array([(m.body(b).name or "").startswith("r_") for b in m.geom_bodyid]), True

    def seen(self):
        """Call it after every step."""
        n, deep = self.d.ncon, {}
        if n and self.d.contact.dist[:n].min() < -0.0005:
            for i in np.flatnonzero(self.d.contact.dist[:n] < -0.0005):
                a, b = int(self.d.contact.geom1[i]), int(self.d.contact.geom2[i])
                if not (self.robot[a] or self.robot[b]):
                    deep[a, b] = max(deep.get((a, b), 0.0), -float(self.d.contact.dist[i]))
        before, self.last = self.last, deep
        found = [] if before is None else [k for k, v in deep.items() if v - before.get(k, 0.0) >= self.JUMP]
        self.boxes = all(self.box[a] and self.box[b] for a, b in found)
        return bool(found)


def run(config, record=True, watch=None, dt=DT):
    """watch, if given, is called 50 times a second with the readings, the command the brain answered
    and whether the brain says it has finished."""
    older = solid = False
    while True:
        try:
            return _run(config, record, watch, dt, older, solid)
        except Ghost as ghost:      # done again, and the result says how: box_as_mesh or older_collisions. No other run changes
            if ghost.boxes and not solid:
                solid = True
            else:
                older = True
        except BlewUp:
            # MuJoCo's newer collision routine can break on a finger's mesh against the edge of a box (the G1 on a 50 x 50 x 90 mm
            # box: 9 of 10 runs, whatever the time step). The older one doesn't. It is only used for a run that broke, so every other
            # result stays as it was. Somebody who watched the first go would see the start twice, so there it stays broken.
            if older or watch or config.get("sim", "mujoco") != "mujoco":
                raise
            older = True


def _run(config, record, watch, dt, older=False, solid=False):
    config, began = clean(config), time.time()
    task, m, info = build(config, dt=dt, solid=solid)
    if older:
        m.opt.disableflags |= int(mujoco.mjtDisableBit.mjDSBL_NATIVECCD)
    d, s = mujoco.MjData(m), config["settings"]
    mujoco.mj_forward(m, d)
    usual = task.usual()
    put_in_place(m, d, task, s, seed=config["seed"])
    arm = stands(m, d, info, task)
    feel = Hand(m, d, info)
    sim = task.sim = simulator(config.get("sim", "mujoco"), m, d)
    task.arm = arm.runs_in(sim)     # a job may ask for one of its arms to be driven another way (Arm.torque)
    rng = np.random.default_rng(config["seed"])
    mind = believing(task, config["settings"] | config["believed"]) if "believed" in config else task      # the job as the brain has it in mind
    brain, eye = make(config["brain"], mind, mind.usual(), **config.get("told", {})), Eye(m, d, config["seed"] if s["look"] else None, config.get("misplaced"), info.get("carries", {}).get("camera"), config["seed"])
    brain.named = config.get("training")
    brain.seed = config["seed"]     # a brain that rolls dice rolls them from the run's own seed, so the same choice gives the same run
    names = list(usual)
    loose = [n for n in names if m.body_jntnum[d.body(n).id] and m.jnt_type[m.body_jntadr[d.body(n).id]] == mujoco.mjtJoint.mjJNT_FREE]
    fell = None         # what went over the table's edge, and when. There is no floor below, so without this a battery fell 469 m
    # The camera is wrong by the same distance for every object, in a direction of its own.
    angles = rng.uniform(0, 2 * np.pi, len(names))
    blur = {n: np.array([np.cos(a), np.sin(a), 0]) * s["blur"] / 1000 for n, a in zip(names, angles)}
    shaky = np.random.default_rng(config["seed"] + 10 ** 6)   # its own dice, so the fixed error stays the same with or without shake
    own = {g for g in range(m.ngeom) if g not in arm.robot_geoms and m.geom(g).name != "table"}
    jaws = [{m.body(f).id for f in hand} for hand in task.jaws]
    checks = task.checks()
    rows, poses, events = [], [], []
    ideas = []          # per recorded frame: where the brain believes the thing it is handling to be, None while it has no idea
    every, frame = round(TICK / dt), 0
    t, end, touched = 0.0, None, False
    high = s["knock_high"] / 1000 if s["knock"] else 0
    knock_at = float("inf") if high else s["knock_at"]      # by the hand's height: nobody knows the time yet
    at_knock, timely = None, None       # where the hand was then; how wrong the brain's idea was at the usual moment
    knock_left = round(0.2 / dt)  # count steps so clock rounding cannot change the distance
    push = Push(m, d, task.MOVES, s["knock"], sim) if s["knock"] and s["knock_push"] else None       # a force for those 0.2 s instead of moving it
    grasp = Grasp(m, d, arm, task, jaws)
    before = None       # the same just before the knock
    miss, shut, held, why = None, None, False, []   # how wrong the brain's idea of the place was, when the gripper closed, whether it has something, what went wrong
    took = 0.0      # when it last took hold of something
    parts = [n for n in getattr(task, "parts", ()) if d.body(n).xmat[8] > 0.99]       # the loose parts that stand upright at the start
    leans = 0.0, ""     # how far one of them has tipped over since, in degrees, while no hand had it, and which
    tries, fist = Tries(task.GRIPS), True
    knocked = None      # when the knock came, if it did
    pressed = Pressed(m, arm, task, jaws)
    torque = Torque(m, d, arm) if config.get("sim", "mujoco") == "mujoco" else None      # the other simulators don't hand out their motors' forces
    was, moved = 0.0, 0.0       # how far shut the gripper measured a tick ago, and when its fingers last moved
    kit = {sort: {k: v for k, v in product["jig"].items() if k != "from"} for sort, product in info.get("carries", {}).items()}     # what a brain may know of them
    shots = [] if record and "camera" in info.get("carries", {}) else None
    wrench = sensors.Wrench(m, d, info["carries"]["force"], config["seed"], dt) if "force" in info.get("carries", {}) else None     # a wrist force sensor from the catalogue
    law = getattr(task, "law", None)        # a force law of the job's own, worked out in every step. MuJoCo only

    rest = Rest(m, d)
    ghosts, haunted = None if older or config.get("sim", "mujoco") != "mujoco" else Ghosts(m, d), False
    while True:
        seen = {n: d.body(n).xpos + blur[n] + (shaky.normal(0, s["shake"] / 1000, 3) * [1, 1, 0] if s["shake"] else 0) for n in names}
        met = sim.contacts()
        touch = sum(1 for a, b, _ in met if (a in arm.robot_geoms and b in own) or (b in arm.robot_geoms and a in own))
        fingers = {int(m.geom_bodyid[g]) for c, e, _ in met for g, o in ((c, e), (e, c)) if g in arm.robot_geoms and o in own}
        contacts = tuple(len(fingers & hand) for hand in jaws) if arm.other else (len(fingers), 0)
        drive = float(d.actuator_length[arm.grip])
        eye.clock = t
        if shots is not None and t >= len(shots) * 0.5 - 1e-9 and len(shots) < 24:      # a picture from the carried camera every half second
            shots.append(dict(t=round(t, 2), colour=png(eye(CARRIED)[::eye.shown, ::eye.shown]), **(dict(depth=png(sensors.shade(eye.depth())[::eye.shown, ::eye.shown])) if eye.noisy else {})))
        now = Now(t, arm.tcp(), seen, eye, d.qpos[arm.qadr].copy(), drive, touch, *feel.read(drive), feel.names, contacts, wrench=wrench.now.copy() if wrench else None, kit=kit)
        if task.failure:        # the job itself says it cannot be done with this body, in a plain sentence
            brain.failure, brain.done, move = task.failure, True, Move(now.hand, speed=0)
        else:
            try:
                move = Move(*brain.act(now))
            except KeyError as e:
                if "believed" not in config:
                    raise
                brain.failure, brain.done, move = f"The brain reaches for something that isn't there: {str(e.args[0]).replace('_', ' ')}.", True, Move(now.hand, speed=0)
        pos, yaw, grip, speed, tilt, hand = move
        if hand and arm.other is None:
            brain.failure, brain.done = "This move needs a second hand.", True
        grasp.look(met, hand, grip)
        pressed.look(met)
        if torque:
            torque.look()
        if watch and not rest.waiting:      # what is recorded ends where it always did: a brain that learns from it must not learn to wait
            watch(now, move, brain.done)
        arm.command(pos, yaw, grip, speed, TICK, tilt, hand=hand)
        if bool(touch) != touched:
            touched = bool(touch)
            if not events or events[-1][1] != ("Touches it" if touched else "Loses contact") or t - events[-1][0] > 0.3:
                events.append((round(t, 2), "Touches it" if touched else "Loses contact"))
        thinks = brain.belief.get(task.MOVES)      # a brain that keeps no idea of the place has nothing to be wrong about
        off = None if thinks is None else float(np.linalg.norm((thinks - d.body(task.MOVES).xpos)[:2]) * 1000)
        if t < knock_at:
            before = off
        if t < s["knock_at"] + 0.25:
            timely = off
        if high and knock_at > t >= 0.2 and now.hand[2] - d.body(task.MOVES).xpos[2] <= high:
            knock_at = round(t, 2)
        if t < knock_at + 0.25:
            miss = off                      # before the arm has touched anything
        if abs(now.grip - was) > 0.002:
            moved = t
        was = now.grip
        fist = fist and not (hand and grip <= 0.5)      # a second hand that was never open presses something down, it isn't out to grip
        if grip <= 0.5 or (hand and fist):      # half shut is the same line as in Grasp: some hands take hold without closing all the way
            shut, held = None, False
            tries.opens(t)
        elif shut is None:
            shut = t
            tries.closes(t)
            if touch:
                tries.touches()
        elif touch:
            tries.touches()
            if not held and len(fingers) > 1:     # something is between the fingers, not just against one
                held, took = True, t
                tries.holds()
        elif held and shut < 0:     # it had it again only for a moment: the hand is empty after all
            held, took = False, 0.0
            tries.misses()
        elif not touch and task.GRIPS and (held or (t - shut > 0.5 and t - moved > 0.2)) and shut >= 0:    # slow fingers are still closing after half a second: that is not yet "closed on nothing"
            # A slip is named only when the readings show one: the thing had come along with the hand, or slid in the
            # fingers, or fell. Fingers that come off a thing that never moved with them are said as that (CAME_OFF).
            why.append((round(t, 2), ("It lost its grip." if grasp.came() or grasp.slid or grasp.drops else CAME_OFF) if held else "The gripper closed on nothing."))
            grasp.carried = []       # from here on: what came along after this?
            events.append((round(t, 2), why[-1][1][:-1]))
            shut, held = -1, False
            tries.misses()
        if parts and not held:
            leans = max(leans if leans[0] > TIPPED else (0.0, ""), *((float(np.degrees(np.arccos(np.clip(d.body(n).xmat[8], -1, 1)))), n) for n in parts))
        tcp = arm.tcp()
        rows.append(dict(t=round(t, 3), **task.measure(m, d), touch=touch, drops=grasp.drops, slid=grasp.slid,
                         hand_x=tcp[0] * 1000, hand_y=tcp[1] * 1000, hand_z=tcp[2] * 1000))
        if record and t >= frame / FPS - 1e-9:
            poses.append(np.hstack([d.xpos, d.xquat]).astype(np.float32))
            name = brain.handling if getattr(brain, "handling", None) in brain.belief else task.MOVES
            place = brain.belief.get(name)      # the brain's own value, as it used it this tick. A place only: no brain holds a turn
            ideas.append(None if place is None else dict(name=name, body=int(d.body(name).id), pos=[round(float(v), 4) for v in place]))
            frame += 1
        if fell is None and (gone := next((n for n in loose if d.body(n).xpos[2] < -0.3), None)):
            fell, end = (gone, round(t, 2)), min(end or LONGEST, t + task.HOLD + 0.2)
            events.append((fell[1], "Falls off the table"))
        if brain.done and end is None:
            end = rest.usual = t + max(0.8, task.HOLD + 0.2)
        if brain.done:
            rest.look(t)
        if t >= (end or LONGEST) and (rest.usual is None or fell or getattr(brain, "failure", None) or rest.over(t, task.HOLD)):      # a refused job has nothing to wait for
            break
        rest.waiting = t >= (end or LONGEST)
        observer = getattr(sim, "watch", None)
        for _ in range(every):
            if s["knock"] and knock_left and t >= knock_at:
                if knocked is None:
                    knocked = round(t, 2)
                    at_knock = dict(above_mm=round(float(now.hand[2] - d.body(task.MOVES).xpos[2]) * 1000, 1), touched=bool(touch))
                    events.append((knocked, "Knocked"))
                knock_left -= 1
                if push:
                    push.on()
                else:
                    _place(m, d, task.MOVES, np.array([0, s["knock"] / 1000 * dt / 0.2, 0]))
            elif push:
                push.off()
            between = law if not arm.driven() else lambda: (law and law(), arm.between())
            sim.step(between) if between else sim.step()
            if observer:
                observer.advance()
            t += dt
            if ghosts and ghosts.seen():
                if not watch:       # somebody who watched the first go would see the start twice: there it is only said
                    ghost = Ghost()
                    ghost.boxes = ghosts.boxes and not solid
                    raise ghost
                ghosts, haunted = None, True
            if wrench:
                wrench.step(t)
        if any(w.number for w in d.warning) or not np.isfinite(d.qpos).all():
            raise BlewUp("the simulation blew up")

    if high and knocked is None:        # the hand never came down that far, so there was no knock
        miss = timely
    result = grade(rows, checks, task.HOLD)
    passed = all(c["passed"] for c in result)
    cause, said = ("", "") if passed else reason(task, why, rows, miss, result, took, leans,
                                                       knock_at if brain.ONCE and s["knock"] and None not in (before, miss) and before < miss / 2 else None, fell and fell[0], grasp.carried, pressed.most()["table"], grasp.let, grasp.went)
    unused = sorted(set(config.get("misplaced", {})) - eye.used)      # moved, but this brain never looked through it: then it says nothing
    idle = uses.unused(config)       # a position error on a brain that reads no positions: it changed nothing, and the run says so (uses.py)
    out = dict(config=config, **(dict(stands=info["stands"]) if "stands" in info else {}), **(dict(products=list(task.PRODUCTS)) if task.PRODUCTS else {}), **(dict(unused_cameras=unused) if unused else {}), **(dict(unused_settings=idle, unused_line=uses.UNUSED) if idle else {}), made_with=dict(made_with(config.get("sim", "mujoco")), **({"model": brain.model} if getattr(brain, "model", None) else {})), grippers=GRIPPERS, passed=passed, why=said, cause=cause, miss_mm=None if miss is None else round(miss, 1), checks=result, seconds=round(t, 2), tries=max(brain.tries, tries.count), drops=grasp.drops, slid=round(float(grasp.slid), 1),
               steps=[(round(a, 2), b) for a, b in brain.log], events=events, compute=round(time.time() - began, 2), pressed=pressed.most(), **(dict(torque=torque.most()) if torque else {}))
    # Keep the same endpoints even in a batch without a recording. Use simulation coordinates,
    # before sensor error, at the verdict (which can be later than the last camera frame).
    if hasattr(task, "beside") and (said := task.beside()):
        out["beside"] = said        # what belongs beside the result, passed or not
    out["final_positions_mm"] = {name: (d.body(name).xpos * 1000).tolist() for name in names}
    out["final_positions_mm"]["hand"] = (tcp * 1000).tolist()
    if s["knock"]:
        out["knocked"] = knocked        # None: the run was over before the knock was due, so it says nothing about surviving one
        out["at_knock"] = at_knock      # how far the hand was above the part then, and whether it touched it already: a part between the fingers is not knocked away
    if push:
        out["push"] = push.report()     # the force, the friction it was worked out with, and whether the part tipped over
    if solid:
        out["box_as_mesh"] = True       # done again, because MuJoCo's box contact had thrown a part (see Ghosts)
    if rest.usual is not None and t > rest.usual + TICK:
        out["waited"] = round(t - rest.usual, 2)        # s longer than usual, until everything had come to rest (see Rest)
        if rest.moved > t - task.HOLD:
            out["still_moving"] = True
    if haunted:
        out["ghost_contact"] = True     # it did, and this run was not done again: what follows that moment says nothing about the robot
    if older:
        out["older_collisions"] = True      # done again with MuJoCo's older collision routine, because it broke with the newer one or a part was thrown (see Ghosts)
    if brain.failure:   # the brain could not do its part, whatever the checks say
        out.update(passed=False, why=brain.failure, cause="not_possible" if task.failure else "gave_up")
    if shots:
        jig = info["carries"]["camera"]["jig"]
        out["pictures"] = dict(sensor=info["carries"]["camera"]["key"], columns=jig["columns"], rows=jig["rows"], fps=jig["fps"], shown="every half second" + (", at half size" if eye.shown > 1 else ""), frames=shots)
    if wrench:
        out["wrench"] = wrench.report(record)       # what the wrist force sensor reported; the whole series when the run is recorded
    if config.get("scan") and config.get("object"):        # a scanned thing has a name: the steps, the checks and the reason say it in place of "the block"
        said = lambda text: scans.called(text, config["object"])
        small = said("the block")[4:]        # "1 block" in a check counts the thing: "1 mustard bottle"
        count = lambda text: text[:-5] + small if text.endswith("block") else text
        out.update(why=said(out["why"]), steps=[(t, said(label)) for t, label in out["steps"]],
                   checks=[dict(c, label=said(c["label"]), unit=count(c["unit"]), need=count(c["need"])) for c in out["checks"]])
    if brain.notes:     # what the brain wants shown with the result: text, pictures, small tables
        out["notes"] = [(title, png(body) if isinstance(body, np.ndarray) else body) for title, body in brain.notes[:12]]
    if config.get("scan") and (credit := scans.facts(config["scan"]).get("attribution")):      # a scan from somebody else's set is shown with its credit, as its licence asks
        out["notes"] = [*out.get("notes", []), ("The scan", credit)]
    if config.get("scan") and config.get("sim", "mujoco") != "mujoco":
        out["notes"] = [*out.get("notes", []), ("This simulator", scans.elsewhere(config["scan"], config["task"], config["body"], config["sim"]))]
    if record:
        keys = list(rows[0])
        out.update(columns=keys, rows=[[round(float(r[k]), 3) for k in keys] for r in rows], fps=FPS, frames=len(poses),
                   poses=base64.b64encode(np.stack(poses).tobytes()).decode(), geoms=geoms(m, config["body"]),
                   units=task.UNITS | {c[1]: c[4] for c in checks})
        if any(ideas):      # a brain that holds no idea of a place (a model that works from pictures) has no such field: nothing is made up
            out["thinks"] = ideas       # one entry per frame of poses: dict(name, body, pos in metres) or None
    return out


class Tries:
    """How often the hand went for the thing: closing on nothing or losing it, opening, and closing once more is another try,
    whichever brain it is. A miss is forgotten once the hand really has something: while fingers close, the contact can
    flicker for a reading, and the next part it picks up on purpose is no second try at the first. A hand that opens again
    before its fingers have come to rest has missed too, if it touched nothing in that closing. One finger brushing the
    part is not counted as a miss."""
    TWITCH = 0.3        # seconds; a command to close that lasts no longer than this is no attempt

    def __init__(self, grips=True):
        self.grips, self.count, self.missed, self.opened, self.shut, self.felt = grips, 1, False, False, None, False

    def misses(self):
        self.missed = True

    def holds(self):
        self.missed = False

    def touches(self):
        self.felt = True

    def opens(self, t):
        if self.grips and self.shut is not None and not self.felt and t - self.shut > self.TWITCH:
            self.missed = True
        self.opened, self.missed, self.shut = self.opened or self.missed, False, None

    def closes(self, t):
        self.count, self.opened, self.shut, self.felt = self.count + self.opened, False, t, False


class Pressed:
    """How hard the robot pushes where it has no business to: against itself, or against the table. In newtons, held for at
    least a tenth of a second, so a short bump doesn't count. The fingers of one hand closing on each other are left out.
    It decides nothing; it stands beside the verdict, because a real robot would stop or break where this one passes."""
    HELD = 5        # readings, 50 a second

    def __init__(self, m, arm, task, jaws):
        self.robot, self.table, self.body = arm.robot_geoms, m.geom("table").id, m.geom_bodyid
        up = lambda b: [b] + (up(int(m.body_parentid[b])) if b else [])
        self.hand = {}
        for h, fingers in enumerate(jaws):
            ways = [up(f) for f in fingers]
            root = next((b for b in ways[0] if all(b in w for w in ways[1:])), 0) if ways else 0       # what all fingers of a hand hang from
            self.hand |= {b: h for b in range(m.nbody) if root and root in up(b)}
        self.last, self.top = {"itself": [], "table": []}, {"itself": 0.0, "table": 0.0}

    def look(self, met):
        now = {"itself": 0.0, "table": 0.0}
        for a, b, force in met:
            if a in self.robot and b in self.robot:
                one, two = self.hand.get(int(self.body[a])), self.hand.get(int(self.body[b]))
                if one is None or one != two:
                    now["itself"] += force
            elif self.table in (a, b) and (a in self.robot or b in self.robot):
                now["table"] += force
        for key, force in now.items():
            self.last[key] = [*self.last[key], force][-self.HELD:]
            if len(self.last[key]) == self.HELD:
                self.top[key] = max(self.top[key], min(self.last[key]))

    def most(self):
        return {k: round(v) for k, v in self.top.items()}


class Torque:
    """What each arm joint's motor had to give, in newton metres (newtons for a joint that slides), read 50 times a second, so
    a peak between two readings isn't seen. The jaws are in it where a motor sits on their joint; a gripper that pulls on
    a tendon (Panda, Robotiq) isn't, its force is the grip force.

    The engine carries every arm's own weight for free (gravcomp in bodies.py), as if a perfect controller did it. A real
    motor has to give that too, out of the same limit. So there are two readings: `motor`, what the simulated servo gave,
    and `both`, that and the arm's weight together. `over` is the share of the run in which both together were at least
    2 percent more than the limit: a real arm with these motors would have sagged or fallen behind there. It decides nothing."""

    def __init__(self, m, d, arm):
        self.d, self.rows, self.n = d, [], 0
        drive = {int(m.actuator_trnid[a, 0]): a for a in range(m.nu) if m.actuator_trntype[a] == mujoco.mjtTrn.mjTRN_JOINT}
        sides = [arm, arm.other] if arm.other else [arm]
        jaws = [int(m.actuator_trnid[a, 0]) for side in sides for a in np.atleast_1d(side.drives) if m.actuator_trntype[a] == mujoco.mjtTrn.mjTRN_JOINT]
        for j in dict.fromkeys([j for side in sides for j in side.jnt] + jaws):
            if j in drive:
                a = drive[j]
                gear = abs(float(m.actuator_gear[a, 0]))
                # some model files write the limit on the motor, some on the joint
                limits = [gear * float(m.actuator_forcerange[a, 1])] * bool(m.actuator_forcelimited[a]) + [float(m.jnt_actfrcrange[j, 1])] * bool(m.jnt_actfrclimited[j])
                self.rows.append(dict(name=m.joint(j).name.removeprefix("r_"), v=int(m.jnt_dofadr[j]), limit=min(limits, default=None), motor=0.0, weight=0.0, both=0.0, held=0, over=0))

    def look(self):
        self.n += 1
        for r in self.rows:
            motor, weight = float(self.d.qfrc_actuator[r["v"]]), float(self.d.qfrc_gravcomp[r["v"]])
            r["motor"], r["weight"], r["both"] = max(r["motor"], abs(motor)), max(r["weight"], abs(weight)), max(r["both"], abs(motor + weight))
            if r["limit"]:
                r["held"] += abs(motor) >= 0.98 * r["limit"]
                r["over"] += abs(motor + weight) > 1.02 * r["limit"]       # a motor at its limit is not over it: without the margin rounding alone counted

    def most(self):
        share = lambda k, r: round(r[k] / max(self.n, 1), 3) if r["limit"] else None
        return {r["name"]: dict(limit=r["limit"], motor=round(r["motor"], 2), weight=round(r["weight"], 2), both=round(r["both"], 2), at_limit=share("held", r), over=share("over", r)) for r in self.rows}


class Grasp:
    """What happens to a loose thing between the fingers while the hand is told to hold it: how far it slides, and whether it falls.

    Contact alone won't do, because it flickers for a tick while a thing is carried safely. So this follows the spot on the
    thing where the fingers took it: a hand may turn about a handle, the spot stays between the fingers. The thing counts as
    held once it has come along with the hand for 15 mm (a fist that only presses on something holds nothing). How far the spot
    then moves through the hand is the slide. It is a drop when the spot is more than 30 mm out and has gone the last 10 mm
    or more fast: a part that slips the last 2 mm onto the tray floor has slid, not fallen. One count until the hand opens.
    A heavy, slippery part stays behind at first while the fingers slip up it, and then comes along. That start is slide too:
    it is kept, as long as the fingers never let go of the part in between, and added once the part is held."""
    ALONG, OUT, FALL, FAST = 0.015, 0.03, 0.01, 0.15        # metres, and metres a second

    def __init__(self, m, d, arm, task, jaws):
        self.m, self.d, self.hands = m, d, [arm] + ([arm.other] if arm.other else [])
        self.jaws = jaws if arm.other else [{int(m.geom_bodyid[g]) for g in arm.robot_geoms}]
        self.loose = {int(m.jnt_bodyid[j]) for j in range(m.njnt) if m.jnt_type[j] == mujoco.mjtJoint.mjJNT_FREE} if task.GRIPS else set()
        self.root = lambda b: int(m.body_rootid[b])
        self.told, self.has, self.drops, self.slid, self.carried = [0.0] * 2, [None] * 2, 0, 0.0, []      # carried: the things that came along with a hand since the last time the fingers came off or closed on nothing
        self.ticks, self.since, self.open, self.let = 0, [0] * 2, [None] * 2, None      # let: it opened by its own command with a thing held in the air, and that fell: dict(thing, at, after, fell)
        self.takes, self.stood, self.went = m.body(task.TAKES[0]).id if task.TAKES else None, None, None      # went: how far the thing the hand takes got from where it stood, sideways, mm
        self.start = [(None, 0.0, 0)] * 2       # per hand: the thing the fingers are slipping along, how far so far (m), ticks since they were both on it

    def came(self):
        """Has a hand that is shut now carried its thing, or dropped it? Then losing touch with it is a lost grip. A thing
        that never came along with the hand (a lid still on its thread, a block too heavy to leave the table) was not."""
        return any(h == () or (h and h[3]) for h in self.has)

    def _spot(self, arm, body):
        return self.d.xmat[body].reshape(3, 3).T @ (self.d.site_xpos[arm.site] - self.d.xpos[body])

    def _out(self, arm, body, spot):
        return np.linalg.norm(self.d.xpos[body] + self.d.xmat[body].reshape(3, 3) @ spot - self.d.site_xpos[arm.site])

    def look(self, met, hand, grip):
        self.told[hand] = grip
        self.ticks += 1
        if self.takes is not None:
            spot = self.d.xpos[self.takes][:2]
            self.stood = spot.copy() if self.stood is None else self.stood
            self.went = max(self.went or 0.0, 1000 * float(np.hypot(*(spot - self.stood))))
        for h, arm in enumerate(self.hands):
            self._opened(h, met)
            if self.told[h] <= 0.5:         # open, or half open around a handle
                self.has[h], self.start[h] = None, (None, 0.0, 0)
            elif self.has[h] is None:
                by = {}
                for a, b, _ in met:
                    a, b = int(self.m.geom_bodyid[a]), int(self.m.geom_bodyid[b])
                    for finger, thing in ((a, b), (b, a)):
                        if finger in self.jaws[h] and self.root(thing) in self.loose:
                            by.setdefault(thing, set()).add(finger)      # the lid, not the jar it sits on
                body = max(by, key=lambda b: len(by[b]), default=None)
                was, gone, ticks = self.start[h]
                if body is not None and len(by[body]) > 1:
                    self.start[h] = (body, gone if was == body else 0.0, 0)
                    self.has[h] = [body, self._spot(arm, body), self.d.site_xpos[arm.site].copy(), False, 0.0, 0.0]
                elif ticks >= 5:        # contact flickers for a tick or two; a tenth of a second without it means it let go
                    self.start[h] = (None, 0.0, 0)
                else:
                    self.start[h] = (was, gone, ticks + 1)
            elif self.has[h]:
                body, spot, began, held, before, slow = self.has[h]       # slow: how far out it was when it last moved slowly
                slid = self.has[h][4] = self._out(arm, body, spot)
                fast = slid - before > self.FAST * TICK
                if not fast:
                    self.has[h][5] = slid
                if held and slid > self.OUT and slid - slow > self.FALL:
                    self.drops += 1
                    self.has[h] = ()        # wait until the hand opens
                elif held and not fast:
                    self.slid = max(self.slid, 1000 * (self.start[h][1] + slid))
                elif not held and slid > self.ALONG / 2:
                    # It stayed behind: not in the hand yet, look again. Only what the hand itself moved is slip; a jaw that swings shut also pushes the thing along.
                    self.has[h], self.start[h] = None, (body, self.start[h][1] + min(slid, np.linalg.norm(self.d.site_xpos[arm.site] - began)), 0)
                elif not held and np.linalg.norm(self.d.site_xpos[arm.site] - began) > self.ALONG:
                    self.has[h][3], name = True, self.m.body(body).name
                    self.carried += [name] if name not in self.carried else []
                    self.since[h] = self.ticks

    def _opened(self, h, met):
        """A hand told to open while it carries something: did it set the thing down, or let it go in the air? In the air it touches
        nothing but the robot at that moment, and then falls more than 30 mm within half a second. (A block let go 15 mm over the
        tray's floor, as the scripts do it, falls less.) Neither a drop nor a lost grip: the hand did what it was told."""
        if self.told[h] <= 0.5 and self.has[h] and self.has[h][3]:
            body = self.has[h][0]
            whose = lambda g: self.root(int(self.m.geom_bodyid[g]))
            mine = set().union(*({int(self.m.geom_bodyid[g]) for g in arm.robot_geoms} for arm in self.hands))
            pairs = [(int(self.m.geom_bodyid[a]), int(self.m.geom_bodyid[b]), whose(a), whose(b)) for a, b, _ in met]
            if not any(self.root(body) in (ra, rb) and ra != rb and (b if ra == self.root(body) else a) not in mine for a, b, ra, rb in pairs):
                self.open[h] = (body, self.ticks, float(self.d.xpos[body][2]))
        elif self.told[h] > 0.5 and self.has[h] and self.has[h][3]:       # held again; told to close is not enough: a hand that opened for a tenth of a second had the block fall 150 mm
            self.open[h] = None
        if self.open[h]:
            body, then, high = self.open[h]
            down = 1000 * (high - float(self.d.xpos[body][2]))
            if self.ticks - then <= 25:
                if down > 30:
                    fell = max(down, self.let["fell"]) if self.let and self.let["tick"] == then else down
                    self.let = dict(thing=self.m.body(body).name, tick=then, at=round(then * TICK, 1), after=round((then - self.since[h]) * TICK, 1), fell=fell)
            else:
                self.open[h] = None


def heading(label):
    """A setting's name on the page as a column name: "Block weight" becomes block_weight."""
    return re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")


def spreadsheet(r):
    """One row per reading. Units are in the column names and every row carries the run's settings."""
    unit = {k: u.split(" ")[0] for k, u in r.get("units", {}).items()} | {c["key"]: c["unit"].split(" ")[0] for c in r["checks"]} | dict(t="s", slid="mm", hand_x="mm", hand_y="mm", hand_z="mm")
    label = lambda k, u: f"{k}_{u}" if u else k
    c = r["config"]
    given = {label(heading(f[1]), f[6]): c["settings"][f[0]] for f in fields(c["task"]) if f[0] in c["settings"]}
    head = ["run", "simulator", "body", "brain", "task", "seed", "gripper_settings", "grip_force_N", *given, "passed"]
    same = [r["id"], c.get("sim", "mujoco"), c["body"], c["brain"], c["task"], c["seed"], r.get("grippers", 1), c.get("force") or (grip_force(c["body"]) or {}).get("now", ""), *given.values(), r["passed"]]
    return [head + [label(k, unit.get(k, "")) for k in r["columns"]]] + [same + row for row in r["rows"]]


@lru_cache(None)
def made_with(sim):
    """The versions a result came from, so that somebody else can make it again: Jig's own commit and the simulator's release.
    Every simulator loads the robots and the job through MuJoCo, so MuJoCo is always named."""
    folder = Path(__file__).resolve().parents[1]
    git = subprocess.run(["git", "-C", str(folder), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True)
    changed = subprocess.run(["git", "-C", str(folder), "status", "--porcelain", "--untracked-files=no", "--", "engine"], capture_output=True, text=True).stdout.strip()
    out = dict(jig=(git.stdout.strip() + ("+changes" if changed else "")) or "unknown", mujoco=mujoco.__version__)
    try:
        return out if sim == "mujoco" else dict(out, **{sim: version(dict(bullet="pybullet", genesis="genesis-world").get(sim, sim))})
    except PackageNotFoundError:
        return out


CAME_OFF = "The closed fingers came off it."      # touch lost with a thing that had not come along with the hand, with no slide and no drop read: not shown to be a slip


def reason(task, why, rows, miss, result, took=0.0, leans=(0.0, ""), late=None, fell=None, carried=(), pressed=0, let=None, went=None):
    """What went wrong, from what the simulator recorded: the cause in one word to sort by, and plain sentences. A grip
    that was lost or missed for good is the cause and comes alone. If it took hold again afterwards, the failed checks
    lead and the warning follows. Causes: lost_grip, closed_on_nothing, dropped, tipped_over, never_touched, checks (none of
    those, only the checks failed), fell_off (over the table's edge, for no other reason seen). fell: which part did. carried: what came along with the hand after that, by name. let: it let something go in the air by its own command (Grasp). went: how far the thing the hand takes got from its place, mm, in a job that takes one thing to another. late: when it was knocked, if that was after the brain's only look. run() adds not_possible (the task refused) and gave_up (the brain did), own.py own_rule."""
    cause = "checks"
    called = lambda name: task.THING if name == task.MOVES else re.sub(r"[_\d]+", " ", name).strip()
    things = list(dict.fromkeys(f"the {called(n)}" for n in carried))
    things = " and ".join(filter(None, [", ".join(things[:-1]), *things[-1:]]))      # in a job with several things "it" was the mug that only tipped over (31 December 2026)
    bad = [c for c in result if not c["passed"]]
    own = list(dict.fromkeys(s for s in map(getattr(task, "words", lambda c: None), bad) if s))        # a job may say a failed check in a sentence of its own
    bad = [c for c in bad if not (own and task.words(c))]
    text = ("One check failed: " if len(bad) == 1 else f"{len(bad)} checks failed: ") + "; ".join(
        f"{c['label'][0].lower()}{c['label'][1:]}, measured {c['got']:g} {c['unit']}, needed {c['need']}" for c in bad) + "."
    if own and not bad:         # nothing else failed, so nothing the grip did on the way is the reason
        return cause, " ".join(own)
    text = " ".join([text] + own)
    if why:
        at, early = why[-1]
        lost = sum(w == "It lost its grip." for _, w in why)      # losing it again and again is the cause, even if it holds it at the end
        if early == CAME_OFF:
            # No drop, no slide, and the thing never came along with the hand: the readings show no slip. The failed
            # checks are the reason, with their numbers, and the lost touch is said as what was read.
            # "Came off what they held. No slide ... was read" was taken for a hold without a slide (the five-finger hands,
            # 30 December 2026: the hand rises and the object stays). Nothing was held, and it says that,
            # first, because that is what one sees in the film; the numbers of the checks follow.
            # Unless it did come along later: a first touch that flickers, then a hold and a carry (a visitor's box, 30 December
            # 2026: "nothing was held" beside a film that showed it in the hand).
            text = f"{text} At {at:g} s the closed fingers came off it once. Then they took {things} and carried {'it' if len(carried) == 1 else 'them'}." if carried else f"The hand came away empty at {at:g} s: what the fingers closed on never came along. {text}"
        elif at >= took or lost > 1:
            text, cause = early, "lost_grip" if early == "It lost its grip." else "closed_on_nothing"
        else:
            text = f"{text} Before that, at {at:g} s: {early[0].lower()}{early[1:]}"
        if early == "It lost its grip.":
            text = f"{text} {task.hint()}".strip()
    elif rows[-1]["drops"]:
        text, cause = f"{text} It dropped the {task.THING}. {task.hint()}".rstrip(), "dropped"
    elif leans[0] > LEANS:
        text, cause = f"The {task.THING if leans[1] == task.MOVES else 'block'} {'tipped over' if leans[0] > TIPPED else f'was leaning by {leans[0]:.0f} degrees when the run ended'}. {task.hint() if leans[1] == 'block' else ''}".rstrip(), "tipped_over"
    elif not any(r["touch"] for r in rows):
        text, cause = f"It never touched anything but the table, and pressed on it with {pressed} N." if pressed else "It never touched anything.", "never_touched"
    if let and cause != "tipped_over":      # what one sees first in the film: it had the thing, and opened (SmolVLA on the tray, 30 December 2026)
        thing = called(let["thing"])
        text = f"It let go of the {thing} in the air at {let['at']:g} s, {let['after']:g} s after lifting it. {text}"
    if fell:        # the checks then only measure how far it fell, so they are left out
        thing = called(fell)
        text = f"The {thing} fell off the table." if cause == "checks" else f"{text.rstrip()} The {thing} fell off the table."
        cause = "fell_off" if cause == "checks" else cause
    # Where a job takes one thing to another (TAKES), only the other one is moved. If the thing never left its place, the run didn't fail because of where that
    # one stands: "It lost its grip. The blue block was 60 mm from ..." beside an orange block still on the table (a visitor, 30 December 2026). In
    # 14 failed runs of five jobs it had gone 0 to 14 mm in such cases, and 240 mm or more in the others.
    if miss and miss > 3 and (went is None or went > 60):
        text += f" The {task.THING} was {miss:.0f} mm from where this brain thought it was."
        if late is not None:
            text += f" It was knocked at {late:g} s, after this brain's only look."
    if getattr(task, "failure_detail", None):
        text = f"{text} {task.failure_detail()}".strip()
    return cause, text.strip()


def shown(value, limit, good):
    """One decimal, unless a failed value would then look as if it met the limit: 12.04 against at most 12 stays 12.04, not 12."""
    value = float(value)
    digits = next((n for n in (1, 2, 3, 4) if good or np.sign(round(value, n) - limit) == np.sign(value - limit)), 6)
    return round(value, digits)


def grade(rows, checks, hold):
    last = [r for r in rows if r["t"] >= rows[-1]["t"] - hold]
    result = []
    for label, key, op, limit, unit in checks:
        if op == "never >":
            got = max(r[key] for r in rows)
            good, need = got <= limit, f"at most {limit:g} {unit} in any reading"
        elif op == ">=":
            got = min(r[key] for r in last)
            good, need = got >= limit, f"at least {limit:g} {unit}"
        else:
            got = max(r[key] for r in last)
            good, need = got <= limit, f"at most {limit:g} {unit}"
        if unit == "contacts":
            need = "nothing touching at the end"
        result.append(dict(label=label, key=key, passed=bool(good), got=shown(got, limit, good), limit=limit, need=need, unit=unit))
    return result


def geoms(m, body):
    kinds = {2: "sphere", 3: "capsule", 5: "cylinder", 6: "box", 7: "mesh", 4: "ellipsoid"}
    out = []
    for g in range(m.ngeom):
        if m.geom_group[g] > 2 or int(m.geom_type[g]) not in kinds:
            continue
        rgba = m.geom_rgba[g] if m.geom_matid[g] < 0 else m.mat_rgba[m.geom_matid[g]]
        if rgba[3] == 0:
            continue
        item = dict(body=int(m.geom_bodyid[g]), kind=kinds[int(m.geom_type[g])], size=m.geom_size[g].round(5).tolist(),
                    pos=m.geom_pos[g].round(6).tolist(), quat=m.geom_quat[g].round(6).tolist(), rgba=rgba.round(3).tolist())
        if item["kind"] == "mesh":
            item["mesh"] = m.mesh(m.geom_dataid[g]).name
        out.append(item)
    return out


def meshes(body):
    """All of one arm's visible meshes: a list of names and one block of triangle corners."""
    job = next(t for t in ("tray", *TASKS) if t not in lacks(body))      # a robot offered for some jobs only is built with one of those
    _, m, _ = build(clean(dict(body=body, brain="watch", task=job)))
    return packed(m)


def packed(m):
    """The visible meshes of a model as the page reads them."""
    index, blob, at = [], [], 0
    for i in sorted({int(m.geom_dataid[g]) for g in range(m.ngeom) if m.geom_type[g] == 7 and m.geom_group[g] <= 2}):
        fa, fn, va, na = m.mesh_faceadr[i], m.mesh_facenum[i], m.mesh_vertadr[i], m.mesh_normaladr[i]
        v = m.mesh_vert[va + m.mesh_face[fa:fa + fn]].reshape(-1, 3)
        n = m.mesh_normal[na + m.mesh_facenormal[fa:fa + fn]].reshape(-1, 3)
        scale = float(abs(v).max())
        raw = np.round(v / scale * 32767).astype("<i2").tobytes()
        raw += b"\0" * (-len(raw) % 4)
        raw2 = np.round(n * 127).astype("i1").tobytes()
        raw2 += b"\0" * (-len(raw2) % 4)
        index.append(dict(name=m.mesh(i).name, count=len(v), scale=scale, pos=at, normal=at + len(raw)))
        blob += [raw, raw2]
        at += len(raw) + len(raw2)
    return index, b"".join(blob)
