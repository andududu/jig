"""The real ball lever (Ganter GN 310) in its job: its weight, its reach, and that it falls to the nearer stop by itself."""
import unittest

import mujoco
import numpy as np

from . import props
from . import run as R
from .tasks.lever import BALL, PRODUCT


class RealLever(unittest.TestCase):
    def test_it_weighs_and_reaches_as_the_makers_and_clicks(self):
        config = R.clean(dict(body="panda", brain="watch", task="lever", seed=0, settings=dict(shift=0)))
        _, m, _ = R.build(config)
        d, lever, use = mujoco.MjData(m), m.body("lever").id, props.product(PRODUCT)["use"]
        mujoco.mj_forward(m, d)
        self.assertAlmostEqual(m.body_mass[lever] * 1000, 161, 2)
        self.assertAlmostEqual(BALL, 0.1075)
        points = np.vstack([d.geom_xpos[g] + m.mesh_vert[m.mesh_vertadr[k]:m.mesh_vertadr[k] + m.mesh_vertnum[k]] @ d.geom_xmat[g].reshape(3, 3).T
                            for g in range(m.ngeom) if m.geom_bodyid[g] == lever and m.geom_contype[g] for k in [m.geom_dataid[g]]])
        self.assertAlmostEqual(((points - d.xpos[lever]) @ d.xmat[lever].reshape(3, 3))[:, 2].max(), use["top"], 3)
        half = np.radians(config["settings"]["swing"] / 2)
        for way in (1, -1):
            d = mujoco.MjData(m)
            d.joint("pivot").qpos[0] = way * 0.3 * half
            for _ in range(4000):
                mujoco.mj_step(m, d)
            self.assertAlmostEqual(np.degrees(d.joint("pivot").qpos[0]), way * np.degrees(half), 0)


if __name__ == "__main__":
    unittest.main()
