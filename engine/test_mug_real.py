"""The real YCB mug has a hollow cup and a loop that must actually surround the peg."""
import unittest

import mujoco
import numpy as np

from . import props, run as R
from .tasks.mug import PRODUCT, USE, inside


class RealMug(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config = R.clean(dict(body="panda", brain="watch", task="mug", seed=0, settings=dict(shift=0)))
        cls.task, cls.m, _ = R.build(config)

    def test_rest_weight_and_open_top(self):
        m = self.m
        d = mujoco.MjData(m)
        self.assertAlmostEqual(m.body("mug").mass[0], 0.118, places=6)
        self.assertGreater(m.body("mug").ipos[0], 0)  # handle side
        shape = props.shape(PRODUCT)
        np.testing.assert_allclose(np.ptp(shape["mug_v"], axis=0) * 1000, [117, 93.1, 81.3], atol=0.6)
        for i, kind in enumerate(shape["touch_names"]):
            piece = shape[f"touch_{i}"]
            if kind == "base":
                self.assertLess(piece[:, 2].max(), 0)
            else:
                # A vertical finger at the centre passes freely through every non-base piece.
                axis = piece[:, :2].mean(0)
                self.assertGreater((piece[:, :2] @ axis).min() / np.linalg.norm(axis), 0.015)
        mujoco.mj_step(m, d, nstep=500)
        np.testing.assert_allclose(d.body("mug").xpos, self.task.usual()["mug"], atol=0.001)
        self.assertLess(self.task.speed(d, "mug"), 1)

    def test_peg_clearance_and_actual_loop(self):
        m, task = self.m, self.task
        d = mujoco.MjData(m)
        mujoco.mj_forward(m, d)
        rack = d.body("rack")
        centre, height = USE["peg_target"]
        self.assertTrue(inside(centre, height))
        self.assertFalse(inside(0, 0))
        self.assertFalse(inside(centre, 0.035))
        self.assertAlmostEqual(m.geom("peg").size[0], 0.009)
        mug = d.joint("mug")
        for along in (0.12, 0.11, 0.10, 0.08):
            mug.qpos[:3] = rack.xpos + rack.xmat.reshape(3, 3) @ [-centre, -along, -height]
            mug.qpos[3:] = rack.xquat
            mujoco.mj_forward(m, d)
            self.assertFalse(any(m.geom("peg").id in c.geom for c in d.contact))
        task.sim = R.simulator("mujoco", m, d)
        self.assertAlmostEqual(task.measure(m, d)["depth"], 30)
        # The same depth through the cup or above the loop cannot pass.
        mug.qpos[:3] = rack.xpos + rack.xmat.reshape(3, 3) @ [0, -0.08, 0]
        mujoco.mj_forward(m, d)
        self.assertEqual(task.measure(m, d)["depth"], 0)

    def test_grip_changes_only_the_intended_products(self):
        for value in (None, 0.3, 0.8):
            settings = {} if value is None else {"grip": value}
            c = R.clean(dict(body="panda", brain="watch", task="mug", seed=0, settings=settings))
            task, model, _ = R.build(c)
            for product in task.PRODUCTS:
                self.assertEqual(props.product(product)["use"]["friction"], 0.5)
                geoms = [g for g in range(model.ngeom) if model.geom(g).name.startswith(product + "_")]
                self.assertTrue(geoms)
                np.testing.assert_allclose(model.geom_friction[geoms, 0], 0.5 if value is None else value)
            self.assertAlmostEqual(model.geom("peg").friction[0], 0.9)

    def test_lip_handle_and_adjacent_wall(self):
        from .props._gaps import distances

        def region(p, m):
            x, y, z = (p[..., i] for i in range(3))
            return (z >= 31 - m) | ((x >= 38 - m) & (abs(y) <= 10 + m) & (z >= -31 - m))

        for direction, (gap, point) in distances(props.shape(PRODUCT), "mug", region):
            self.assertLess(gap, 1, (direction, point))

    def test_sheet_balance_and_inertia(self):
        part, = props.product(PRODUCT)["part"]
        body = self.m.body("mug")
        np.testing.assert_allclose(body.ipos, part["com"], atol=1e-8)
        self.assertAlmostEqual(body.ipos[2], -0.00508, delta=0.0003)
        self.assertGreater(body.ipos[0], 0.001)
        self.assertLess(body.ipos[0], 0.012)
        rot = np.empty(9)
        mujoco.mju_quat2Mat(rot, body.iquat)
        tensor = (rot.reshape(3, 3) * body.inertia) @ rot.reshape(3, 3).T
        np.testing.assert_allclose(tensor[[0, 1, 2, 0, 0, 1], [0, 1, 2, 1, 2, 2]], part["inertia"], atol=1e-8)


    @unittest.skipUnless("so101" in R.BODIES, "SO-101 model unavailable")
    def test_the_height_read_is_the_mugs(self):
        run = R.run(dict(body="so101", brain="watch", task="mug", seed=1, settings=dict(shift=60)), record=False)
        self.assertTrue(run["passed"], run["why"])
        self.assertAlmostEqual(run["checks"][1]["got"], run["final_positions_mm"]["mug"][2], delta=1)

    def test_a_shallow_catch_that_hangs_passes(self):
        """It was a run of the SO-101 until 1 January 2027. Without the 10 mm of resistance to turning that arm hangs it deep or not at all."""
        row = dict(t=0, depth=4.6, hanging_centre_z=117)
        self.assertTrue(all(r["passed"] for r in R.grade([row], self.task.checks(), 0.5)))
        self.assertFalse(all(r["passed"] for r in R.grade([dict(row, hanging_centre_z=50)], self.task.checks(), 0.5)))

    def test_height_alone_cannot_change_the_old_verdict(self):
        # At the original depth limit a shallow catch fails regardless
        # of its height. At or above the limit both readings agree.
        old = [("Peg through the loop", "depth", ">=", 7, "mm"),
               ("Still after release", "hanging_centre_z", ">=", 85, "mm")]
        for depth in (0, 1, 4.6, 7, 10):
            for height in (0, 50, 85, 117):
                def verdict(z):
                    row = dict(t=0, depth=depth, hanging_centre_z=z)
                    return all(r["passed"] for r in R.grade([row], old, 0.5))
                self.assertEqual(verdict(height if depth >= 7 else 0), verdict(height))


if __name__ == "__main__":
    unittest.main()
