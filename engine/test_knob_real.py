"""The real knob (Ganter GN 726.1) in its job: its weight, how it stands, and that its arrow starts at zero."""
import unittest

import mujoco
import numpy as np

from . import props
from . import run as R
from .tasks.knob import PRODUCT


class RealKnob(unittest.TestCase):
    def test_it_weighs_and_stands_as_the_makers(self):
        _, m, _ = R.build(R.clean(dict(body="panda", brain="watch", task="knob", seed=0, settings=dict(shift=0))))
        d = mujoco.MjData(m)
        mujoco.mj_forward(m, d)
        knob, use = m.body("knob").id, props.product(PRODUCT)["use"]
        self.assertAlmostEqual(m.body_mass[knob] * 1000, 103, 2)
        touched = [g for g in range(m.ngeom) if m.geom_bodyid[g] == knob and m.geom_contype[g]]
        points = np.vstack([d.geom_xpos[g] + m.mesh_vert[m.mesh_vertadr[k]:m.mesh_vertadr[k] + m.mesh_vertnum[k]] @ d.geom_xmat[g].reshape(3, 3).T
                            for g in touched for k in [m.geom_dataid[g]]]) - d.xpos[knob]
        self.assertAlmostEqual(np.ptp(points[:, 2]), use["height"], 3)
        self.assertAlmostEqual(np.linalg.norm(points[:, :2], axis=1).max(), use["radius"], 3)
        self.assertTrue(np.allclose(d.xmat[knob].reshape(3, 3) @ use["zero"], (1, 0, 0)))


if __name__ == "__main__":
    unittest.main()
