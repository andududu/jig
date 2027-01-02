"""A full-sized YCB plate, supported on its edge, fits the usual dish rack."""
import unittest
from unittest.mock import patch

import mujoco
import numpy as np

from . import props, run as R
from .tasks.rack import LEAN, PRODUCT, RADIUS, USE


class RealPlate(unittest.TestCase):
    def scene(self, width=36, shift=0):
        config = R.clean(dict(body="panda", brain="watch", task="rack", seed=0, settings=dict(width=width, shift=shift)))
        task, m, _ = R.build(config)
        d = mujoco.MjData(m)
        R.put_in_place(m, d, task, config["settings"])
        mujoco.mj_forward(m, d)
        task.sim = R.simulator("mujoco", m, d)
        return task, m, d

    def test_size_weight_and_rest_on_stand(self):
        task, m, d = self.scene(shift=-60)
        self.assertAlmostEqual(m.body("plate").mass[0], 0.279, places=6)
        v = props.shape(PRODUCT)["plate_v"]
        np.testing.assert_allclose(np.ptp(v, axis=0) * 1000, [260.2, 26.7, 261.1], atol=0.7)
        self.assertLess(abs(m.body("plate").ipos[1]), 0.0134)
        self.assertAlmostEqual(task.height(m, d, "plate"), 0, delta=0.1)
        mujoco.mj_step(m, d, nstep=2000)
        self.assertLess(task.measure(m, d)["lean"], 5)
        self.assertLess(task.speed(d, "plate"), 2)
        self.assertAlmostEqual(d.body("plate").xpos[1], -0.22, delta=0.005)

    def test_ordinary_slot_accepts_the_plate_and_narrow_one_does_not(self):
        for width, fits in ((36, True), (8, False)):
            task, m, d = self.scene(width)
            d.joint("plate").qpos[:3] = d.body("rack").xpos + [0, 0, RADIUS]
            mujoco.mj_forward(m, d)
            result = task.measure(m, d)
            self.assertEqual(result["outside_slot"] <= 0.5, fits)
            self.assertLess(result["resting_height_error"], 0.1)
            contact = [c.dist for c in d.contact if set(m.geom_bodyid[c.geom]) == {m.body("plate").id, m.body("rack").id}]
            self.assertEqual(min(contact, default=0) > -0.0001, fits)

    def test_at_the_lean_limit_only_the_plate_on_the_floor_passes(self):
        task, m, d = self.scene(width=58)
        joint = d.joint("plate")
        half = np.deg2rad(-LEAN) / 2
        joint.qpos[3:] = [np.cos(half), np.sin(half), 0, 0]
        joint.qpos[:3] = d.body("rack").xpos + [0, 0.014, RADIUS]
        mujoco.mj_forward(m, d)
        gap = task.height(m, d, "plate") / 1000 - d.body("rack").xpos[2]
        self.assertGreater(gap, 0.002)
        joint.qpos[2] -= gap
        mujoco.mj_forward(m, d)
        on_floor = task.measure(m, d)
        self.assertAlmostEqual(on_floor["lean"], LEAN)
        self.assertAlmostEqual(on_floor["resting_height_error"], 0, places=4)
        self.assertTrue(all(r["passed"] for r in R.grade([dict(on_floor, t=0)], task.checks(), task.HOLD)), on_floor)

        # Same lean, caught on the near prong 5 mm off the floor. Find
        # first contact with the actual prong, without changing the height.
        joint.qpos[2] += 0.005
        touching, clear = -0.010, 0.014
        for _ in range(20):
            y = (touching + clear) / 2
            joint.qpos[1] = d.body("rack").xpos[1] + y
            mujoco.mj_forward(m, d)
            if any(set(m.geom_bodyid[c.geom]) == {m.body("plate").id, m.body("rack").id} for c in d.contact):
                touching = y
            else:
                clear = y
        joint.qpos[1] = d.body("rack").xpos[1] + touching
        mujoco.mj_forward(m, d)
        self.assertTrue(any(set(m.geom_bodyid[c.geom]) == {m.body("plate").id, m.body("rack").id} for c in d.contact))
        caught = task.measure(m, d)
        self.assertAlmostEqual(caught["resting_height_error"], 5, places=4)
        passed = {r["key"]: r["passed"] for r in R.grade([dict(caught, t=0)], task.checks(), task.HOLD)}
        self.assertFalse(passed["resting_height_error"])

    def test_left_alone_a_plate_in_its_slot_passes_and_one_lying_over_does_not(self):
        """No robot: put into the rack a little askew, let go, 4 s. Slot width, lean and place at the start, where it comes to rest, whether that is in the rack."""
        for width, askew, aside, rest, stands in ((36, -3, 0, 10.3, True), (44, -6, 0.004, 16.7, False), (36, 6, -0.004, 46.7, False)):
            for grip in (0.3, 0.8):
                with self.subTest(width=width, askew=askew, grip=grip):
                    config = R.clean(dict(body="panda", brain="watch", task="rack", seed=0, settings=dict(width=width, grip=grip)))
                    task, m, _ = R.build(config)
                    d = mujoco.MjData(m)
                    R.put_in_place(m, d, task, config["settings"])
                    task.sim = R.simulator("mujoco", m, d)
                    mujoco.mj_forward(m, d)
                    joint, half = d.joint("plate"), np.deg2rad(askew) / 2
                    joint.qpos[3:] = [np.cos(half), np.sin(half), 0, 0]
                    joint.qpos[:3] = d.body("rack").xpos + [0, aside, RADIUS]
                    mujoco.mj_forward(m, d)
                    joint.qpos[2] -= task.height(m, d, "plate") / 1000 - d.body("rack").xpos[2] - 0.0005
                    mujoco.mj_step(m, d, nstep=int(4 / m.opt.timestep))
                    result = task.measure(m, d)
                    self.assertAlmostEqual(result["lean"], rest, delta=0.5)
                    self.assertEqual({r["key"]: r["passed"] for r in R.grade([dict(result, t=0)], task.checks(), task.HOLD)}["lean"], stands)

    def test_grip_changes_only_the_intended_products(self):
        for value in (None, 0.3, 0.8):
            settings = {} if value is None else {"grip": value}
            c = R.clean(dict(body="panda", brain="watch", task="rack", seed=0, settings=settings))
            task, model, _ = R.build(c)
            for product in task.PRODUCTS:
                self.assertEqual(props.product(product)["use"]["friction"], 0.5)
                geoms = [g for g in range(model.ngeom) if model.geom(g).name.startswith(product + "_")]
                self.assertTrue(geoms)
                np.testing.assert_allclose(model.geom_friction[geoms, 0], 0.5 if value is None else value)

    def test_the_hand_tips_to_the_slope_of_the_rim(self):
        """Flat upright fingers turned the whole plate by 17 to 31 degrees as it was lifted. Both ways a hand can be mounted have to tip the same way."""
        for body in ("panda", "gen3", "duo"):
            config = R.clean(dict(body=body, brain="watch", task="rack", seed=0, settings=dict(shift=0)))
            task, m, info = R.build(config)
            d = mujoco.MjData(m)
            mujoco.mj_forward(m, d)
            arm = R.stands(m, d, info, task)
            step = task.steps()[0]
            for _ in range(400):
                arm.command(np.array([0.47, -0.16, 0.36]), step.yaw, 0, 0.4, 0.02, step.tilt)
            along = arm._fk(arm.q)[1][:, 2]       # out through the fingers
            self.assertAlmostEqual(np.degrees(np.arctan2(along[1], -along[2])), USE["pinch_roll"], delta=1, msg=body)

    def test_the_plate_hangs_upright_in_the_hand(self):
        from .tasks.rack import Rack
        leans, was = [], Rack.measure
        def measure(task, m, d):
            got = was(task, m, d)
            leans.append((float(d.time), got["lean"]))
            return got
        with patch.object(Rack, "measure", measure):
            r = R.run(R.clean(dict(body="panda", brain="watch", task="rack", seed=0, settings=dict(shift=0))), False)
        began = {name: t for t, name in r["steps"]}
        self.assertLess(max(x for t, x in leans if began["Carry it over the slot"] <= t <= began["Let go"]), 6)      # 5.04 since the touches no longer resist turning by 10 mm
        self.assertTrue(r["passed"], r["why"])

    def test_edge_grip_and_prongs(self):
        from .props._gaps import distances

        def region(p, m):
            x, z = abs(p[..., 0]), p[..., 2]
            return ((abs(x - 44) < 6 + m) & (z < -42 + m)) | ((x < 18 + m) & (abs(z) > 92 - m))      # the tipped fingers reach 20 mm past the grip

        for direction, (gap, point) in distances(props.shape(PRODUCT), "plate", region):
            self.assertLess(gap, 1, (direction, point))

    def test_sheet_balance(self):
        _, m, _ = self.scene()
        part, = props.product(PRODUCT)["part"]
        body = m.body("plate")
        np.testing.assert_allclose(body.ipos, part["com"], atol=1e-8)
        self.assertAlmostEqual(body.ipos[0], 0, places=6)
        self.assertAlmostEqual(body.ipos[2], 0, places=6)
        np.testing.assert_allclose(np.sort(body.inertia), np.sort(part["inertia"][:3]), atol=1e-8)


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
