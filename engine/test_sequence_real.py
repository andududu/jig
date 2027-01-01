"""Three real buttons (Adafruit 476, 475, 473) in "Press the buttons in order"."""
import unittest

import mujoco
import numpy as np

from . import props
from . import run as R
from .props import _button_colours as colours
from .tasks.button import USE
from .tasks.sequence import BUTTONS, Sequence


def run(body="panda", brain="watch", **settings):
    return R.run(R.clean(dict(body=body, brain=brain, task="sequence", seed=0, settings=dict(dict(shift=0), **settings))), record=False)


class RealButtons(unittest.TestCase):
    def test_every_colour_is_the_same_button_with_its_own_number(self):
        clear = props.shape("button_adafruit_471")
        for number, (colour, _) in colours.COLOURS.items():
            name = f"button_adafruit_{number}"
            self.assertEqual((props.HERE / name / "product.toml").read_text(), colours.sheet(number))
            self.assertEqual(BUTTONS[colour], name)
            self.assertEqual(props.product(name)["use"], USE)
            for key, value in props.shape(name).items():
                np.testing.assert_array_equal(value, clear[key])

    def test_each_one_stops_at_its_tabs_and_the_others_stay_up(self):
        _, m, _ = R.build(R.clean(dict(body="panda", brain="watch", task="sequence", settings=dict(shift=0))))
        for name in Sequence.COLORS:
            d = mujoco.MjData(m)
            d.xfrc_applied[m.body(name).id, 2] = -25
            for _ in range(600):
                mujoco.mj_step(m, d)
            for other in Sequence.COLORS:
                self.assertAlmostEqual(d.joint(other).qpos[0] * 1000, USE["max_travel"] * 1000 if other == name else 0, delta=0.06, msg=f"{name}: {other}")

    def test_passes_where_it_is_and_fails_where_it_never_looks(self):
        self.assertTrue(run()["passed"])
        self.assertTrue(run(shift=60)["passed"])
        self.assertFalse(run(brain="routine", shift=60)["passed"])


if __name__ == "__main__":
    unittest.main()
