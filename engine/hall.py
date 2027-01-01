"""The hall: Jig's homepage is a room of workbenches seen from above, one bench for each job. One can walk round it: every
bench is drawn from four sides, at an angle and straight along the rows.

A job is a robot, a brain, a task, its settings and where it runs. Running it again stays on the same bench.
Each bench is one picture with a see-through background, drawn by MuJoCo from the run's own recording. Every picture
uses the same camera (same angle, same scale, parallel lines stay parallel), so side by side they look like one room.

    python -B -m engine.hall                 draw the picture of every bench that has none yet
    python -B -m engine.hall 12              only the newest 12 benches
    python -B -m engine.hall ID ...          these runs again
    python -B -m engine.hall film ID ...     the short films of these runs, from the side one looks from first
    python -B -m engine.hall film 90 ID ...  the same from another side

    from engine.hall import benches, picture, VIEW
    benches(runs)       the saved runs grouped into jobs, newest first
    picture(result)     an RGBA picture of how that run ended

A picture is kept beside its run as RUNS/<id>.hall-<camera>.webp (.90.webp from another side) and never drawn twice.
"""
import base64
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path

import mujoco
import numpy as np
from PIL import Image, ImageFilter

from .bodies import BODIES
from .brains import BRAINS
from .clip import Scene, said
from . import titles
from .run import build, fields, scene
from .sims import SIMS
from .tasks import TASKS

RUNS = Path(os.environ.get("ENGINE_RUNS", Path(__file__).resolve().parents[1] / "runs"))
NAME = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{4}")

# One camera for every bench. Lengths in metres, angles in degrees, the picture in pixels.
AZIMUTH, ELEVATION = 104, -48
SIDES = (0, 90, 180, 270, 346, 76, 166, 256)      # what is added to the azimuth: four sides at an angle, and the same four straight along the rows
TALL, WIDE = 2.7, 2.1                    # how much of the room one picture shows
SUN = (0.10, -0.45, -0.89)               # the way the light falls: from behind the benches towards whoever looks
FAR = 120.0                              # how far away the camera stands
EXTENT = 4.0                             # the scene size every picture is drawn with, whatever stands in it
SCALE = 220                              # pixels per metre in the stored picture; the page shows it smaller
SIZE = (round(WIDE * SCALE), round(TALL * SCALE))
LOOKAT = (0.38, 0.0, 0.02)               # the middle of the picture, a little above the middle of the bench
SHADOW = 0.32                             # how dark a shadow on the floor is, 0 to 1
LOOP_FPS, LOOP_FRAMES, LOOP_SECONDS = 10, 40, 5    # the film on a bench: pictures a second, at most this many, and never longer than this
DAY, KEEPS = 86400, 48                   # the hall shows everything of the last day, and never fewer than this many: a quiet day doesn't empty it
HEIGHT = 0.76                            # a bench's top above the floor, for a robot that doesn't stand on the floor itself
TABLE = (-0.15, 0.95, -0.6, 0.6)         # the engine's own table: x from, x to, y from, y to

# Which bench a task gets. Fine work with tools is done on steel, things from a kitchen on a cabinet, the rest on wood.
STEEL = {"peg", "plug", "bolt", "key", "button", "sequence", "switch", "lever", "knob"}
CABINET = {"drawer", "door", "cups", "pour", "mug", "table", "lid", "jar", "loosejar", "wipe", "rack", "scoop", "cap"}
LOOKS = dict(steel=dict(top=(0.20, 0.22, 0.25, 1), frame=(0.62, 0.66, 0.68, 1)),
             wood=dict(top=(0.72, 0.56, 0.40, 1), frame=(0.62, 0.66, 0.68, 1)),
             cabinet=dict(top=(0.93, 0.94, 0.93, 1), frame=(0.12, 0.29, 0.24, 1), front=(0.74, 0.58, 0.42, 1)))
STAND, RING = (0.10, 0.11, 0.12, 1), (0.82, 0.86, 0.86, 1)


