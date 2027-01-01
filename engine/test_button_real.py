"""The real button (Adafruit 471) in its job: it stops where its tabs stop it, and springs back."""
import unittest
from unittest.mock import patch

import mujoco

from . import run as R
from .bodies import MODELS
from .tasks import button
from .tasks.button import USE


class RealButton(unittest.TestCase):
    def test_the_tabs_stop_it_and_the_spring_brings_it_back(self):
        config = R.clean(dict(body="panda", brain="watch", task="button", seed=0, settings=dict(shift=0)))
        _, m, _ = R.build(config)
        d = mujoco.MjData(m)
        cap = m.body("cap").id
        self.assertAlmostEqual(m.body_mass[cap] * 1000, 4.074, 2)
        for newton, low, high in ((0, -0.05, 0.05), (config["settings"]["spring"], 0.9, 1.1), (25, 2.2, USE["max_travel"] * 1000 + 0.05), (0, -0.05, 0.05)):
            d.xfrc_applied[cap, 2] = -newton
            for _ in range(1000):
                mujoco.mj_step(m, d)
            depth = d.joint("cap").qpos[0] * 1000
            self.assertTrue(low <= depth <= high, f"{newton} N: {depth:.3f} mm")

    def test_the_hand_aims_a_little_deeper_than_asked_and_never_far_past_the_stop(self):
        self.assertAlmostEqual(button.aim(1.5), 0.00225)
        self.assertAlmostEqual(button.aim(0.4), 0.00115)
        self.assertAlmostEqual(button.aim(2.2), USE["max_travel"] + button.PAST)

    def test_a_finger_that_leans_on_the_box_presses_on_the_button_too(self):
        """TALOS, sent past the stop, leaned on the box with 60 N, and the job counted only the 10 N on the cap (31 December 2026)."""
        def force():
            r = R.run(R.clean(dict(body="talos", brain="watch", task="button", seed=6, settings=dict(shift=0))), record=False)
            return next(c["got"] for c in r["checks"] if c["key"] == "force"), r["passed"]
        if not (MODELS / "pal_talos").exists():
            self.skipTest("the robot's model is not here")
        usual, passed = force()
        self.assertLess(usual, 12)
        self.assertTrue(passed)
        with patch.object(button, "RESERVE", 1):      # always past the stop, as it was
            deep, passed = force()
        self.assertGreater(deep, 30)
        self.assertFalse(passed)


if __name__ == "__main__":
    unittest.main()
