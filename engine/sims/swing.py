"""Release the simulated mug on the peg without a hand. Run python -B -m engine.sims.swing.

Each column is the peak speed of the mug origin in a half second, in mm/s.
The second row removes rolling friction from the peg alone, keeping sliding and twisting.
"""
import mujoco
import numpy as np

from ..run import Arm, build, clean
from . import make


def swing(kind, rolling=True):
    task, m, info = build(clean(dict(body="panda", brain="watch", task="mug", settings=dict(shift=0))))
    if not rolling:
        m.geom_condim[m.geom("peg").id] = 4
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    Arm(m, d, info, (0.42, 0., 0.28))
    # Same pose as the lowering target.
    rack = d.body("rack")
    from ..tasks.mug import USE
    centre, height = USE["peg_target"]
    mug = d.joint("mug")
    mug.qpos[:3] = rack.xpos + rack.xmat.reshape(3, 3) @ [-centre, -0.08, -height - USE["lower"]]
    mug.qpos[3:] = rack.xquat
    mug.qvel[:] = 0
    mujoco.mj_forward(m, d)
    sim = make(kind, m, d)
    peaks = []
    for _ in range(8):
        peak = 0.
        for _ in range(round(0.5 / m.opt.timestep)):
            sim.step()
            peak = max(peak, task.speed(d, "mug"))
        peaks.append(peak)
    return peaks


if __name__ == "__main__":
    print(f"{'Seconds since release':26}" + "".join(f"{t:7.1f}" for t in np.arange(.5, 4.1, .5)))
    for kind, rolling in [("mujoco", True), ("mujoco", False), ("drake", True), ("bullet", True)]:
        label = kind if rolling else "mujoco without rolling"
        print(f"{label:26}" + "".join(f"{p:7.1f}" for p in swing(kind, rolling)), flush=True)
