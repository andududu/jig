"""Challenge the real verdict with manufactured poses, without calling the routine."""
import base64
import json
import unittest

import mujoco
import numpy as np

from . import props
from .run import build, clean, grade
from .sims import MuJoCo
from .tasks.nut import BOLT, HALF, NUT, PITCH, SITS

PRACTICE = dict(body="panda", task="nut", brain="watch", seed=77, settings=dict(shift=13.75))


def built(**settings):
    _, m, _ = build(clean(dict(PRACTICE, settings=dict(PRACTICE["settings"], **settings))))
    return m, mujoco.MjData(m)


class TheRealThing(unittest.TestCase):
    def test_the_sizes_are_the_makers(self):
        nut, bolt = props.shape(NUT)["nut_v"] * 1000, props.shape(BOLT)["bolt_v"] * 1000
        across = lambda v, a: np.ptp(v[:, :2] @ [np.cos(a), np.sin(a)])
        self.assertAlmostEqual(min(across(nut, a) for a in np.radians(range(0, 180, 30))), 30, delta=0.05)      # DIN 6330-M20-B
        self.assertAlmostEqual(np.ptp(nut[:, 2]), 30, delta=0.05)
        self.assertAlmostEqual(np.ptp(bolt[:, 2]), 80 + 14, delta=0.05)      # DIN 787-22-M20-80: its length is counted without the head
        self.assertAlmostEqual(PITCH * 1000, 2.5)

    def test_the_weights_are_steel(self):
        m, _ = built()
        self.assertAlmostEqual(float(m.body("nut").mass[0]) * 1000, 113.1, delta=0.1)


class NutTest(unittest.TestCase):
    def setUp(self):
        self.task, self.m, _ = build(clean(PRACTICE))
        self.d = mujoco.MjData(self.m)
        self.task.sim = MuJoCo(self.m, self.d)
        self.rows = []

    def pose(self, turn, down, tilt=0, held=False, guide=None):
        """The nut turned clockwise by so many degrees, so many mm below the place where it only sits on the bolt's end."""
        d, m = self.d, self.m
        d.joint("turn").qpos[0] = -np.radians(turn if guide is None else guide)
        d.joint("rise").qpos[0] = -down / 1000
        p = d.joint("nut").qpos
        p[:3] = m.body("bolt").pos + [0, 0, HALF - SITS - down / 1000]
        mujoco.mju_euler2Quat(p[3:], np.radians([0., tilt, -turn]), "xyz")
        mujoco.mj_forward(m, d)
        if held:
            finger = next(i for i, b in enumerate(m.geom_bodyid) if m.body(b).name.startswith("r_"))
            self.task.sim.contacts = lambda: [(finger, m.body("nut").geomadr[0], 3.)]
        self.rows.append(dict(t=len(self.rows) / 50, **self.task.measure(m, d)))

    def failed(self):
        return {c["key"] for c in grade(self.rows, self.task.checks(), self.task.HOLD) if not c["passed"]}

    def threaded(self):
        for turn in range(0, 361, 4):
            self.pose(turn, 2.5 * turn / 360)

    def test_turn_and_release(self):
        self.threaded()
        for _ in range(26):
            self.pose(360, 2.5)
        self.assertFalse(self.failed())

    def test_only_set_on_the_end(self):
        for _ in range(26):
            self.pose(0, 0)
        self.assertEqual(self.failed(), {"angle", "down"})

    def test_crooked_on_the_end(self):
        for _ in range(26):
            self.pose(0, 0, tilt=15)
        self.assertTrue({"lean", "down", "angle", "released"} <= self.failed())

    def test_pushed_down_without_turning(self):
        for turn in range(0, 361, 4):
            self.pose(0, 2.5 * turn / 360, guide=turn)
        for _ in range(26):
            self.pose(0, 2.5, guide=360)
        self.assertEqual(self.failed(), {"angle"})

    def test_a_push_does_not_move_it_along_the_thread(self):
        self.pose(0, 0)
        # Press straight down with 10 N, no external torque, for one second.
        self.d.xfrc_applied[self.m.body("nut").id, 2] = -10
        for tick in range(50):
            mujoco.mj_step(self.m, self.d, nstep=40)
            self.rows.append(dict(t=(tick + 1) / 50, **self.task.measure(self.m, self.d)))
        self.assertTrue({"down", "angle"} <= self.failed())
        self.assertLess(self.rows[-1]["down"], 0.5)

    def test_held_at_the_end(self):
        self.threaded()
        for _ in range(26):
            self.pose(360, 2.5, held=True)
        self.assertEqual(self.failed(), {"released"})

    def test_turned_in_the_air_first(self):
        for turn in range(0, 361, 4):
            self.pose(turn, -80, guide=0)
        for _ in range(26):
            self.pose(360, 0, guide=0)
        self.assertEqual(self.failed(), {"angle", "down"})

    def test_unwinding_loses_credit(self):
        self.threaded()
        for turn in range(360, 179, -4):
            self.pose(turn, 2.5 * turn / 360)
        for _ in range(26):
            self.pose(180, 1.25)
        self.assertEqual(self.failed(), {"angle", "down"})


