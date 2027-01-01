"""Close the simulated fingers on a fixed 40 mm cube. Run with python -m engine.sims.squeeze panda [drake|bullet].

Gap is the narrowest opening between the pads along the closing axis. Force is the sum of
normal contact forces on each side of the cube. These are simulated loads on a fixed block,
not measurements of a real gripper or a prediction of how much it can lift.
"""
import argparse

import mujoco
import numpy as np

from ..run import Arm, build, clean
from . import make


def squeeze(body, kind):
    start = (0.42, 0, 0.28)

    def fixture(scene):
        scene.delete(scene.joint("block"))
        scene.body("block").pos = start

    _, m, info = build(clean(dict(body=body, task="tray", brain="watch", settings=dict(size=40))), dress=fixture)
    d = mujoco.MjData(m)
    arm = Arm(m, d, info, start)
    block = m.body("block").geomadr[0]
    if body == "panda":
        # The Panda starts shut. Open both slides before inserting the cube.
        for name in ("r_finger_joint1", "r_finger_joint2"):
            d.joint(name).qpos[0] = m.joint(name).range[1]
        mujoco.mj_forward(m, d)
        # The pad boxes have no names. The other finger shapes are meshes.
        pads = [[g for g in arm.robot_geoms if m.geom_bodyid[g] == m.body(f"r_{side}_finger").id
                 and m.geom_type[g] == mujoco.mjtGeom.mjGEOM_BOX] for side in ("left", "right")]
    else:
        pads = [[g for g in arm.robot_geoms if side in m.geom(g).name and "pad" in m.geom(g).name]
                for side in ("left", "right")]
    left, right = [d.geom_xpos[group].mean(axis=0) for group in pads]
    axis = (left - right) / np.linalg.norm(left - right)
    sim = make(kind, m, d)
    d.ctrl[arm.grip] = info["close"]
    # Read pad poses from a separate copy so measuring never changes the next step.
    pose = mujoco.MjData(m)
    for ms in (0, 20, 40, 60, 80, 100, 150, 200, 250, 300, 400, 500, 600, 800, 1000):
        while d.time < ms / 1000 - m.opt.timestep / 2:
            sim.step()
        pose.qpos[:] = d.qpos
        mujoco.mj_fwdPosition(m, pose)
        contacts = sim.contacts()
        gap, forces = 0, []
        for group, sign in zip(pads, (1, -1)):
            # Project each box onto the closing axis, including tilt as the linkage turns.
            gap += min(sign * (pose.geom_xpos[g] @ axis) - m.geom_size[g] @ abs(axis @ pose.geom_xmat[g].reshape(3, 3))
                       for g in group)
            forces.append(sum(n for a, b, n in contacts if (a == block and b in group) or (b == block and a in group)))
        yield ms, gap * 1000, *forces


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("body", choices=("panda", "ur5e", "gen3", "iiwa", "xarm7"))
    parser.add_argument("sim", nargs="?", choices=("drake", "bullet"), default="drake")
    args = parser.parse_args()
    body = args.body
    print(f"{body} closing on a fixed 40 mm cube in simulation")
    print("          MuJoCo                      ", "Drake" if args.sim == "drake" else "PyBullet")
    print("  ms   gap mm  left N  right N      gap mm  left N  right N")
    a, b = [list(squeeze(body, kind)) for kind in ("mujoco", args.sim)]
    for (ms, *first), (_, *second) in zip(a, b):
        print(f"{ms:4d} " + "    ".join(" ".join(f"{n:7.2f}" for n in row) for row in (first, second)))
