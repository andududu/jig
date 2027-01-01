"""Check the model Jig actually mounts, including limits after attachment."""
import unittest

import mujoco
import numpy as np

from .bodies import Arm, BODIES, MODELS, pairs
from .dg5f import HAND, register
from .run import build, clean


class Tesollo(unittest.TestCase):

    @unittest.skipUnless("dg5f" in BODIES, "Install the Tesollo model first")
    def test_right_hand(self):
        model = mujoco.MjModel.from_xml_path(str(MODELS / HAND["file"]))
        d = mujoco.MjData(model)
        mujoco.mj_forward(model, d)
        self.assertEqual((model.njnt, model.nu), (20, 20))
        self.assertAlmostEqual(sum(model.body_mass), 1.7735, places=4)
        # Standard wrist. Mounted length includes the 4 mm adapter.
        for finger, end in enumerate((141.2, 285.6, 289.6, 281.6, 252.3), 1):
            i = model.mesh(f"link_{finger}_tip").id
            g, = np.flatnonzero(model.geom_dataid == i)
            a = model.mesh_vertadr[i]
            vertices = model.mesh_vert[a:a + model.mesh_vertnum[i]]
            axis = 1 if finger == 1 else 2
            extent = d.geom_xpos[g, axis] + (vertices * d.geom_xmat[g].reshape(3, 3)[axis]).sum(axis=1).max()
            self.assertAlmostEqual(1000 * extent, end, places=1)
