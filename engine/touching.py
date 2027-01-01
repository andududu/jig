"""Does the robot already touch something of the job before anything moves?

A run that begins with a finger inside the rack or a shoulder inside the cupboard is no fair start, and passing from there says
nothing. On 30 December 2026, 11 of 789 pairs of robot and job had such starts among their 20. Nothing is simulated here: the
scene is built, everything put where the run would put it, and the overlaps are read off."""
import json
from functools import lru_cache

import mujoco

LEAST = 0.1     # mm: less is a touch the simulator's own margin makes


def touching(config):
    """The deepest overlap between the robot and a thing of the job at the first moment: dict(mm, part, thing), or None.
    part and thing are body names in the scene. config: as run() takes it."""
    return _touching(json.dumps({k: config[k] for k in ("body", "task", "settings", "scan", "take", "believed", "sensors", *(("seed",) if config["settings"].get("stray") else ())) if config.get(k)}, sort_keys=True))


@lru_cache(4096)
def _touching(config):
    from .run import build, put_in_place, stands
    config = json.loads(config)
    task, m, info = build(config)
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    put_in_place(m, d, task, config["settings"], seed=config.get("seed", 0))
    arm = stands(m, d, info, task)       # as run() stands it: higher, if it would start inside something
    mujoco.mj_kinematics(m, d)
    mujoco.mj_comPos(m, d)
    mujoco.mj_collision(m, d)
    worst = None
    for i in range(d.ncon):
        a, b = int(d.contact.geom1[i]), int(d.contact.geom2[i])
        if (a in arm.robot_geoms) == (b in arm.robot_geoms) or m.body_rootid[m.geom_bodyid[a]] == m.body_rootid[m.geom_bodyid[b]]:      # what is fixed to the hand is not in its way
            continue
        mine, other = (a, b) if a in arm.robot_geoms else (b, a)
        deep = -1000 * float(d.contact.dist[i])
        if m.geom(other).name != "table" and deep >= LEAST and (worst is None or deep > worst["mm"]):
            worst = dict(mm=round(deep, 1), part=m.body(m.geom_bodyid[mine]).name, thing=m.body(m.geom_bodyid[other]).name)
    return worst
