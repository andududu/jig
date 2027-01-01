"""Measure the simulated squeeze on a free block. Run with python -m engine.hands.

We set each adjustable grip to the middle of the maker’s force range and keep the old setting
when the maker gives no figure.
"""
import argparse
from unittest.mock import patch

import mujoco
import numpy as np

from . import limits, run
from .bodies import BODIES

# Grip controls in bodies.py. Motor limits below are calibrated on the 40 mm test block.
# Panda: the third number in squeeze is the combined limit, twice the requested N per side.
# Robotiq 2F-85 (UR5e, Gen3, iiwa): ROBOTIQ["most"] limits closing torque. 14.16 gives 127.5 N per side.
# xArm: most sets the motor limit. 3.2 gives about 32 N per side.
# ALOHA: squeeze_n sets the per-side limit in N on both hands.
# Every other hand (small arms, humanoids, Allegro, LEAP): no maker's range, so the setting is ours. bodies._squeeze makes
# the hand's motors pull that many times as hard; what each presses with was measured in the simulator.

# Published figures are kept in their original units. The sources do not all
# define a grip force per finger, and a motor speed is not a closing speed.
ROBOTIQ = ("2F-85", "20–235 N", "20–150 mm/s per finger")
SHEETS = {
    "panda": ("Panda", "30–70 N continuous", "50 mm/s per finger"),
    "ur5e": ROBOTIQ, "gen3": ROBOTIQ, "iiwa": ROBOTIQ,
    "xarm7": ("xArm", "30 N max", "1000–5000 setting"),
    "aloha": ("ALOHA 2", "27.9 N at tip", "unknown"),
    "so100": ("SO-ARM100", "unknown", "unknown"),
    "g1": ("G1", "unknown", "unknown"),
    "dg5f": ("UR5e DG-5F-M", "0.4 Nm rated per joint", "75 rpm unloaded"),
    "allegro": ("Allegro V3", "unknown", "unknown"),
}
SOURCES = """
Maker figures
Panda — Franka Hand manual, p. 12
https://download.franka.de/documents/220010_Product%20Manual%20Franka%20Hand_1.0_EN.pdf#page=12
2F-85 — Robotiq 2F-85 & 2F-140 instruction manual, mechanical specifications
https://assets.robotiq.com/website-assets/support_documents/document/2F-85_2F-140_TM_InstructionManual_20190206.pdf#page=102
xArm — UFACTORY gripper specifications and manual §3.1. No speed in mm/s found.
https://www.ufactory.cc/wp-content/uploads/2023/11/xArm-Gripper-User-Manual-V2.2.0.pdf#page=34
https://www.ufactory.cc/wp-content/uploads/2023/05/xArm-User-Manual-V2.0.0.pdf#page=63
ALOHA 2 — the designers measured closing force at the follower tips, Fig. 4
https://aloha-2.github.io/assets/aloha2.pdf#page=5
Unknown means no comparable maker figure found for this grip.
For comparison we treat a grip rating as the force between the jaws.
The manuals do not all say whether they add both finger forces."""


def forces(arm, block, axis):
    """Normal force on opposing block faces, grouping fingers on the same side."""
    pair = [0., 0.]
    force = np.empty(6)
    for i, c in enumerate(arm.d.contact):
        if c.geom1 == block and c.geom2 in arm.robot_geoms:
            sign = 1
        elif c.geom2 == block and c.geom1 in arm.robot_geoms:
            sign = -1
        else:
            continue
        normal = sign * (c.frame[:3] @ axis)
        if abs(normal) > 0.7:
            mujoco.mj_contactForce(arm.m, arm.d, i, force)
            pair[int(normal > 0)] += abs(normal) * force[0]
    return pair


def open_gap(arm):
    """Distance in mm between the innermost pad faces on the parallel hands."""
    axis = arm.d.site_xmat[arm.site].reshape(3, 3)[:, 1]

    def inside(g):
        center = abs((arm.d.geom_xpos[g] - arm.tcp()) @ axis)
        extent = abs(axis @ arm.d.geom_xmat[g].reshape(3, 3)) @ arm.m.geom_size[g]
        return center - extent

    pads = limits.pads(arm)
    if all(pads):
        return 1000 * sum(min(map(inside, side)) for side in pads)