def kind(task):
    return "steel" if task in STEEL else "cabinet" if task in CABINET else "wood"


def _axes(side=0):
    az, el = np.radians(AZIMUTH + side), np.radians(ELEVATION)
    forward = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])
    right = np.cross(forward, (0, 0, 1))
    right /= np.linalg.norm(right)
    return right, np.cross(right, forward)


def spot(p, side=0):
    """Where a point of the room lands in a bench's picture, in pixels."""
    right, up = _axes(side)
    p = np.asarray(p, float) - LOOKAT
    return [round(float(SIZE[0] / 2 + SCALE * p @ right), 2), round(float(SIZE[1] / 2 - SCALE * p @ up), 2)]


def view(side=0):
    """What the page needs to lay pictures out as one room: where a step along the floor lands on the screen."""
    zero = spot((0, 0, 0), side)
    step = lambda p: [round(a - b, 3) for a, b in zip(spot(p, side), zero)]
    return dict(zero=zero, x=step((1, 0, 0)), y=step((0, 1, 0)), z=step((0, 0, 1)))


# middle: the point every side turns about, on the bench's top. It is the same pixel in all four pictures.
VIEW = dict(view(), size=SIZE, scale=SCALE, height=HEIGHT, middle=spot((*LOOKAT[:2], 0)), sides={str(side): view(side) for side in SIDES})
# A picture drawn with another camera, light or bench is another picture: its name says which it was drawn with.
VERSION = hashlib.sha1(json.dumps([VIEW, FAR, SHADOW, LOOKS, STAND, RING, sorted(STEEL), sorted(CABINET), SUN, LOOP_FPS, LOOP_FRAMES, LOOP_SECONDS, 11]).encode()).hexdigest()[:6]
VIEW["version"] = VERSION


def _lowest(m, d, geoms):
    """The lowest point of these geoms, from their boxes."""
    low = np.inf
    for g in geoms:
        turn = d.geom_xmat[g].reshape(3, 3)
        centre = d.geom_xpos[g] + turn @ m.geom_aabb[g, :3]
        low = min(low, centre[2] - np.abs(turn[2]) @ m.geom_aabb[g, 3:])
    return float(low)


def _clear(m, d, geoms, frame):
    """The part of the bench's underside that no part of the robot stands in: x from, x to, y from, y to. A robot on wheels
    drives its base under the top; the legs and the shelf make room for it and the top overhangs."""
    x0, x1, y0, y1 = frame
    for g in geoms:
        turn = d.geom_xmat[g].reshape(3, 3)
        centre, half = d.geom_xpos[g] + turn @ m.geom_aabb[g, :3], np.abs(turn) @ m.geom_aabb[g, 3:]
        a, b = centre - half - 0.03, centre + half + 0.03
        if a[2] > -0.06 or a[0] >= x1 or b[0] <= x0 or a[1] >= y1 or b[1] <= y0:
            continue                        # above the top, or beside the bench
        # Cut the side that leaves most of the bench standing.
        cuts = [(b[0], x1, y0, y1), (x0, a[0], y0, y1), (x0, x1, b[1], y1), (x0, x1, y0, a[1])]
        x0, x1, y0, y1 = max(cuts, key=lambda c: max(0, c[1] - c[0]) * max(0, c[3] - c[2]))
    if x1 - x0 < 0.24:
        x0, x1 = (x1 - 0.24, x1) if x1 < frame[1] - 1e-6 else (x0, x0 + 0.24) if x0 > frame[0] + 1e-6 else (x0, x1)
    if y1 - y0 < 0.24:
        y0, y1 = (y1 - 0.24, y1) if y1 < frame[3] - 1e-6 else (y0, y0 + 0.24) if y0 > frame[2] + 1e-6 else (y0, y1)
    return x0, x1, y0, y1


