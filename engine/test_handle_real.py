"""The real drawer handle (Ganter GN 528): its weight, that it is screwed on and doesn't give, and the room behind its bar."""
import unittest
from unittest.mock import patch

import mujoco
import numpy as np

from . import props
from . import run as R
from .tasks import drawer
from .tasks.drawer import PRODUCT, part


class RealHandle(unittest.TestCase):
    def test_it_is_the_makers_and_fixed_to_the_front(self):
        _, m, _ = R.build(R.clean(dict(body="panda", brain="watch", task="drawer", seed=0, settings=dict(shift=0))))
        d = mujoco.MjData(m)
        mujoco.mj_forward(m, d)
        use, pull, slider = props.product(PRODUCT)["use"], m.body("pull").id, m.body("slider").id
        self.assertAlmostEqual(m.body_mass[pull] * 1000, 24, 2)
        self.assertEqual((m.body_jntnum[pull], m.body_jntnum[m.body("handle").id]), (0, 0))
        board = max(d.geom_xpos[g][0] - m.geom_size[g][0] for g in range(m.ngeom) if m.geom_bodyid[g] == slider and m.geom_type[g] == mujoco.mjtGeom.mjGEOM_BOX and m.geom_size[g][0] < 0.01)
        bar = d.body("handle").xpos[0] + use["grip_half_size"][0]
        self.assertAlmostEqual(board - bar, use["clearance"], 4)        # the room a finger has
        self.assertTrue(np.allclose(d.body("handle").xpos, d.xpos[pull] + use["grip"]))

    def test_it_sits_fully_on_the_front(self):
        _, m, _ = R.build(R.clean(dict(body="panda", brain="watch", task="drawer", seed=0, settings=dict(shift=0))))
        d = mujoco.MjData(m)
        mujoco.mj_forward(m, d)
        span = lambda g: (d.geom_xpos[g] + d.geom_xmat[g].reshape(3, 3) @ m.geom_aabb[g, :3], np.abs(d.geom_xmat[g].reshape(3, 3)) @ m.geom_aabb[g, 3:])
        of = lambda name: [span(g) for g in range(m.ngeom) if m.geom_bodyid[g] == m.body(name).id and (name != "pull" or not m.geom_contype[g])]        # the handle as one sees it
        board = next((c, h) for c, h in of("slider") if h[0] < 0.01)
        for axis in (1, 2):
            low, high = min((c - h)[axis] for c, h in of("pull")), max((c + h)[axis] for c, h in of("pull"))
            self.assertGreater(low, (board[0] - board[1])[axis])
            self.assertLess(high, (board[0] + board[1])[axis])

    def test_a_knock_on_the_way_down_does_not_leave_the_hand_on_the_foot(self):
        for knock, at in ((50, 1.15), (-50, 1.1)):
            with self.subTest(knock=knock, at=at):
                r = R.run(R.clean(dict(body="panda", brain="watch", task="drawer", seed=0, settings=dict(shift=0, knock=knock, knock_at=at, open=80))), False)
                self.assertTrue(r["passed"], r["why"])

    def test_a_hand_that_presses_on_the_cabinet_fails_and_says_so(self):
        go = lambda: R.run(R.clean(dict(body="panda", brain="watch", task="drawer", seed=0, settings=dict(shift=0))), False)
        fine = go()
        self.assertTrue(fine["passed"], fine["why"])
        self.assertEqual([c["got"] for c in fine["checks"] if c["key"] == "press"], [0])
        with patch.object(drawer, "HEIGHT", 0.080):        # where the handle sat before: the drawer opens, and the hand hits the cabinet
            bad = go()
        self.assertEqual([c["key"] for c in bad["checks"] if not c["passed"]], ["press"])
        self.assertRegex(bad["why"], r"^The hand pressed on the cabinet with \d+ N, 30 allowed\.$")

    def test_parts_have_names_a_visitor_knows(self):
        for name, said in dict(r_g_link_1_4_distal="thumb", r_g_th_ds="thumb", r_g_link_4_4_distal="ring finger", r_right_hand_index_1_link="index finger", r_g_left_spring_link="hand",
                               r_g_left_follower="gripper's finger", r_moving_jaw_so101_v1="gripper's finger", r_hand="hand", r_link5="arm", r_wrist_2_link="arm").items():
            self.assertEqual(part(name), said, name)

    def test_says_how_far_the_drawer_came(self):
        go = lambda body: R.run(R.clean(dict(body=body, brain="watch", task="drawer", seed=0, settings=dict(shift=0))), False)["why"]
        self.assertRegex(go("g1"), r"^The gripper closed on nothing\. The drawer came out 12\d mm at most and was 11\d mm open at the end, 120 asked\.$")
        self.assertRegex(go("talos"), r"^The gripper closed on nothing\. The drawer was \d+ mm open at the end, 120 asked\.$")       # it stayed where it had come to
        task = drawer.Drawer(R.clean(dict(body="panda", brain="watch", task="drawer"))["settings"])
        task.farthest, task.ended = 0.4, 0.2
        self.assertEqual(task.failure_detail(), "")         # it never moved: nothing to add

    def test_more_than_the_runners_have_is_said_as_that(self):
        """It said "The gripper closed on nothing" beside a drawer that was open all the way (1 January 2027)."""
        r = R.run(R.clean(dict(body="panda", brain="watch", task="drawer", seed=0, settings=dict(shift=0, open=160))), False)
        self.assertFalse(r["passed"])
        self.assertEqual(r["why"], "The drawer opened as far as it goes, 150 mm. 160 were asked.")

    def test_two_parts_are_said_as_the_robot(self):
        task = drawer.Drawer(R.clean(dict(body="panda", brain="watch", task="drawer"))["settings"])
        task.hardest = 40.0, {("thumb", "cabinet"): 25.0, ("index finger", "front"): 15.0}
        self.assertEqual(task.words(dict(key="press", got=40.0, limit=30)), "The robot pressed on the cabinet and the front with 40 N, 30 allowed, hardest with the thumb.")
        task.hardest = 30.02, {("thumb", "cabinet"): 30.02}
        self.assertEqual(task.words(dict(key="press", got=30.02, limit=30)), "The thumb pressed on the cabinet with 30.02 N, 30 allowed.")


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
