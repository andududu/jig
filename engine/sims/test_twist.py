"""A box held between two pads resists turning about the line between them. Made of meshes, as a scanned thing is, it must hold in
Drake as the same box made as a plain shape does. Run python -B -m unittest engine.sims.test_twist."""
import unittest
from importlib.util import find_spec

import mujoco
import numpy as np

HALF, PAD, FRICTION = (.020, .010, .020), (.011, .004, .0094), .5


def box(pieces, press):
    """pieces: 0 for a plain shape, otherwise how many mesh slabs the box is cut into."""
    surface = f'friction="{FRICTION} 0.00001 0.00001" condim="4" priority="2"'
    edges, meshes = np.linspace(-HALF[0], HALF[0], pieces + 1), ""
    geoms = f'<geom type="box" size="{HALF[0]} {HALF[1]} {HALF[2]}" {surface} mass=".1"/>' if not pieces else ""
    for i in range(pieces):
        corners = " ".join(f"{x} {y} {z}" for x in edges[i:i + 2] for y in (-HALF[1], HALF[1]) for z in (-HALF[2], HALF[2]))
        meshes += f'<mesh name="p{i}" vertex="{corners}"/>'
        geoms += f'<geom type="mesh" mesh="p{i}" {surface} mass="{.1 / pieces}"/>'
    away = HALF[1] + PAD[1] + .0005
    fingers = "".join(f'''<body name="r_{s}_finger" pos="0 {y} 0" gravcomp="1"><joint name="{s}" type="slide" axis="0 {-np.sign(y)} 0" armature=".1"/>
        <geom type="box" size="{PAD[0]} {PAD[1]} {PAD[2]}" mass=".05"/></body>''' for s, y in (("left", away), ("right", -away)))
    motors = "".join(f'<position joint="{s}" kp="20000" kv="200" forcelimited="true" forcerange="-{press} {press}"/>' for s in ("left", "right"))
    return mujoco.MjModel.from_xml_string(f'''<mujoco><option timestep=".0005" gravity="0 0 0"/><asset>{meshes}</asset><worldbody>
        <body name="thing"><freejoint/>{geoms}</body>{fingers}</worldbody><actuator>{motors}</actuator></mujoco>''')


def holds(pieces, press, most):
    """The turn in Nm, growing slowly up to `most`, at which the box has given way by 2 degrees."""
    from .drake import Sim
    m = box(pieces, press)
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    sim, thing = Sim(m, d), m.body("thing").id
    d.ctrl[:] = .02
    for _ in range(400):
        sim.step()
    start = d.xmat[thing].reshape(3, 3).copy()
    for k in range(1200):
        d.xfrc_applied[thing, 4] = most * k / 1200
        sim.step()
        if np.trace(start.T @ d.xmat[thing].reshape(3, 3)) < 1 + 2 * np.cos(np.radians(2)):
            return most * k / 1200
    return most


@unittest.skipUnless(find_spec("pydrake"), "needs Drake")
class TwistTest(unittest.TestCase):
    def test_a_box_of_meshes_holds_like_a_plain_one(self):
        # Pressed evenly, an area holds friction times force times its mean distance from the middle, on both sides.
        a, b = np.meshgrid(np.linspace(-PAD[0], PAD[0], 200), np.linspace(-PAD[2], PAD[2], 200))
        even = 2 * FRICTION * 30 * np.hypot(a, b).mean()
        plain = holds(0, 30, 1.6 * even)
        self.assertAlmostEqual(plain / even, 1, delta=.15)
        for pieces in (1, 8):
            with self.subTest(pieces=pieces):
                self.assertAlmostEqual(holds(pieces, 30, 1.6 * even) / plain, 1, delta=.1)


if __name__ == "__main__":
    unittest.main()