def furnish(look, size, plan):
    """Lights, a floor that only catches shadows, and the bench. plan is filled in by picture() once it knows where things stand."""
    def add(s):
        s.visual.global_.offwidth, s.visual.global_.offheight = size
        s.visual.quality.shadowsize = 4096
        s.visual.headlight.ambient, s.visual.headlight.diffuse, s.visual.headlight.specular = (0.50,) * 3, (0.32,) * 3, (0,) * 3
        s.visual.map.znear = 0.005
        w = s.worldbody              # no sky: from this far away MuJoCo's haze would fade everything into it
        # A slab, not a plane: MuJoCo draws no shadows on a plane this far below the scene.
        w.add_geom(name="hall_floor", type=mujoco.mjtGeom.mjGEOM_BOX, size=(6, 6, 0.01), rgba=(1, 1, 1, 1), contype=0, conaffinity=0)
        # The sun is a lamp as far away as the camera, shining through a narrow cone. A light "without a place" would be simpler,
        # but MuJoCo puts that light's shadows near the camera, and the camera is 120 m from the bench.
        ray = np.array(SUN) / np.linalg.norm(SUN)
        w.add_light(pos=np.array(LOOKAT) - FAR * ray, dir=ray, diffuse=(0.42,) * 3, specular=(0.12,) * 3, castshadow=True,
                    type=mujoco.mjtLightType.mjLIGHT_SPOT, cutoff=float(np.degrees(np.arctan(6.0 / FAR))), exponent=0, attenuation=(1, 0, 0))
        box, tube = mujoco.mjtGeom.mjGEOM_BOX, mujoco.mjtGeom.mjGEOM_CYLINDER
        ghost = dict(contype=0, conaffinity=0, group=0)
        # Everything the bench could need, made now and put in place (or out of sight) later: a compiled model can move a geom but not add one.
        w.add_geom(name="hall_top", type=box, size=(0.1, 0.1, 0.02), rgba=look["top"], **ghost)
        w.add_geom(name="hall_body", type=box, size=(0.1, 0.1, 0.1), rgba=look["frame"], **ghost)
        w.add_geom(name="hall_shelf", type=box, size=(0.1, 0.1, 0.01), rgba=look["frame"], **ghost)
        for i in range(4):
            w.add_geom(name=f"hall_leg{i}", type=box, size=(0.02, 0.02, 0.1), rgba=look["frame"], **ghost)
        for i in range(3):
            w.add_geom(name=f"hall_front{i}", type=box, size=(0.1, 0.004, 0.1), rgba=look.get("front", look["frame"]), **ghost)
            w.add_geom(name=f"hall_pull{i}", type=box, size=(0.05, 0.006, 0.008), rgba=RING, **ghost)
        for i in range(2):
            w.add_geom(name=f"hall_stand{i}", type=tube, size=(0.15, 0.1), rgba=STAND, **ghost)
            w.add_geom(name=f"hall_ring{i}", type=tube, size=(0.19, 0.012), rgba=RING, **ghost)
    return add


def _place(m, name, pos=None, size=None):
    g = m.geom(name).id
    if pos is None:
        m.geom_group[g] = 5         # out of sight
        return
    m.geom_pos[g] = pos
    if size is not None:
        m.geom_size[g, :len(size)] = size
    m.geom_rbound[g] = 2            # never culled for being "far away"