class NutIntegration(unittest.TestCase):
    def test_form_replay_and_export(self):
        from . import check_job, job
        from .record import episode
        from .run import catalog, spreadsheet

        items = catalog()["tasks"]
        item = items["nut"]
        self.assertIn("cannot jam", item["model_limit"])
        self.assertNotIn("model_limit", items["jar"])
        self.assertEqual([s["key"] for s in item["own"]], ["drag", "grip"])
        config = clean(PRACTICE)
        self.assertTrue(any(p["kind"] == "unknown" for p in check_job.check(config)))
        self.assertEqual(clean(job.read(job.write(config)).config())["settings"], config["settings"])
        e = episode(config, record=True)
        self.assertEqual(e["names"], ["nut", "bolt"])
        r = e["result"]
        self.assertTrue(r["passed"], r["why"])
        head, *rows = spreadsheet(dict(r, id="practice"))
        self.assertIn("angle_degrees", head)
        self.assertIn("down_mm", head)
        self.assertEqual(len(rows), len(e["t"]))
        self.assertEqual(len(rows[-1]), len(head))
        poses = np.frombuffer(base64.b64decode(r["poses"]), np.float32).reshape(r["frames"], -1, 7)
        _, m, _ = build(config)
        self.assertEqual(poses.shape[1], m.nbody)
        self.assertTrue(np.isfinite(poses).all())
        self.assertTrue(json.dumps(r, allow_nan=False))
        at = 1000 * (poses[-1, m.body("nut").id, :3] - poses[-1, m.body("bolt").id, :3])
        self.assertLess(np.linalg.norm(at[:2]), 1)
        self.assertAlmostEqual(float(at[2]), 1000 * (HALF - SITS) - 2.5, delta=0.3)      # one turn further down

    def test_it_misses_a_bolt_that_moved_when_it_never_looks(self):
        from .run import run
        self.assertFalse(run(clean(dict(PRACTICE, brain="routine", settings=dict(shift=40))), record=False)["passed"])

    def test_both_starts_move(self):
        from .run import scene

        _, m, _ = build(clean(PRACTICE))
        def first(shift):
            s = scene(dict(PRACTICE, settings=dict(shift=shift)))
            poses = np.frombuffer(base64.b64decode(s["poses"]), np.float32).reshape(-1, 7)
            return poses[[m.body(k).id for k in ("nut", "bolt")], 1]
        np.testing.assert_allclose(first(13.75) - first(-13.75), [0.0275, -0.01375], atol=1e-7)

    def test_start_clear_on_each_arm(self):
        from .bodies import Arm
        from .run import _place
        from .sims.table import starts

        for body in ("panda", "ur5e", "xarm7"):
            for seed, settings in enumerate(starts("nut")):
                with self.subTest(body=body, seed=seed):
                    task, m, info = build(clean(dict(PRACTICE, body=body, seed=seed, settings=settings)))
                    d = mujoco.MjData(m)
                    mujoco.mj_forward(m, d)
                    _place(m, d, task.MOVES, np.array([0, settings["shift"] / 1000, 0]))
                    arm = Arm(m, d, info, (0.42, 0, 0.28))
                    parts = {m.body(k).id for k in ("nut", "bolt", "guide")}
                    self.assertFalse(any(g in arm.robot_geoms and m.geom_bodyid[h] in parts
                                         for a, b in d.contact.geom for g, h in ((a, b), (b, a))))


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)
