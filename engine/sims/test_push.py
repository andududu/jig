"""The knock as a push. Run with python -m unittest engine.sims.test_push."""
import unittest

import mujoco

from engine.run import run
from engine.sims.push import G, SECONDS, UPRIGHT, force, friction, turning, upright

JOB = dict(body="panda", brain="watch", task="tray", seed=0)


class PushTest(unittest.TestCase):
    def test_force_slides_the_distance(self):
        for mm, mass, mu in ((20, 0.1, 0.8), (40, 0.1, 0.8), (60, 0.4, 0.25), (-40, 0.1, 1.0)):
            a = force(mm, mass, mu) / mass - mu * G        # speeding up under the push, then sliding to a stop
            self.assertAlmostEqual(a * SECONDS ** 2 / 2 + (a * SECONDS) ** 2 / (2 * mu * G), abs(mm) / 1000)

    def test_where_a_list_may_draw(self):
        self.assertTrue(upright(60, 0.4, 40, 40) and upright(30, 0.5, 40, 40) and upright(60, 0.8, 40, 20))
        self.assertFalse(upright(40, 0.8, 40, 40))        # the tray's own cube: over the ratio
        self.assertFalse(upright(60, 0.9, 35, 18))        # the flat block that leaned 22 degrees at 1,500 g: under the ratio, over the friction

    def test_friction_as_mujoco_pairs_it(self):
        scene = """<mujoco><worldbody><geom name="table" type="box" size="1 1 .01" pos="0 0 -.01" friction="{}"/>
            <body name="part" pos="0 0 .02"><freejoint/><geom name="low" type="box" size=".02 .02 .02" friction=".3" priority="{}"/>
            <geom type="sphere" size=".01" pos="0 0 .05" friction=".9" priority="5"/></body></worldbody>{}</mujoco>"""
        pair = '<contact><pair geom1="low" geom2="table" friction=".6 .6 .01 .001 .001"/></contact>'
        for table, rank, extra, want in ((0.5, 0, "", 0.5), (0.2, 0, "", 0.3), (0.5, 2, "", 0.3), (0.5, 2, pair, 0.6)):
            m = mujoco.MjModel.from_xml_string(scene.format(table, rank, extra))
            self.assertAlmostEqual(friction(m, m.body("part").id), want)

    def test_a_pushed_run_says_how(self):
        r = run(dict(JOB, settings=dict(shift=0, knock=40, knock_push=1)), record=False)
        self.assertEqual({k: r["push"][k] for k in ("force_n", "impulse_ns", "friction", "seconds", "tipped")}, dict(force_n=0.95, impulse_ns=0.19, friction=0.8, seconds=0.2, tipped=False))
        self.assertEqual(list(r["push"]), ["force_n", "impulse_ns", "friction", "seconds", "touched_at_s", "went_mm", "went_at_s",
                                           "lean_before_touch_deg", "tipped_before_touch", "lean_deg", "tipped"])
        self.assertEqual((r["push"]["touched_at_s"], r["push"]["tipped_before_touch"]), (None, False))       # the hand is still high
        self.assertLess(r["push"]["lean_deg"], 3)
        self.assertAlmostEqual(r["push"]["went_mm"], 40, delta=4)       # it had come to rest well inside the second
        self.assertLess(r["push"]["went_at_s"], 0.6)
        self.assertEqual((r["knocked"], r["at_knock"]["touched"], r["passed"]), (0.6, False, True))
        back = run(dict(JOB, settings=dict(shift=0, knock=-40, knock_push=1)), record=False)
        self.assertEqual(back["push"]["force_n"], 0.95)
        self.assertAlmostEqual(back["push"]["went_mm"], -40, delta=4)        # the same sign as the knock

    def test_a_hand_that_takes_the_part_is_not_the_push(self):
        """The knock comes with the hand 5 mm above its grip: it closes on the block within the second and lifts it."""
        r = run(dict(JOB, settings=dict(shift=0, knock=40, knock_high=5, knock_push=1)), record=False)["push"]
        self.assertLess(r["touched_at_s"], 1)
        self.assertEqual(r["went_at_s"], round(min(r["went_at_s"], r["touched_at_s"]), 2))       # read no later than the touch
        self.assertLessEqual(r["lean_before_touch_deg"], r["lean_deg"])
        held = run(dict(JOB, settings=dict(shift=0, knock=40, knock_at=2.6, knock_push=1)), record=False)["push"]
        self.assertEqual((held["touched_at_s"], held["went_mm"], held["lean_before_touch_deg"]), (0.0, 0.0, 0.0))       # it had it already

    def test_the_other_knock_says_nothing_of_a_push(self):
        self.assertNotIn("push", run(dict(JOB, settings=dict(shift=0, knock=40)), record=False))
        self.assertNotIn("push", run(dict(JOB, settings=dict(shift=0, knock_push=1)), record=False))       # no knock, so nothing is pushed

    def test_refused(self):
        with self.assertRaisesRegex(ValueError, "fixed in place"):
            run(dict(JOB, task="drawer", settings=dict(knock=30, knock_push=1)), record=False)
        with self.assertRaisesRegex(ValueError, "Choose 0 or 1 for knock_push"):
            run(dict(JOB, settings=dict(knock=30, knock_push=0.5)), record=False)
        run(dict(JOB, task="drawer", settings=dict(knock_push=1)), record=False)        # without a knock the line means nothing


if __name__ == "__main__":
    unittest.main()