def _bench(m, d, style, robot, things):
    """Put the bench under the things of the task and a stand under each arm that isn't on the bench. Returns the floor's height."""
    seen = m.geom_group <= 2
    mine = np.array([(m.geom(g).name or "").startswith("hall_") or m.geom(g).name in ("table", "floor") for g in range(m.ngeom)])
    low_robot = _lowest(m, d, np.where(robot & seen)[0])
    stands = low_robot < -0.3                                   # this robot stands on the floor itself
    floor = low_robot if stands else -HEIGHT
    m.geom_pos[m.geom("hall_floor").id] = (0, 0, floor - 0.01)
    m.geom_group[m.geom("table").id] = 5
    spots = d.geom_xpos[things & seen & ~mine]
    if len(spots):
        reach = m.geom_rbound[things & seen & ~mine]
        x0, y0 = (spots[:, :2] - reach[:, None]).min(0) - 0.10
        x1, y1 = (spots[:, :2] + reach[:, None]).max(0) + 0.10
    else:
        x0, x1, y0, y1 = 0.25, 0.75, -0.3, 0.3
    grid = lambda v, up: (np.ceil if up else np.floor)(v / 0.05) * 0.05
    x0, x1 = max(TABLE[0], grid(x0, False)), min(TABLE[1], grid(x1, True))
    y0, y1 = max(TABLE[2], grid(y0, False)), min(TABLE[3], grid(y1, True))
    if x1 - x0 < 0.5:
        x0, x1 = (x0 + x1) / 2 - 0.25, (x0 + x1) / 2 + 0.25
    if y1 - y0 < 0.5:
        y0, y1 = (y0 + y1) / 2 - 0.25, (y0 + y1) / 2 + 0.25
    roots = [] if stands else [b for b in range(m.nbody) if m.body_parentid[b] == 0 and (m.body(b).name or "").startswith("r_")]
    bases = [d.xpos[b] for b in roots][:2]
    # An arm close to the bench stands on it; the bench grows to hold it. One further away gets a stand of its own.
    apart = [not (x0 - 0.22 <= p[0] <= x1 + 0.22 and y0 - 0.22 <= p[1] <= y1 + 0.22) for p in bases]
    for p, off in zip(bases, apart):
        if not off:
            x0, x1, y0, y1 = min(x0, p[0] - 0.16), max(x1, p[0] + 0.16), min(y0, p[1] - 0.16), max(y1, p[1] + 0.16)
    cx, cy, hx, hy = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    tall = -floor
    _place(m, "hall_top", (cx, cy, -0.02), (hx, hy, 0.02))
    # What holds the top up stands where the robot doesn't.
    fx0, fx1, fy0, fy1 = _clear(m, d, np.where(robot & seen)[0], (x0, x1, y0, y1)) if stands else (x0, x1, y0, y1)
    y0 = fy0
    cx, cy, hx, hy = (fx0 + fx1) / 2, (fy0 + fy1) / 2, (fx1 - fx0) / 2, (fy1 - fy0) / 2
    x0 = fx0
    if style == "cabinet":
        _place(m, "hall_body", (cx, cy, -0.04 - (tall - 0.04) / 2), (hx - 0.025, hy - 0.025, (tall - 0.04) / 2))
        _place(m, "hall_shelf")
        for i in range(4):
            _place(m, f"hall_leg{i}")
        # Drawer fronts on the long side that faces the camera.
        wide = (2 * hx - 0.11) / 3
        for i in range(3):
            fx = x0 + 0.04 + wide / 2 + i * (wide + 0.015)
            _place(m, f"hall_front{i}", (fx, y0 + 0.022, -0.06 - (tall - 0.12) / 2), (wide / 2, 0.004, (tall - 0.12) / 2))
            _place(m, f"hall_pull{i}", (fx, y0 + 0.014, -0.16), (min(0.07, wide / 3), 0.006, 0.008))
    else:
        _place(m, "hall_body")
        _place(m, "hall_shelf", (cx, cy, floor + 0.16), (hx - 0.03, hy - 0.03, 0.008))
        for i, (sx, sy) in enumerate(((-1, -1), (-1, 1), (1, -1), (1, 1))):
            _place(m, f"hall_leg{i}", (cx + sx * (hx - 0.035), cy + sy * (hy - 0.035), -0.04 - (tall - 0.04) / 2), (0.022, 0.022, (tall - 0.04) / 2))
        for i in range(3):
            _place(m, f"hall_front{i}")
            _place(m, f"hall_pull{i}")
    for i in range(2):
        if i < len(bases) and apart[i]:
            p = bases[i]
            _place(m, f"hall_stand{i}", (p[0], p[1], -0.012 - (tall - 0.012) / 2), (0.15, (tall - 0.012) / 2))
            _place(m, f"hall_ring{i}", (p[0], p[1], -0.008), (0.19, 0.008))
        else:
            _place(m, f"hall_stand{i}")
            _place(m, f"hall_ring{i}")
    return floor


