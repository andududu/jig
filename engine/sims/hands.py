"""The pick that python -m engine.hands measures, done in each simulator, to see that they all have the same hand.

    python -B -m engine.sims.hands panda                the Panda in every simulator installed here
    python -B -m engine.sims.hands ur5e mujoco drake    one arm in some of them

A free 40 mm, 100 g block, friction 0.8, picked from the tray job, lifted 150 mm and held for 3 s.
Close ms is from the close command until both sides press. Speed is the average travel per finger until then.
Peak is the highest side force while closing, Low the weakest side during the lift, Hold both sides over the last 0.2 s.
These are simulated forces, read the way each simulator reports contact. MuJoCo's row should match engine.hands.
"""
import sys

import numpy as np

from .. import limits, run
from ..bodies import BODIES, GRIPPERS
from ..hands import open_gap, summary
from . import SIMS, make


def trace(body, kind):
    task, arm = limits.scene(body, "tray", size=40, mass=100, grip=0.8)
    m, d = arm.m, arm.d
    sim = make(kind, m, d)
    block = m.body("block").geomadr[0]
    axis = d.geom_xmat[block].reshape(3, 3)[:, 1].copy()
    brain = run.make("watch", task, task.usual())
    names = task.usual()
    close, lift, hold = [], [], []
    gap = None

    def tick(into, pos, grip, speed=0.35):
        arm.command(pos, 0, grip, speed, run.TICK)
        for _ in range(limits.STEPS):
            sim.step()
            if into is None:
                continue
            pair = [0., 0.]
            for a, b, n in sim.contacts():
                finger = b if a == block else a if b == block else None
                if finger in arm.robot_geoms:
                    pair[int((d.geom_xpos[finger] - d.geom_xpos[block]) @ axis > 0)] += n
            into.append(pair)
        if not np.isfinite(d.qpos).all():
            raise RuntimeError("The simulation became unstable.")

    for _ in range(round(10 / run.TICK)):
        now = run.Now(d.time, arm.tcp(), {k: d.body(k).xpos.copy() for k in names})
        move = brain.act(now)
        if brain.steps[brain.i].name == "Lift":
            break
        if move.grip and not close:
            gap = open_gap(arm)
        tick(close if move.grip else None, move.pos, move.grip, move.speed)
    else:
        raise RuntimeError("The hand never started the lift.")
    goal = arm.tcp() + [0, 0, 0.15]
    for into, seconds in ((lift, 0.8), (hold, 3)):
        for _ in range(round(seconds / run.TICK)):
            tick(into, goal, 1)
    return np.array(close), np.array(lift), np.array(hold), d.body("block").xpos[2] - 0.02, gap


if __name__ == "__main__":
    bodies = [a for a in sys.argv[1:] if a in BODIES] or ["panda"]
    sims = [a for a in sys.argv[1:] if a in SIMS] or list(SIMS)
    print(f"Gripper settings {GRIPPERS}. Simulated pick of a free 40 mm, 100 g block, friction 0.8.")
    print(f"{'Arm':<14} {'Simulator':<9} {'Close ms':>8}     mm/s   Peak N    Low N   Hold N  Rise mm  Flags")
    for body in bodies:
        for kind in sims:
            try:
                values, flags = summary(*trace(body, kind))
            except Exception as e:
                values, flags = f"   {e}", ""
            print(f"{BODIES[body]['name']:<14} {SIMS[kind]['name']:<9} {values}  {flags}".rstrip(), flush=True)
