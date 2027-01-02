"""The same authored joint and weld parameters must survive both MuJoCo layouts."""
import unittest

import mujoco
import numpy as np

from .run import build, clean
from .tasks.nut import PITCH


def scene(task, body='panda'):
    return build(clean(dict(body=body, task=task, brain='watch')))[:2]


class TestMuJoCoCompat(unittest.TestCase):
    def test_jar_rise(self):
        task, model = scene('jar')
        row = model.eq_data[model.equality('rise').id]
        self.assertAlmostEqual(row[1] * 2 * np.pi, task.PITCH)
        self.assertFalse(row[2:].any())

    def test_nut_thread_and_explicit_weld(self):
        task, model = scene('nut')
        screw = model.eq_data[model.equality('screw').id]
        self.assertAlmostEqual(screw[1] * 2 * np.pi, PITCH)
        self.assertFalse(screw[2:].any())
        weld = model.eq_data[model.equality('engage').id]
        self.assertEqual(len(weld), mujoco.mjNEQDATA)
        np.testing.assert_array_equal(weld[:11], [0]*6 + [1, 0, 0, 0, .03])
        self.assertFalse(weld[11:].any())
        mujoco.mj_setConst(model, mujoco.MjData(model))
        np.testing.assert_array_equal(weld[:11], [0]*6 + [1, 0, 0, 0, .03])

    def test_talos_fingers(self):
        _, model = scene('push', 'talos')
        links = [model.eq_data[i] for i in range(model.neq)
                 if model.eq_type[i] == mujoco.mjtEq.mjEQ_JOINT
                 and '_fingertip_' in model.joint(model.eq_obj1id[i]).name]
        self.assertEqual(len(links), 6)
        for row in links:
            np.testing.assert_array_equal(row[:2], [0, -1])
            self.assertFalse(row[2:].any())


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)
