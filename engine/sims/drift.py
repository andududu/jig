"""How far a held block moves in the fingers while the arm carries it, in each simulator.

    python -B -m engine.sims.drift panda            every simulator installed here
    python -B -m engine.sims.drift ur5e mujoco drake

The tray job from its usual start. The block's place is read against the hand (the last link before the
fingers) once the gripper has closed and again just before it opens. Drift is the distance between the two, in mm,
with its sideways (across the fingers), forward and vertical parts in the hand's own directions. Simulated.
"""
import base64
import sys

import mujoco
import numpy as np

from ..run import BODIES, build, clean, run
from . import SIMS


def drift(body, kind):
    config = dict(body=body, brain="watch", task="tray", settings=dict(shift=0))
    _, m, info = build(clean(dict(config)))
    site = m.site(info["site"]) if "site" in info else None
    hand = site.bodyid[0] if site is not None else m.body("r_hand").id
    block = m.body("block").id
    r = run(dict(config, sim=kind), record=True)
    poses = np.frombuffer(base64.b64decode(r["poses"]), np.float32).reshape(r["frames"], -1, 7).astype(float)
    starts = {name: t for t, name in r["steps"]}

    def held(t):
        p = poses[min(round(t * r["fps"]), r["frames"] - 1)]
        turn = np.zeros(9)
        mujoco.mju_quat2Mat(turn, p[hand, 3:])
        return turn.reshape(3, 3).T @ (p[block, :3] - p[hand, :3])

    a, b = held(starts["Lift"]), held(starts["Let go"] - 1 / r["fps"])
    return r["passed"], 1000 * (b - a)


if __name__ == "__main__":
    bodies = [a for a in sys.argv[1:] if a in BODIES] or ["panda"]
    sims = [a for a in sys.argv[1:] if a in SIMS] or list(SIMS)
    print("Simulated tray job. Movement of the held block against the hand between closing and opening, mm.")
    print(f"{'Arm':<14} {'Simulator':<9} {'drift':>6}   parts in the hand's directions   job")
    for body in bodies:
        for kind in sims:
            try:
                passed, d = drift(body, kind)
                print(f"{BODIES[body]['name']:<14} {SIMS[kind]['name']:<9} {np.linalg.norm(d):6.2f}   "
                      f"{d[0]:6.2f} {d[1]:6.2f} {d[2]:6.2f}            {'pass' if passed else 'fail'}", flush=True)
            except Exception as e:
                print(f"{BODIES[body]['name']:<14} {SIMS[kind]['name']:<9} {e}", flush=True)