def trace(body):
    with limits.slot():
        task, arm = limits.scene(body, "tray", size=40, mass=100, grip=0.8)
        d = arm.d
        block = arm.m.body("block").geomadr[0]
        brain = run.make("watch", task, task.usual())
        faces = d.geom_xmat[block].reshape(3, 3)
        axis = faces[:, 0 if body in ("allegro", "g1", "dg5f") else 1]
        close, lift, hold = [], [], []
        phase = close
        names = task.usual()
        gap = None

        def sample(data):
            phase.append(forces(arm, block, axis))

        for _ in range(round(10 / run.TICK)):
            now = run.Now(d.time, arm.tcp(), {k: d.body(k).xpos.copy() for k in names})
            move = brain.act(now)
            if brain.steps[brain.i].name == "Lift":
                break
            if move.grip and not close:
                gap = open_gap(arm)
            limits.tick(arm, move.pos, move.grip, move.speed, observe=sample if move.grip else None)
        else:
            raise RuntimeError("The hand never started the lift.")

        goal = arm.tcp() + [0, 0, 0.15]
        for phase, seconds in ((lift, 0.8), (hold, 3)):
            for _ in range(round(seconds / run.TICK)):
                limits.tick(arm, goal, grip=1, observe=sample)
        return np.array(close), np.array(lift), np.array(hold), d.body("block").xpos[2] - 0.02, gap


def previous(body):
    """Rebuild the same scene with the old drive settings, leaving other joints alone."""
    row = BODIES[body].copy()
    if "hand" in row:
        row["hand"] = row["hand"].copy()
    hand = row.get("hand", row)
    for key in ("closing", "damping", "squeeze_n", "most"):
        hand.pop(key, None)
    if body == "panda":
        row["squeeze"] = (2000, 60, 70)
    elif body == "xarm7":
        row.update(most=5.0, hinge=0.5)
    with patch.dict(BODIES, {body: row}):
        return trace(body)


def summary(close, lift, hold, height, gap):
    touch = np.flatnonzero(close.min(axis=1) > 0)
    seconds = (touch[0] + 1) * run.DT if touch.size else None
    ms = f"{seconds * 1000:.1f}" if seconds else "miss"
    speed = f"{(gap - 40) / (2 * seconds):.1f}" if gap is not None and seconds else "—"
    peak, low = close.max(), lift.min()
    steady = hold[-round(0.2 / run.DT):].mean()
    flags = []
    if height < 0.13 or hold.min() <= 0:
        flags.append("lost grip")
    if peak > 1.5 * steady:
        flags.append("spike")
    if low < 0.5 * steady:
        flags.append("dip")
    return f"{ms:>8} {speed:>8} {peak:8.1f} {low:8.1f} {steady:8.1f} {height*1000:8.1f}", ", ".join(flags)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arms", nargs="*", help="Arm names, e.g. panda xarm7. Defaults to all.")
    args = parser.parse_args()
    for body in args.arms:
        if body not in BODIES:
            parser.error("Choose from " + ", ".join(BODIES))
    print("MuJoCo simulation on a free 40 mm, 100 g block, friction 0.8. Lift 150 mm and hold for 3 s.")
    print("Close time ends when both sides press. Peak is the highest side force during closing.")
    print("Speed estimates average travel per finger to contact from the measured gap. Only paired flat pads are compared.")
    print("All rows use the block’s friction, including its 10 mm twist setting. The pad settings have lower priority.")
    print("Low is the weakest side during the lift. Hold averages both sides over the last 0.2 s.")
    print("Spike means above 1.5 times hold. Dip means below half. Rise is the final block height gain.")
    print("ALOHA uses its left hand. Allegro and G1 pinch with two fingers against the thumb.\n")
    print(f"{'Arm / hand':<23} {'Setup':<6} {'Close ms':>8}     mm/s   Peak N    Low N   Hold N  Rise mm  "
          f"{'Maker grip':<19} {'Maker speed':<23} Flags")
    for body in args.arms or BODIES:
        hand, force, speed = SHEETS[body]
        label = BODIES[body]["name"] + " / " + hand if hand == "2F-85" else hand
        for setup, test in (("Before", previous), ("After", trace)):
            values, flags = summary(*test(body))
            print(f"{label:<23} {setup:<6} {values}  {force:<19} {speed:<23} {flags}".rstrip(), flush=True)
    if "gen3" in (args.arms or BODIES):
        print("\nIn a separate test, the Kinova Gen3 inserted the peg in 0 of 4 runs with the old grip and 4 of 4 with the stronger grip.")
        print("Only the grip force changed. The arm lowered the peg at the same speed in both tests.")
    print(SOURCES)


if __name__ == "__main__":
    main()