class Bench(Scene):
    """One job's scene with its bench, ready to draw any moment of a recording."""

    def __init__(self, config, stack, size=SIZE):
        self.style = kind(config["task"]) if config else "wood"
        if config:
            _, self.m, _ = build(config, furnish(LOOKS[self.style], size, None))
        else:                       # nobody works here yet: only the bench
            s = mujoco.MjSpec()
            s.worldbody.add_geom(name="table", type=mujoco.mjtGeom.mjGEOM_BOX, size=(0.55, 0.6, 0.02), pos=(0.4, 0, -0.02))
            furnish(LOOKS[self.style], size, None)(s)
            self.m = s.compile()
        m = self.m
        self.d = d = mujoco.MjData(m)
        mujoco.mj_forward(m, d)
        self.renderer = stack.enter_context(mujoco.Renderer(m, size[1], size[0]))
        self.local = np.empty((m.ngeom, 3, 3))
        for g in range(m.ngeom):
            mujoco.mju_quat2Mat(self.local[g].reshape(9), m.geom_quat[g])
        self.robot = np.array([(m.body(b).name or "").startswith("r_") for b in m.geom_bodyid])
        self.floor = _bench(m, d, self.style, self.robot, ~self.robot)
        self.side = 0
        mujoco.mj_forward(m, d)
        # A camera very far away with a very narrow view: lines that are parallel in the room stay parallel in the picture to within
        # a pixel. (MjvCamera.orthographic changed nothing for a free camera in MuJoCo 3.8.1; measured, see test_hall.py.)
        m.vis.global_.fovy = float(np.degrees(2 * np.arctan(TALL / 2 / FAR)))
        m.stat.extent, m.stat.center[:] = EXTENT, 0      # MuJoCo scales near and far by the size of the scene; every bench gets the same one
        m.vis.map.znear, m.vis.map.zfar = (FAR - 6) / EXTENT, (FAR + 6) / EXTENT
        self.camera = mujoco.MjvCamera()
        self.camera.lookat[:] = LOOKAT
        self.camera.distance = FAR
        self.camera.azimuth, self.camera.elevation = AZIMUTH, ELEVATION
        self.look = mujoco.MjvOption()
        self.look.sitegroup[:] = 0
        self.ground = m.geom("hall_floor").id

    def moved(self, pose=None):
        """The scene at one moment of a recording, or as it stands. Geoms are placed by hand: MuJoCo doesn't move what is fixed
        to the world again after the first time, and the bench was put in place after that."""
        m, d = self.m, self.d
        if pose is not None:
            d.xpos[:], d.xquat[:] = pose[:, :3], pose[:, 3:]
        for b in range(m.nbody):
            mujoco.mju_quat2Mat(d.xmat[b], d.xquat[b])
        turn = d.xmat.reshape(-1, 3, 3)[m.geom_bodyid]
        d.geom_xpos[:] = d.xpos[m.geom_bodyid] + np.einsum("gij,gj->gi", turn, m.geom_pos)
        d.geom_xmat[:] = (turn @ self.local).reshape(-1, 9)

    def seen_from(self, side):
        """Walk round the bench. The light stays where it is in the room."""
        self.side, self.camera.azimuth = side, AZIMUTH + side
        return self

    def draw(self, pose=None):
        """RGBA: the bench, the robot and the things as they are, their shadow on the floor as see-through grey, nothing else."""
        self.moved(pose)
        r, flag = self.renderer, mujoco.mjtRndFlag
        r.disable_segmentation_rendering()
        r.update_scene(self.d, self.camera, self.look)
        r.scene.flags[flag.mjRND_HAZE] = r.scene.flags[flag.mjRND_FOG] = False
        r.scene.flags[flag.mjRND_SHADOW] = True             # switched off further down for the second picture; a film draws many
        colour = r.render().copy()
        r.scene.flags[flag.mjRND_SHADOW] = False
        plain = r.render().astype(float).mean(-1)                     # the same picture with no shadows in it
        r.enable_segmentation_rendering()
        r.update_scene(self.d, self.camera, self.look)
        ids = r.render()[..., 0]
        r.disable_segmentation_rendering()
        solid = (ids >= 0) & (ids != self.ground)
        ground = ids == self.ground
        # How much darker the floor is with shadows than without: that, and nothing else about the floor, goes into the picture.
        darker = np.clip((plain - colour.astype(float).mean(-1)) / np.maximum(plain, 1), 0, 1) * ground
        shadow = Image.fromarray((darker * 255 * SHADOW / darker.max() if darker.max() > 0.05 else darker * 0).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2.5))
        alpha = np.where(solid, 255, np.asarray(shadow)).astype(np.uint8)       # soft edges for the shadow, sharp ones for the things
        colour[~solid] = (38, 48, 46)                                  # a shadow's own colour; how strong it is sits in alpha
        return Image.fromarray(np.dstack([colour, alpha]), "RGBA")


