"""A threaded part with no arm or contact. Run python -B -m unittest engine.sims.test_joints."""
import unittest
from importlib.util import find_spec

import mujoco
import numpy as np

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


class EngageTest(unittest.TestCase):
    @unittest.skipUnless(find_spec("pydrake"), "needs Drake")
    def test_a_nut_engages_in_drake(self):
        self.check_nut("drake")     # Drake fixes a weld's pose when the scene is built

    @unittest.skipUnless(find_spec("pybullet"), "needs PyBullet")
    def test_a_nut_engages_in_pybullet(self):
        self.check_nut("bullet")

    @unittest.skipUnless(find_spec("pybullet"), "needs PyBullet")
    def test_joined_parts_do_not_press_on_each_other_in_pybullet(self):
        # A real nut ran on by itself after the hand let go: the joint and the touch of the same two parts worked against each other.
        m = mujoco.MjModel.from_xml_string('''<mujoco><option gravity="0 0 0" timestep=".0005"/><worldbody>
            <body name="guide"><joint name="turn" axis="0 0 1" frictionloss=".05"/><geom name="g" type="box" size=".01 .01 .01" mass=".1"/></body>
            <body name="nut" pos="0 0 .0195"><freejoint name="nut"/><geom name="n" type="box" size=".01 .01 .01" mass=".1"/></body>
            </worldbody><equality><weld name="engage" body1="guide" body2="nut" active="false" relpose="0 0 .0195 1 0 0 0"/></equality></mujoco>''')
        d = mujoco.MjData(m)
        mujoco.mj_forward(m, d)
        sim = make("bullet", m, d)
        touch = lambda: any({a, b} == {m.geom("g").id, m.geom("n").id} for a, b, _ in sim.contacts())
        for on in (False, True, False):
            d.eq_active[0] = on
            if not on:
                d.joint("nut").qpos[:] = 0, 0, .0195, 1, 0, 0, 0
                d.joint("nut").qvel[:] = 0
            sim.step()      # one step: unjoined, they push each other away at once
            self.assertEqual(touch(), not on)

    def check_nut(self, kind):
        # The job joins nut and thread in the middle of a run, at whatever turn they have then (nut.py).
        m = mujoco.MjModel.from_xml_string('''<mujoco><option gravity="0 0 0" timestep=".0005"/><worldbody><geom type="box" size=".01 .01 .01" pos="1 0 0"/>
            <body name="guide"><joint name="turn" axis="0 0 1" damping=".002"/><geom type="cylinder" size=".01 .01" mass=".1" contype="0" conaffinity="0"/></body>
            <body name="nut"><freejoint name="nut"/><geom type="cylinder" size=".02 .01" mass=".1" contype="0" conaffinity="0"/></body>
            </worldbody><equality><weld name="engage" body1="guide" body2="nut" active="false" relpose="0 0 0 1 0 0 0"/></equality></mujoco>''')
        for turn in (0, .7, -2.5):
            with self.subTest(turn=turn):
                d = mujoco.MjData(m)
                d.joint("nut").qpos[3:] = np.cos(turn / 2), 0, 0, np.sin(turn / 2)
                mujoco.mj_forward(m, d)
                sim = make(kind, m, d)
                sim.step()
                m.eq_data[0, 6:10] = np.cos(turn / 2), 0, 0, np.sin(turn / 2)
                d.eq_active[0] = True
                for _ in range(400):        # 0.2 s with a twist on the nut alone: the thread has to come along, and the angle between them has to stay
                    d.xfrc_applied[m.body("nut").id, 5] = .001
                    sim.step()
                yaw = 2 * np.arctan2(d.joint("nut").qpos[6], d.joint("nut").qpos[3])
                # By hand: a twist of 0.001 N m turns both parts (2.5e-5 kg m2) against the thread's damping of 0.002.
                both, damping = 2.51e-5, .002
                self.assertAlmostEqual(d.joint("turn").qpos[0], .001 / damping * (.2 - both / damping * (1 - np.exp(-damping * .2 / both))), delta=.002)
                self.assertAlmostEqual(np.cos(yaw - d.joint("turn").qpos[0]), np.cos(turn), delta=.01)
                self.assertAlmostEqual(np.sin(yaw - d.joint("turn").qpos[0]), np.sin(turn), delta=.01)
                d.eq_active[0] = False      # and let go again: now the nut turns alone
                before = d.joint("turn").qvel[0]
                for _ in range(400):
                    sim.step()
                self.assertGreater(d.joint("nut").qvel[5], before + .5)


