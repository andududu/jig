"""The scanned clamp (YCB 050) in its job: cut in two at its hinge, with a spring of ours."""
import unittest

import mujoco
import numpy as np

from . import props
from . import run as R
from .tasks.clamp import JAW, READY, USE, USUAL

NAME = "clamp_ycb_050"


def built(**settings):
    _, m, _ = R.build(R.clean(dict(body="panda", brain="watch", task="clamp", settings=dict(dict(shift=0), **settings))))
    return m, mujoco.MjData(m)


def run(body="panda", brain="watch", **settings):
    return R.run(R.clean(dict(body=body, brain=brain, task="clamp", seed=0, settings=dict(dict(shift=0), **settings))), record=False)


class RealClamp(unittest.TestCase):
    def test_the_halves_make_up_the_scan_and_its_weight(self):
        a = props.shape(NAME)
        seen = np.vstack([v for k, v in a.items() if k.endswith("_v")])
        np.testing.assert_allclose(np.sort(np.ptp(seen, axis=0) * 1000), (26.0, 77.3, 84.7), atol=0.6)       # along the clamp's own directions, not the scan's
        m, _ = built()
        self.assertAlmostEqual(1000 * sum(float(m.body(n).mass[0]) for n in ("clamp", "wing", "pin", "near_jaw", "far_jaw")), 59, places=2)

    def test_the_halves_mirror_each_other(self):
        a = props.shape(NAME)
        near, far = a["near_v"] * [1, -1, 1], a["far_v"]
        for x in np.arange(-0.035, 0.030, 0.005):
            widest = [v[abs(v[:, 0] - x) < 0.0025][:, 1].max() for v in (near, far)]
            self.assertLess(abs(widest[0] - widest[1]), 0.0012, f"at {1000 * x:.0f} mm")

    def test_the_spring_presses_with_the_force_that_is_set(self):
        for rating in (20, 50):
            m, d = built(rating=rating)
            d.joint("hinge").qpos[0] = USUAL
            mujoco.mj_forward(m, d)
            self.assertAlmostEqual(-float(d.joint("hinge").qfrc_passive[0]) / JAW, rating, delta=0.01 * rating)
            d.joint("hinge").qpos[0] = 0
            mujoco.mj_forward(m, d)
            self.assertAlmostEqual(-float(d.joint("hinge").qfrc_passive[0]) / JAW, rating * READY / (READY + USUAL), delta=0.01 * rating)

    def test_it_goes_on_when_the_arm_sees_the_board_and_not_when_it_never_looks(self):
        self.assertTrue(run()["passed"])
        self.assertTrue(run("ur5e")["passed"])      # the made-up clamp tipped in this hand, 0 of 20
        self.assertFalse(run(brain="routine", shift=60)["passed"])

    def test_a_finger_holds_the_handle_no_firmer_than_a_measured_one(self):
        """With 10 mm of resistance to turning at each touch the clamp sat straighter than a real hand may hold it, with none it sank by 30 degrees (1 January 2027)."""
        m, _ = built()
        held = [float(t) for a, b, t in zip(m.pair_geom1, m.pair_geom2, m.pair_friction[:, 2]) if any(m.body(m.geom_bodyid[g]).name in ("clamp", "wing") for g in (a, b))]
        self.assertTrue(held and max(held) < 0.00061, held[:3])

    def test_a_gripper_much_narrower_than_the_handles_does_not_get_round_them(self):
        """The PiPER opens 70 mm and slips down round the 77 mm. That hangs on how the fingers meet the handles, so it isn't tested either way."""
        self.assertGreater(2000 * USE["handle"][1], 1000 * R.BODIES["koch"]["opening"][0] + 10)
        self.assertFalse(run("koch")["passed"])


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
