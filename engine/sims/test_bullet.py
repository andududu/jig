"""Small physics checks that do not need a robot model. Run with python -m unittest engine.sims.test_bullet."""
import contextlib
import io
import unittest
from importlib.util import find_spec
from unittest import mock

import mujoco

from engine.sims import make

if find_spec("pybullet"):
    from engine.sims import bullet


def scene(bodies, extra=""):
    xml = f'<mujoco><option timestep="0.0005"/><worldbody>{bodies}</worldbody>{extra}</mujoco>'
    m = mujoco.MjModel.from_xml_string(xml)
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    return make("bullet", m, d)


@unittest.skipUnless(find_spec("pybullet"), "needs PyBullet")
class BulletTest(unittest.TestCase):
    def test_winning_surface_changes_with_the_other_shape(self):
        # The underside beats the table, ties a fingertip on rank, and loses to the crumb.
        # Read the active links in contact, including when both shapes have neutral copies.
        for rank, mu, expected in [(0, .8, .25), (1, 1, 1), (1, .6, .6), (3, .4, .4)]:
            with self.subTest(rank=rank, mu=mu):
                sim = scene(f"""
                    <geom type="box" size="1 1 .01" pos="0 0 -.01" priority="{rank}" friction="{mu}"/>
                    <body pos="0 0 .02"><freejoint/>
                      <geom type="box" size=".02 .02 .02" mass=".1" priority="1" friction=".25" condim="4"/>
                    </body>
                    <body pos=".5 0 .1"><freejoint/><geom size=".01" friction=".1"/></body>
                    <body pos="-.5 0 .1"><freejoint/><geom size=".01" priority="4" friction=".3"/></body>""")
                self.assertEqual(sim.unmarked, [])
                sim.d.qvel[0] = 1
                for _ in range(100):
                    sim.step()
                self.assertAlmostEqual(sim.d.qvel[0], 1 - expected * 9.81 * .05, delta=.01)
                self.assertEqual({frozenset((g, h)) for g, h, _ in sim.contacts()}, {frozenset((0, 1))})
                sim.p.disconnect()

    def test_equal_priority_uses_the_larger_coefficient_once(self):
        for rank, floor, part in [(0, .8, .35), (0, .05, .05), (3, .3, .3)]:
            with self.subTest(rank=rank, floor=floor, part=part):
                sim = scene(f"""
                    <geom type="box" size="1 1 .01" pos="0 0 -.01" priority="{rank}" friction="{floor}"/>
                    <body pos="0 0 .02"><freejoint/>
                      <geom type="box" size=".02 .02 .02" mass=".1" priority="{rank}" friction="{part}"/>
                    </body>""")
                sim.d.qvel[0] = 1
                for _ in range(100):
                    sim.step()
                self.assertAlmostEqual(sim.d.qvel[0], 1 - max(floor, part) * 9.81 * .05, delta=.01)
                sim.p.disconnect()

    def test_many_shapes_in_one_part_act_like_single_ones(self):
        # A plate of four mesh pieces slides on a slab of four, each piece its own part and all in one. The slab's last
        # case has two surfaces, so it stays two parts.
        cube = lambda name, h: f'<mesh name="{name}" vertex="' + " ".join(f"{x*h[0]} {y*h[1]} {z*h[2]}" for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)) + '"/>'
        assets = "<asset>" + cube("small", (.01, .02, .02)) + cube("wide", (.25, .5, .01)) + "</asset>"
        for slab, expected in [((.8,) * 4, .8), ((.2,) * 4, .35), ((.2, .2, .6, .6), .6)]:
            for many in (100, 3):
                with self.subTest(slab=slab, many=many), mock.patch.object(bullet, "MANY", many):
                    sim = scene("<body>" + "".join(f'<geom type="mesh" mesh="wide" pos="{.5 * k - .75} 0 0" friction="{mu}"/>' for k, mu in enumerate(slab)) + '</body><body name="plate" pos=".25 0 .03"><freejoint/>'
                                + "".join(f'<geom type="mesh" mesh="small" pos="{.02 * k - .03} 0 0" mass=".1" friction=".35"/>' for k in range(4)) + "</body>", assets)
                    self.assertEqual(sorted(map(len, sim.bundles.values())), sorted([4] + [slab.count(mu) for mu in set(slab)]) if many == 3 else [])
                    sim.d.qvel[0] = 1
                    for _ in range(100):
                        sim.step()
                    self.assertAlmostEqual(sim.d.qvel[0], 1 - expected * 9.81 * .05, delta=.01)
                    self.assertAlmostEqual(1000 * (sim.d.body("plate").xpos[2] - .03), 0, delta=.05)      # mm
                    self.assertEqual({sim.m.geom_bodyid[g] for g, h, _ in sim.contacts()} & {sim.m.geom_bodyid[h] for g, h, _ in sim.contacts()}, set())
                    sim.p.disconnect()

    def test_no_part_goes_missing(self):
        # Bullet keeps 127 parts and says nothing about the rest: a real mug had no handle. Ours has to refuse.
        balls = "".join(f'<geom size=".001" pos="{.01 * k} 0 0" mass=".001"/>' for k in range(140))
        with self.assertRaisesRegex(ValueError, "parts per body"):
            scene(f"<body><freejoint/>{balls}</body>")

    def test_mesh_parts_touch_where_they_are(self):
        # A mesh cube on a mesh plate, and one resting on a mesh finger that belongs to a jointed arm.
        cube = lambda name, h: f'<mesh name="{name}" vertex="' + " ".join(f"{x*h[0]} {y*h[1]} {z*h[2]}" for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)) + '"/>'
        assets = "<asset>" + cube("cube", (.02, .02, .02)) + cube("plate", (.1, .1, .01)) + "</asset>"
        for under in ('<geom type="mesh" mesh="plate"/>',
                      '<body><joint type="slide" axis="0 0 1" stiffness="1e7" damping="1e3"/><geom type="box" size=".01 .01 .001" pos=".3 0 0"/><geom type="mesh" mesh="plate" mass="5"/></body>'):
            with self.subTest(under=under[:10]):
                sim = scene(under + '<body name="cube" pos="0 0 .031"><freejoint/><geom type="mesh" mesh="cube" mass=".1"/></body>', assets)
                for _ in range(1000):
                    sim.step()
                self.assertAlmostEqual(1000 * (sim.d.body("cube").xpos[2] - .03), 0, delta=.05)      # mm; it was 2.0
                sim.p.disconnect()

    def test_explicit_pair_that_changes_the_rule_is_reported(self):
        with contextlib.redirect_stderr(io.StringIO()) as said:
            sim = scene("""
                <geom name="table" type="box" size="1 1 .01" pos="0 0 -.01" friction=".5"/>
                <body pos="0 0 .02"><freejoint/>
                  <geom name="part" type="box" size=".02 .02 .02" mass=".1" friction=".3"/>
                </body>""", '<contact><pair geom1="table" geom2="part" friction=".2 .2 .01 .001 .001"/></contact>')
        self.assertEqual(sim.unmarked, [(0, 1, .2)])
        self.assertIn("table and part", said.getvalue())

    def test_load_and_knock(self):
        sim = scene("""
            <geom type="box" size="1 1 .01" pos="0 0 -.01"/>
            <body pos="0 0 .1"><freejoint/>
              <geom type="box" size=".02 .02 .02" mass=".12"/>
            </body>""")
        for _ in range(2000):
            sim.step()
        self.assertAlmostEqual(sim.d.time, 1)
        self.assertAlmostEqual(sim.d.qpos[2], .02, delta=.0001)
        self.assertAlmostEqual(sum(n for a, b, n in sim.contacts() if {a, b} == {0, 1}), .12 * 9.81, delta=.01)
        sim.d.qpos[2] += .1
        sim.d.qvel[0] = 1
        sim.step()
        self.assertAlmostEqual(sim.d.qpos[0], .0005, delta=.0001)
        self.assertAlmostEqual(sim.d.qpos[2], .12, delta=.0001)
        self.assertFalse(sim.contacts())

    def test_spring_and_excluded_pair(self):
        sim = scene("""
            <body name="mount" mocap="true">
              <geom type="box" size=".05 .05 .05"/>
              <body name="plunger">
                <joint type="slide" axis="0 0 -1" range="0 .04" damping="2" stiffness="100"/>
                <geom type="cylinder" size=".01 .01" mass=".1"/>
              </body>
            </body>""", '<contact><exclude body1="mount" body2="plunger"/></contact>')
        sim.d.mocap_pos[0, 0] = .3
        for _ in range(2000):
            sim.step()
        self.assertFalse(sim.contacts())
        self.assertAlmostEqual(sim.d.body("plunger").xpos[0], .3)
        self.assertAlmostEqual(sim.d.qpos[0], .1 * 9.81 / 100, delta=.00001)

    def test_motor_force_weight_support_and_joint_stop(self):
        sim = scene("""
            <body gravcomp="1">
              <joint name="lift" type="slide" axis="0 0 1" range="0 .15"/>
              <geom type="box" size=".03 .02 .02" mass=".1"/>
            </body>""", '<actuator><position joint="lift" kp="100" kv="10" forcerange="-1 1"/></actuator>')
        sim.d.ctrl[0] = .1
        sim.step()
        self.assertAlmostEqual(sim.d.qvel[0], .0005 / .1)
        for target, expected in [(.1, .1), (.2, .15)]:
            sim.d.ctrl[0] = target
            for _ in range(2000):
                sim.step()
            self.assertAlmostEqual(sim.d.qpos[0], expected, delta=.0001)

    def test_each_shape_has_its_own_contact_id(self):
        sim = scene("""
            <body name="shelf">
              <geom type="box" size=".06 .06 .01" pos="-.1 0 -.01"/>
              <geom type="box" size=".06 .06 .01" pos=".1 0 -.01"/>
            </body>
            <body pos=".1 0 .02"><freejoint/>
              <geom type="box" size=".02 .02 .02" mass=".1"/>
            </body>""")
        for _ in range(200):
            sim.step()
        self.assertTrue(sim.contacts())
        for a, b, force in sim.contacts():
            self.assertEqual({a, b}, {1, 2})
            self.assertGreater(force, 0)

    def test_free_motion_with_off_centre_mass(self):
        sim = scene("""
            <body pos=".5 .4 .3" quat=".5 -.5 .5 .5"><freejoint/>
              <inertial pos=".04 .03 .02" quat=".2 .3 .4 .5" mass=".4" diaginertia=".03 .03 .03"/>
              <geom type="box" size=".05 .04 .03"/>
            </body>""")
        # Spin is local to the body. Linear speed is at the origin, away from the centre of mass.
        sim.d.qvel[:] = [1, 2, 3, 4, 5, 6]
        sim.step()
        for got, expected in zip(sim.d.qvel, [1, 2, 3 - .0005 * 9.81, 4, 5, 6]):
            self.assertAlmostEqual(got, expected, delta=.003)
        for got, expected in zip(sim.d.qpos[:3], [.5005, .401, .3015]):
            self.assertAlmostEqual(got, expected, delta=.00001)

    def test_shared_motor_against_fixed_block(self):
        sim = scene("""
            <geom type="box" size=".02 .02 .02"/>
            <body pos="0 .005 0" gravcomp="1">
              <joint name="left" type="slide" axis="0 1 0"/>
              <geom type="box" size=".01 .005 .01" mass=".015"/>
            </body>
            <body pos="0 -.005 0" gravcomp="1">
              <joint name="right" type="slide" axis="0 -1 0"/>
              <geom type="box" size=".01 .005 .01" mass=".015"/>
            </body>""", """
            <tendon><fixed name="split">
              <joint joint="left" coef=".5"/><joint joint="right" coef=".5"/>
            </fixed></tendon>
            <equality><joint joint1="left" joint2="right"/></equality>
            <actuator><position tendon="split" kp="2000" kv="60"/></actuator>""")
        sim.d.qpos[:] = .04
        for _ in range(1000):
            sim.step()
        # At rest the motor pulls with 2000 N/m times 20 mm, shared equally.
        for pad in (1, 2):
            load = sum(n for a, b, n in sim.contacts() if {a, b} == {0, pad})
            self.assertAlmostEqual(load, 20, delta=.1)

    def test_finger_loop(self):
        sim = scene("""
            <body name="a" gravcomp="1">
              <joint name="drive" axis="0 0 1" pos="-.03 0 0"/>
              <geom type="box" pos=".01 0 0" size=".01 .005 .01" mass=".1"/>
              <body name="tip" pos=".05 0 0"/>
            </body>
            <body name="b" pos="-.03 0 0" gravcomp="1">
              <joint axis="0 0 1"/>
              <geom type="box" pos=".07 0 0" size=".01 .005 .01" mass=".1"/>
            </body>""", """
            <equality><connect body1="a" body2="b" anchor=".05 0 0"/></equality>
            <actuator><position joint="drive" kp=".1" kv=".01"/></actuator>""")
        sim.d.ctrl[0] = .4
        for _ in range(1000):
            sim.step()
        self.assertGreater(sim.d.qpos[0], .2)
        self.assertAlmostEqual(*sim.d.qpos, delta=.001)

    def test_rolling_resistance(self):
        sim = scene("""
            <geom type="box" size=".5 .5 .01" pos="0 0 -.01" priority="2" friction=".2 0 0"/>
            <body pos="0 0 .01"><freejoint/>
              <geom type="sphere" size=".01" mass=".004" priority="3"
                    condim="6" friction=".35 .0005 .0007"/>
            </body>
            <body pos="0 .15 .01"><freejoint/>
              <geom type="box" size=".03 .03 .01" mass=".1" priority="1"/>
            </body>""")
        sim.d.qvel[0], sim.d.qvel[4] = .1, 10
        # The ball outranks the floor. The same floor outranks this sliding block.
        sim.d.qvel[6] = 1
        for _ in range(200):
            sim.step()
        self.assertAlmostEqual(sim.d.qvel[6], 1 - .2 * 9.81 * .1, delta=.01)
        for _ in range(800):
            sim.step()
        self.assertAlmostEqual(sim.d.qvel[0], 0, delta=.001)
        self.assertLess(sim.d.qpos[0], .04)
