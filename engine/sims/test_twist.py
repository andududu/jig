"""A thing held between two pads resists turning about the line between them. A box made of meshes, as a scanned thing is, must hold in
Drake as the same box made as a plain shape does, and a round bar must hold what the arithmetic says, soft or hard. Run python -B -m unittest engine.sims.test_twist."""
import unittest
from importlib.util import find_spec

import mujoco
import numpy as np

HALF, PAD, FRICTION = (.020, .010, .020), (.011, .004, .0094), .5
BAR = (.0072, .0245)        # an AA battery


def box(pieces, press, bar=None, width=PAD[0], above=0):
    """pieces: 0 for a plain shape, otherwise how many mesh slabs the box is cut into. bar: a round bar instead, "soft" or "hard": the same
    bar, in a scene with a loose thing made of a mesh far away. There every loose thing is hard.
    width, above: half the pads' width, and how far their middle is above the thing's."""
    surface = f'friction="{FRICTION} 0.00001 0.00001" condim="4" priority="2"'
    edges, meshes = np.linspace(-HALF[0], HALF[0], pieces + 1), ""
    geoms = f'<geom type="box" size="{HALF[0]} {HALF[1]} {HALF[2]}" {surface} mass=".1"/>' if not pieces else ""
    for i in range(pieces):
        corners = " ".join(f"{x} {y} {z}" for x in edges[i:i + 2] for y in (-HALF[1], HALF[1]) for z in (-HALF[2], HALF[2]))
        meshes += f'<mesh name="p{i}" vertex="{corners}"/>'
        geoms += f'<geom type="mesh" mesh="p{i}" {surface} mass="{.1 / pieces}"/>'
    far, half = "", HALF[1]
    if bar:
        half = BAR[0]
        geoms = f'<geom type="cylinder" size="{BAR[0]} {BAR[1]}" quat="1 0 1 0" {surface} mass=".025"/>'
    if bar == "hard":
        meshes = '<mesh name="far" vertex="0 0 0 .01 0 0 0 .01 0 0 0 .01"/>'
        far = '<body pos="1 0 0"><freejoint/><geom type="mesh" mesh="far" mass=".01"/></body>'
    away = half + PAD[1] + .0005
    fingers = "".join(f'''<body name="r_{s}_finger" pos="0 {y} 0" gravcomp="1"><joint name="{s}" type="slide" axis="0 {-np.sign(y)} 0" armature=".1"/>
        <geom type="box" size="{width} {PAD[1]} {PAD[2]}" pos="0 0 {above}" mass=".05"/></body>''' for s, y in (("left", away), ("right", -away)))
    motors = "".join(f'<position joint="{s}" kp="20000" kv="200" forcelimited="true" forcerange="-{press} {press}"/>' for s in ("left", "right"))
    return mujoco.MjModel.from_xml_string(f'''<mujoco><option timestep=".0005" gravity="0 0 0"/><asset>{meshes}</asset><worldbody>
        <body name="thing"><freejoint/>{geoms}</body>{far}{fingers}</worldbody><actuator>{motors}</actuator></mujoco>''')


def holds(pieces, press, most, bar=None, width=PAD[0], above=0):
    """The turn in Nm, growing slowly up to `most`, at which the box has given way by 2 degrees."""
    from .drake import Sim
    m = box(pieces, press, bar, width, above)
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

    def test_a_round_bar_holds_what_the_arithmetic_says(self):
        # The pads touch it along a line: friction times force times a quarter of the pads' width, on both sides. Drake leaves flat faces and
        # the length of a cylinder whole. Near a pad's edge the touch was one long strip then, rubbing at its middle, and held half of that.
        for width, above in ((.011, 0), (.011, .0082), (.015, 0), (.015, .0082)):
            even = 2 * FRICTION * 30 * width / 2
            for bar in ("soft", "hard"):
                with self.subTest(pads=2 * width, above=above, bar=bar):
                    self.assertAlmostEqual(holds(0, 30, 1.6 * even, bar, width, above) / even, 1, delta=.15)


if __name__ == "__main__":
    unittest.main()
