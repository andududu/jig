"""How a thing is held, in the finished scene: the numbers of every contact a job sets up between a hand and what it can take hold of, and the hand's own pads.
fingerprint.py reads a job's own file and its products and leaves the code out that all jobs share. These numbers are set there (tasks/base.py, props/__init__.py,
run.py, bodies.py), so a change to them has to show by itself. Only the values count, not how they are written. python -m engine.held prints today's."""
import hashlib
import json
import sys

import mujoco
import numpy as np

near = lambda x: [float(f"{v:.5g}") for v in np.ravel(x)]


def scene(body, task):
    from .run import build, clean
    return build(clean(dict(body=body, brain="watch", task=task, seed=0, settings={})))[1]


def _pairs(m):
    """(hand's shape, thing's shape, the numbers of their contact), for every pair run.py sets up. The hand's comes first."""
    for i in range(m.npair):
        yield int(m.pair_geom1[i]), int(m.pair_geom2[i]), [int(m.pair_dim[i]), *(near(x[i]) for x in (m.pair_friction, m.pair_solref, m.pair_solreffriction, m.pair_solimp, m.pair_margin, m.pair_gap))]


def thing(m):
    """What the job brings: the numbers of every contact between a hand and its shapes, and how each of its shapes and the table touch anything else. And how the scene works out contacts."""
    held = {b: numbers for _, b, numbers in _pairs(m)}
    robot = lambda g: m.body(int(m.geom_bodyid[g])).name.startswith("r_")       # as run.py tells them apart
    rows = [[int(m.geom_condim[g]), int(m.geom_priority[g]), *(near(x[g]) for x in (m.geom_friction, m.geom_solref, m.geom_solimp, m.geom_margin, m.geom_gap)), held.get(g)]
            for g in range(m.ngeom) if (m.geom_contype[g] or m.geom_conaffinity[g]) and not robot(g)]
    o = m.opt
    return dict(contacts=sorted(rows, key=str), scene=[int(o.cone), int(o.integrator), int(o.noslip_iterations), *near([o.impratio, o.timestep])])


def hand(m):
    """What the robot brings: each pad, how big it is and where it sits on its finger."""
    pads = {a for a, _, _ in _pairs(m)}
    return sorted(([int(m.geom_type[g]), near(m.geom_size[g]), near(m.geom_pos[g]), near(m.geom_friction[g]), int(m.geom_condim[g]), int(m.geom_priority[g]), near(m.geom_solref[g]), near(m.geom_solimp[g])] for g in pads), key=str)


def short(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()[:8]


def of(task, bodies=None):
    """A job's number, from the first robot that can do it: it is the same with every one. None if its models aren't on this computer."""
    from .run import BODIES
    for body in bodies or BODIES:
        try:
            return short(thing(scene(body, task)))
        except (ValueError, FileNotFoundError):
            continue


def of_hand(body):
    """A robot's number, from the first job it can do with all its pads free (the tray, if it can)."""
    from .run import TASKS
    for task in ("tray", *TASKS):
        try:
            return short(hand(scene(body, task)))
        except (ValueError, FileNotFoundError):
            continue


if __name__ == "__main__":
    from .run import BODIES, TASKS
    for task in sorted(TASKS):
        print("job", task, of(task))
    for body in BODIES:
        print("robot", body, of_hand(body))