def frames(result):
    return np.frombuffer(base64.b64decode(result["poses"]), np.float32).reshape(result["frames"], -1, 7)


def picture(result):
    """How this run ended, as one bench."""
    with ExitStack() as stack:
        return Bench(result["config"], stack).draw(frames(result)[-1])


def loop(result, path, side=0):
    """The whole run as a short film that starts again by itself, same camera and size as the still, so it can lie on top of it."""
    poses = frames(result)
    count = min(LOOP_FRAMES, max(2, round(len(poses) / result["fps"] * LOOP_FPS)))
    picks = np.linspace(0, len(poses) - 1, count).round().astype(int)
    with ExitStack() as stack:
        bench = Bench(result["config"], stack).seen_from(side)
        drawn = [bench.draw(poses[i]) for i in picks]
    seconds = len(poses) / result["fps"]
    each = max(40, round(1000 * min(seconds, LOOP_SECONDS) / count))
    # The last picture stays a moment, so that how it ended can be seen before it starts again.
    drawn[0].save(path, "WEBP", save_all=True, append_images=drawn[1:], duration=[each] * (count - 1) + [1200], loop=0, quality=64, method=3)
    return path


def usual(task):
    """A task's settings when nobody changed anything."""
    return {f[0]: f[2] for f in fields(task)} if task in TASKS else {}


def job(config):
    """What makes two runs the same bench: the robot, the brain, the task and where it runs. Other settings and the start are
    that bench's story."""
    return json.dumps([config.get("body"), config.get("brain"), config.get("task"), config.get("sim", "mujoco")])


def _changed(config):
    """Settings that aren't the usual ones, as the page says them: [what, value, unit]. What a batch varied is a range, and no one value."""
    task, base = config.get("task"), usual(config.get("task"))
    labels = {f[0]: (f[1], f[6]) for f in fields(task)} if task in TASKS else {}
    wide = {k: f"{min(v):g} to {max(v):g}" for k, v in (config.get("survive") or {}).items() if k in base}       # a camera out of place stands in the title
    said = lambda k, v: wide.get(k) or (("Box", "Cylinder")[v] if k == "shape" and v in (0, 1) else v)
    return [[labels.get(k, (k, ""))[0], said(k, v), labels.get(k, (k, ""))[1]] for k, v in {**base, **(config.get("settings") or {})}.items() if k in wide or base.get(k, v) != v]


def _names(config):
    body, brain, task, sim = config.get("body"), config.get("brain"), config.get("task"), config.get("sim", "mujoco")
    return dict(body=body, brain=brain, task=task, sim=sim, bench=kind(task), changed=_changed(config),
                robot=BODIES.get(body, {}).get("name", body), thinks=BRAINS.get(brain, {}).get("name", str(brain).capitalize()),
                does=TASKS[task].name if task in TASKS else task, runs_in=SIMS.get(sim, {}).get("name", str(sim).capitalize()))


