"""The real battery (GP GN15A) in the real holder (MPD BCAAPC)."""
import unittest

import mujoco
import numpy as np

from . import props
from . import run as R
from .tasks.battery import C, CLIP, H, HALF, SEAT, SEATED


def built(**settings):
    _, m, _ = R.build(R.clean(dict(body="panda", brain="watch", task="battery", settings=dict(dict(shift=0), **settings))))
    return m, mujoco.MjData(m)


def run(body="panda", brain="watch", **settings):
    return R.run(R.clean(dict(body=body, brain=brain, task="battery", seed=0, settings=dict(dict(shift=0), **settings))), record=False)


class RealBattery(unittest.TestCase):
    def test_the_sizes_are_the_makers(self):
        cell, tray = props.shape("battery_gp_gn15a"), props.shape("holder_mpd_bcaapc")["tray_v"]
        np.testing.assert_allclose(np.ptp(np.vstack([cell["sleeve_v"], cell["button_v"], cell["negative_v"]]), axis=0) * 1000, (50.5, 14.5, 14.5), atol=0.05)
        np.testing.assert_allclose(np.ptp(tray, axis=0) * 1000, (59.7, 16.4, 13.25), atol=0.01)
        m, _ = built()
        self.assertAlmostEqual(float(m.body("cell").mass[0]) * 1000, 23, places=3)

    def test_a_seated_cell_fits_between_the_contacts(self):
        self.assertAlmostEqual(SEAT[0] + HALF, H["positive"][0], places=6)
        self.assertAlmostEqual(SEAT[0] - HALF, H["negative_seated"][0], places=6)
        self.assertLess(SEATED, H["most_compression"])
        clips = [v for k, v in props.shape("holder_mpd_bcaapc").items() if k.startswith("touch_") and v.ndim == 2 and abs(v[:, 2].max() - H["clip_top"]) < 1e-5 and abs(v[:, 1]).max() > 0.008]
        self.assertEqual(len(clips), 2)
        self.assertGreater(CLIP, 0)
        self.assertTrue(all(abs(v[:, 1]).min() > C["radius"] + 0.0002 for v in clips))

    def test_the_spring_is_as_stiff_as_the_setting_says_and_has_an_end(self):
        for k in (0.1, 0.8, 2.0, 2.5):
            m, d = built(spring=k)
            for newton, want in ((k * 5, 5), (k * 8.4, 8.4), (40, 9.6), (0, 0)):
                for _ in range(600):
                    d.xfrc_applied[m.body("turn_3").id, 0] = newton      # the spring stands away from the robot and gives that way
                    mujoco.mj_step(m, d)
                self.assertAlmostEqual(1000 * sum(float(d.joint(f"turn_{i}").qpos[0]) for i in (1, 2, 3)), want, delta=0.1, msg=f"{k} N/mm, {newton} N")

    def test_it_goes_in_when_the_arm_sees_it_and_not_when_it_never_looks(self):
        self.assertTrue(run()["passed"])
        self.assertTrue(run("xarm7")["passed"])        # its fingers landed on the old stand, 0 of 20
        self.assertFalse(run(brain="routine", shift=60)["passed"])

    def test_it_lies_still_on_the_table(self):
        """Without resistance to rolling it set off by itself in PyBullet, 34 mm in two seconds (1 January 2027)."""
        m, d = built()
        for name in ("sleeve", "button"):
            self.assertEqual(int(m.geom(name).condim[0]), 6)
        at = d.body("cell").xpos.copy()
        mujoco.mj_forward(m, d)
        at = d.body("cell").xpos.copy()
        for _ in range(4000):
            mujoco.mj_step(m, d)
        self.assertLess(np.linalg.norm(d.body("cell").xpos - at), 0.0003)

    def test_the_wire_does_not_sink_into_the_battery(self):
        m, d = built()
        r = [float(m.geom(g).solref[0]) for g in range(m.ngeom) if m.body(m.geom_bodyid[g]).name == "turn_3" and m.geom_contype[g]]
        self.assertTrue(r and max(r) <= 0.001)

    def test_the_spring_never_touches_its_own_holder(self):
        m, d = built()
        name = lambda g: m.body(int(m.geom_bodyid[g])).name
        for i in (1, 2, 3):
            d.joint(f"turn_{i}").qpos[0] = m.joint(f"turn_{i}").range[1]       # pressed in all the way
        mujoco.mj_forward(m, d)
        met = {tuple(sorted((name(a), name(b)))) for a, b in d.contact.geom}
        self.assertFalse([x for x in met if any(n.startswith("turn_") for n in x) and any(n in ("holder", "tray", "rivets", "pins") for n in x)], met)

    def test_letting_go_while_it_leans_fails(self):
        self.assertFalse(run(early=100)["passed"])


if __name__ == "__main__":
    unittest.main()
