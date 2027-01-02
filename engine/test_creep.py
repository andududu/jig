"""A part that friction holds must stay put under a push it can hold.

MuJoCo's friction in a joint gives way slowly: at half its resistance a sealed lid turned 25 degrees in a second (30 December 2026),
so a robot could have opened it just by holding on. The limit was set before anything was repaired: pushed with half its resistance for
one second, a part moves at most 1 degree or 0.1 mm, at every value its setting allows."""
import re
import unittest
from pathlib import Path

import mujoco
import numpy as np

from . import run as R

DEGREES, MM = 1.0, 0.1
# Job -> the settings that say how hard a part is to move. Each is tried at its usual value and at both ends of its range.
HELD = dict(bolt=("drag",), cap=("tight",), crank=("drag", "pin"), door=("drag",), drawer=("drag", "load"), jar=("tight",), loosejar=("tight",),
            key=("stiff",), knob=("drag",), nut=("drag",), plug=("force",), pushturn=("drag",))


def scene(task, settings):
    config = R.clean(dict(body="duo" if task == "loosejar" else "panda", brain="watch", task=task, seed=0, settings=dict(shift=0, **settings)))
    job, m, _ = R.build(config)
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    R.put_in_place(m, d, job, config["settings"])
    mujoco.mj_forward(m, d)
    return m, d


def creeps(m, start):
    """(joint, its friction, how far it goes in a second at half of that, unit, limit) for every part of the job that friction holds."""
    for j in range(m.njnt):
        a, q, name = m.jnt_dofadr[j], m.jnt_qposadr[j], m.joint(j).name
        if m.jnt_type[j] < 2 or not m.dof_frictionloss[a] or (m.body(m.jnt_bodyid[j]).name or "").startswith(("r_", "l_")):
            continue
        ends = []
        for share in (0, 0.5, -0.5):
            d = mujoco.MjData(m)
            d.qpos[:], d.ctrl[:] = start.qpos, start.ctrl
            d.qfrc_applied[a] = share * m.dof_frictionloss[a]
            for _ in range(round(1 / m.opt.timestep)):
                mujoco.mj_step(m, d)
            ends.append(d.qpos[q])
        far = max(abs(ends[1] - ends[0]), abs(ends[2] - ends[0]))      # without what it does unpushed
        turns = m.jnt_type[j] == mujoco.mjtJoint.mjJNT_HINGE
        yield name, float(m.dof_frictionloss[a]), float(np.degrees(far) if turns else far * 1000), "degrees" if turns else "mm", DEGREES if turns else MM


# A nudge (30 December 2026, written before any part but the nail was measured): set moving at 0.2 m/s where a hand or a tool
# touches it and left alone, a part goes at most this much farther than by hand. Stopping shorter is no fault.
NUDGE = 0.2
AGAIN = ()        # what is hit again and again, where the error adds up: at most 10 percent farther, and less than 0.02 mm doesn't count
RADIUS = dict(jar=0.025, loosejar=0.025, knob=0.024, key=0.027, nut=0.015, pushturn=0.016, door=0.25, pin=0.009)      # m from the axis


def slides(task, m, start, settings):
    """(joint, how far by hand, how far in Jig at the worst, unit, how far it may go) for every part of the job that friction holds."""
    for j in range(m.njnt):
        a, q, name = m.jnt_dofadr[j], m.jnt_qposadr[j], m.joint(j).name
        if m.jnt_type[j] < 2 or not m.dof_frictionloss[a] or (m.body(m.jnt_bodyid[j]).name or "").startswith(("r_", "l_")):
            continue
        turns = m.jnt_type[j] == mujoco.mjtJoint.mjJNT_HINGE
        radius = 1 if not turns else RADIUS.get(name) or RADIUS.get(task) or settings.get("radius", 80) / 1000       # the crank by its handle
        d = mujoco.MjData(m)
        d.qpos[:] = start.qpos
        mujoco.mj_forward(m, d)
        one, moves = np.zeros((1, m.nv)), np.zeros((1, m.nv))
        one[0, a] = 1
        mujoco.mj_mulM(m, d, moves[0], one[0])       # everything that is carried along weighs too: the drawer's handle hangs on a spring of its own
        inertia, damping, down = moves[0, a], m.dof_damping[a], -d.qfrc_bias[a]
        unit = np.degrees(1) if turns else 1000
        for way in (1, -1):
            v, held = NUDGE / radius, m.dof_frictionloss[a] - way * down        # its weight helps it on or holds it back
            hand = inertia / damping * (v - held / damping * np.log1p(damping * v / held)) if damping else inertia * v * v / (2 * held)
            ends = []
            for speed in (way * v, 0):
                d = mujoco.MjData(m)
                d.qpos[:], d.ctrl[:], d.qvel[a] = start.qpos, start.ctrl, speed
                for _ in range(round(0.5 / m.opt.timestep)):
                    mujoco.mj_step(m, d)
                ends.append(d.qpos[q])
            may = max(1.1 * hand, hand + 0.00002) if task in AGAIN else hand + (np.radians(DEGREES) if turns else MM / 1000)
            yield name, way, hand * unit, way * (ends[0] - ends[1]) * unit, "degrees" if turns else "mm", may * unit


class Creep(unittest.TestCase):

    def part(self, jobs):
        for task in jobs:
            fields = {f[0]: f for f in R.TASKS[task].FIELDS}
            tried = [{}] + [{key: value} for key in HELD[task] for value in fields[key][3:5]]
            for settings in tried:
                with self.subTest(task=task, **settings):
                    for name, held, far, unit, most in creeps(*scene(task, settings)):
                        print(f"{task:9s} {str(settings):18s} {name:8s} held by {held:7.3f}: {far:8.3f} {unit}{'' if far <= most else '   TOO FAR'}", flush=True)
                        self.assertLessEqual(far, most, (task, settings, name))

    def test_first_half(self):
        self.part(sorted(HELD)[:6])

    def test_second_half(self):
        self.part(sorted(HELD)[6:])


    def nudged(self, jobs):
        for task in jobs:
            fields = {f[0]: f for f in R.TASKS[task].FIELDS}
            for settings in [{}] + [{key: value} for key in HELD[task] for value in fields[key][3:5]]:
                with self.subTest(task=task, **settings):
                    m, d = scene(task, settings)
                    for step in (m.opt.timestep,):
                        m.opt.timestep = step
                        for name, way, hand, far, unit, may in slides(task, m, d, settings):
                            print(f"{task:9s} {str(settings):18s} {name:8s} {'+' if way > 0 else '-'} steps {step * 1000:.1f} ms, by hand {hand:8.4f}, in Jig {far:8.4f} {unit}, may {may:8.4f}{'' if far <= may else '   TOO FAR'}", flush=True)
                            self.assertLessEqual(far, may, (task, settings, name, way, step))

    def test_nudged_first_half(self):
        self.nudged(sorted(HELD)[:7])

    def test_nudged_second_half(self):
        self.nudged(sorted(HELD)[7:])


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