def benches(runs, batches=()):
    """Saved runs, newest first, grouped into benches. So are batches: the same one run again stands on the same bench, which
    shows the newest. Newest first, but never three of the same task in a row while there is another to put there."""
    found = {}
    for r in runs:
        key = job(r["config"])
        b = found.get(key)
        if b is None:
            b = found[key] = dict(_names(r["config"]), title=titles.title(r["config"], story=False), id=r["id"], ids=[], at=r.get("at"), link="#" + r["id"], passed=bool(r.get("passed")),
                                  why="" if r.get("passed") else said(r), runs=0, passes=0)
        b["runs"] += 1
        b["passes"] += bool(r.get("passed"))
        if len(b["ids"]) < 4:
            b["ids"].append(r["id"])         # should the newest have no recording, an older one stands in
    for x in sorted(batches, key=lambda x: (x.get("state") in ("waiting", "running"), x.get("at") or 0), reverse=True):
        going = x.get("state") in ("waiting", "running")
        same = "batch " + json.dumps([x.get("title") or titles.batch(x.get("kind", "many"), x["config"]), job(x["config"])])
        if same in found and not going:
            found[same]["older"] = found[same].get("older", 0) + 1       # the card says that this is the newest of several
            continue
        found[same if same not in found else "batch " + x["id"]] = dict(_names(x["config"]), title=x.get("title") or titles.batch(x.get("kind", "many"), x["config"]), id=x["id"], ids=[x["id"]], at=x.get("at"), link="#/batch/" + x["id"], batch=x.get("kind", "many"),
                                         runs=x.get("total", 0), done=x.get("done", 0), passes=x.get("passed", 0), going=going, config=x["config"],
                                         passed=bool(x.get("total")) and x.get("passed") == x.get("total"), why="")
    left, out = sorted(found.values(), key=lambda b: b.get("going", False) * 1e12 + (b["at"] or 0), reverse=True), []
    while left:
        twice = len(out) > 1 and out[-1]["task"] == out[-2]["task"] and out[-1]["task"]
        out.append(left.pop(next((i for i, b in enumerate(left) if b["task"] != twice), 0)))
    return out


def where(run_id, film=False, side=0):
    return RUNS / f"{run_id}.hall-{VERSION}{f'.{side}' if side else ''}{'.loop' if film else ''}.webp"


def _never(run_id):
    return RUNS / f"{run_id}.hall-{VERSION}.none"


def _note(run_id):
    return RUNS / f"{run_id}.hall.json"


def _beside(run_id):
    return RUNS / f"{run_id}.hall-{VERSION}.json"


def keep(run_id, film=False, side=0):
    """Draw this run's bench from every side (or its film from one) once and keep it beside the run, with a note of how
    high the floor is. A batch has no recording: its bench is drawn with the robot ready, before anything moves."""
    path = where(run_id, film, side)
    if path.exists() and (film or _beside(run_id).exists()):
        return path
    if (RUNS / f"{run_id}.json.gz").exists():
        with gzip.open(RUNS / f"{run_id}.json.gz", "rt") as f:
            result = json.load(f)
    elif not film:
        # Which brain it will be makes no difference to that picture, and a brain that lives on another server isn't known here.
        result = scene(dict(json.loads(_note(run_id).read_text()), brain="watch"))
    else:
        raise FileNotFoundError(run_id)
    if film:
        return loop(result, path, side)
    last = frames(result)[-1]
    with ExitStack() as stack:
        bench = Bench(result["config"], stack)
        for way in SIDES:
            bench.seen_from(way).draw(last).save(where(run_id, side=way), "WEBP", quality=88, method=4)
        _beside(run_id).write_text(json.dumps(dict(floor=round(bench.floor, 3))))
    return path


_noted = {}


def noted(run_id):
    """What was noted when this bench's pictures were drawn: how high its floor is. {} until all are there."""
    if run_id not in _noted and _beside(run_id).exists():
        _noted[run_id] = json.loads(_beside(run_id).read_text())
    return _noted.get(run_id) or {}


