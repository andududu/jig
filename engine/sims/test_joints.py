"""A threaded part with no arm or contact. Run python -B -m unittest engine.sims.test_joints."""
import unittest
from importlib.util import find_spec

import mujoco

from . import make


class JointTest(unittest.TestCase):
    def check_thread(self, kind):
        # A spring pulls across the locked axis while gravity pulls down the screw.
        m = mujoco.MjModel.from_xml_string("""
          <mujoco>
            <option timestep=".0005"/>
            <worldbody>
              <body pos=".1 .2 .3">
                <joint name="side" type="slide" axis="1 0 0" stiffness="20" springref=".02"/>
                <joint name="rise" type="slide" axis="0 0 1"/>
                <joint name="turn" axis="0 0 1" frictionloss=".001"/>
                <geom type="sphere" size=".03" mass=".1"/>
              </body>
            </worldbody>
            <equality>
              <joint joint1="side"/>
              <joint joint1="rise" joint2="turn" polycoef="0 .01 0 0 0"/>
            </equality>
          </mujoco>""")
        d = mujoco.MjData(m)
        mujoco.mj_forward(m, d)
        sim = make(kind, m, d)
        for _ in range(200):
            sim.step()
        self.assertLess(d.qpos[2], -.1)
        self.assertAlmostEqual(d.qpos[0], 0, delta=1e-5)
        self.assertAlmostEqual(d.qpos[1], .01 * d.qpos[2], delta=1e-5)
        turn_rate = d.qvel[2]
        d.eq_active[:] = False
        m.dof_frictionloss[:] = 0
        for _ in range(200):
            sim.step()
        self.assertGreater(d.qpos[0], .01)
        self.assertAlmostEqual(d.qvel[2], turn_rate, delta=.01)
        self.assertLess(d.qpos[1] - .01 * d.qpos[2], -.04)
        self.assertAlmostEqual(d.body(1).cvel[5], d.qvel[1], delta=1e-6)

    def check_light_spring(self, kind):
        """Two turns of a spring, 0.07 g each, one behind the other. They share the load, and they have an end."""
        for force, pressed in ((0, 0), (2, 4 / 4.8 + 2 / 1.92), (40, 1.6 + 4)):       # N on each turn, as its own weight: PyBullet's copy takes other forces on loose parts only
            m = mujoco.MjModel.from_xml_string(f"""
              <mujoco>
                <option timestep=".0005" gravity="{force / .00007} 0 0"/>
                <worldbody>
                  <body name="one"><joint name="one" type="slide" axis="1 0 0" stiffness="4800" damping="1.9" armature=".002" range="0 .0016" limited="true" solreflimit=".001 1"/>
                    <geom type="sphere" size=".002" mass=".00007"/>
                    <body name="two" pos=".01 0 0"><joint name="two" type="slide" axis="1 0 0" stiffness="1920" damping=".8" armature=".002" range="0 .004" limited="true" solreflimit=".001 1"/>
                      <geom type="sphere" size=".002" mass=".00007"/></body></body>
                </worldbody>
              </mujoco>""")
            d = mujoco.MjData(m)
            d.qpos[:] = .001
            mujoco.mj_forward(m, d)
            sim = make(kind, m, d)
            for _ in range(600):
                sim.step()
            self.assertAlmostEqual(1000 * d.qpos.sum(), pressed, delta=.15)

    @unittest.skipUnless(find_spec("pybullet"), "needs PyBullet")
    def test_light_spring_bullet(self):
        self.check_light_spring("bullet")

    def check_bolted(self, kind):
        """A gripper bolted to a link that turns on the wrist, and sunk into the wrist a little: MuJoCo never lets the two touch."""
        m = mujoco.MjModel.from_xml_string("""
          <mujoco>
            <option timestep=".0005"/>
            <worldbody>
              <body name="r_wrist" pos="0 0 .5">
                <joint name="rail" type="slide" axis="0 1 0" damping="1000"/>
                <geom type="box" size=".03 .03 .03" mass=".5"/>
                <body name="r_link" pos="0 0 .05">
                  <joint name="roll" axis="0 0 1"/>
                  <inertial pos="0 0 0" mass=".05" diaginertia="1e-4 1e-4 1e-4"/>
                  <body name="r_base"><geom type="box" size=".02 .02 .022" mass=".2"/></body>
                </body>
              </body>
            </worldbody>
            <actuator><position joint="rail" kp="1"/></actuator>
          </mujoco>""")
        turned = []
        for name in ("mujoco", kind):
            d = mujoco.MjData(m)
            mujoco.mj_forward(m, d)
            self.assertEqual(d.ncon, 0)
            sim = make(name, m, d)
            d.joint("roll").qvel[0] = 1
            for _ in range(200):
                sim.step()
            turned.append(float(d.joint("roll").qpos[0]))
        self.assertAlmostEqual(turned[0], .1, delta=.002)
        self.assertAlmostEqual(turned[1], turned[0], delta=.002)

    @unittest.skipUnless(find_spec("pydrake"), "needs Drake")
    def test_bolted_drake(self):
        self.check_bolted("drake")

    @unittest.skipUnless(find_spec("pybullet"), "needs PyBullet")
    def test_bolted_bullet(self):
        self.check_bolted("bullet")

    @unittest.skipUnless(find_spec("pydrake"), "needs Drake")
    def test_drake(self):
        self.check_thread("drake")

    @unittest.skipUnless(find_spec("pybullet"), "needs PyBullet")
    def test_bullet(self):
        self.check_thread("bullet")