def saved():
    rows = [json.loads(line) for line in (RUNS / "index.jsonl").read_text().splitlines() if line.strip()]
    return rows[::-1]


_drawing = None


def catch_up(names, film=False, side=0):
    """Draw what is missing, in a process of its own at low priority, one lot at a time. The page shows each picture as it arrives."""
    global _drawing
    missing = [n for n in names if not (where(n, True, side) if film else _beside(n)).exists() and not _never(n).exists()]
    if missing and (_drawing is None or _drawing.poll() is not None):
        _drawing = subprocess.Popen(["nice", "-n", "19", sys.executable, "-B", "-m", "engine.hall", *(["film", str(side)] if film else []), *missing[:80]],
                                    cwd=Path(__file__).resolve().parents[1], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return len(missing)


def listed(runs, batches=()):
    """The benches the page gets: each with the run whose picture it shows. A bench none of whose runs can be drawn is left out."""
    out = []
    for b in benches(runs, batches):
        if "batch" in b and not _note(b["id"]).exists():
            _note(b["id"]).write_text(json.dumps(b["config"]))
        b.pop("config", None)
        ids = [i for i in b.pop("ids") if not _never(i).exists()]
        if ids:
            b["shows"] = ids[0]
            about = noted(ids[0])
            b["picture"], b["film"], b["floor"] = bool(about), "batch" not in b, about.get("floor")
            out.append(b)
    return out


def today(found, now=None):
    """What stands in the hall: what is running or ended in the last day, filled up with the newest before that, however old
    they are. Also says how many benches stay out; those runs are in the list of runs."""
    since = (now or time.time()) - DAY
    fresh = [b for b in found if b.get("going") or (b.get("at") or 0) >= since]
    fill = sorted((b for b in found if b not in fresh), key=lambda b: -(b.get("at") or 0))[:max(0, KEEPS - len(fresh))]
    return [b for b in found if b in fresh or b in fill], len(found) - len(fresh) - len(fill)


def answer(path, runs=(), batches=()):
    """The server's replies under /api/hall: the list of benches, each bench's picture, and its film."""
    if path == "/api/hall":
        found, older = today(listed(runs, batches))
        if not catch_up([b["shows"] for b in found[:120]]):
            catch_up([b["shows"] for b in found[:60] if b["film"]], film=True)       # the films of the benches seen first, once every still is there
        return 200, dict(view=VIEW, benches=found, older=older, room=None)
    asked = re.fullmatch(r"/api/hall/(" + NAME.pattern + r")(?:\.(" + "|".join(map(str, SIDES[1:])) + r"))?(\.loop)?\.webp", path)
    if asked:
        name, side, film = asked[1], int(asked[2] or 0), bool(asked[3])
        if where(name, film, side).exists():
            return 200, where(name, film, side).read_bytes(), "image/webp", True
        if (RUNS / f"{name}.json.gz").exists() and not _never(name).exists():
            catch_up([name], film, side)
            return 202, dict(wait=True)         # being drawn; ask again in a moment
    return 404, dict(error="Not found")


if __name__ == "__main__":
    words = sys.argv[1:]
    film = words[:1] == ["film"]
    words = words[film:]
    side = int(words.pop(0)) if film and words and words[0] in map(str, SIDES) else 0
    if words and not words[0].isdigit():
        todo = words
        if not film:
            for name in todo:
                for old in (_beside(name), _never(name), *(where(name, side=way) for way in SIDES)):
                    old.unlink(missing_ok=True)
    else:
        todo = [b["shows"] for b in listed(saved())][:int(words[0]) if words else None]
    for name in todo:
        try:
            print(name, keep(name, film, side).stat().st_size, "bytes", flush=True)
        except Exception as e:           # one run that can't be drawn doesn't stop the hall, and isn't tried again
            if not film:
                _never(name).write_text(f"{type(e).__name__}: {e}")
            print(name, "not drawn:", type(e).__name__, e, flush=True)
