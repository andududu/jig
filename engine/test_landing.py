"""How far beside a real button a hand may come down (measured_landing.json, check_job.landed), and when a knock counts."""
import unittest

from .bodies import GRIPPERS
from .check_job import LANDING, check
from .run import BODIES, clean, run


def said(body, task, brain="watch", seed=0, **s):
    return [(p["level"], p["short"]) for p in check(dict(body=body, brain=brain, task=task, seed=seed, settings=s))]


class TestLanding(unittest.TestCase):
    def test_every_direction_has_a_last_pass_and_then_a_failure(self):
        self.assertEqual(LANDING["grippers"], GRIPPERS)       # new hands: measure again
        for task, arms in LANDING["arms"].items():
            for body, row in arms.items():
                self.assertIn(body, BODIES)
                self.assertEqual(len(row), 16)
                for good, bad, *again in row:
                    self.assertTrue(0 <= good < bad <= 32 and all(x > bad for x in again), (task, body, good, bad, again))

    def test_it_depends_on_the_direction(self):
        """The SO-ARM100 at the single button: one of its fingers stands still, so it may be 25 mm off to one side and 4 mm to the other."""
        self.assertEqual(said("so100", "button", "routine", shift=15), [("note", "Past runs with errors like this one: 15 mm off, up to 25 mm works.")])
        self.assertEqual(said("so100", "button", "routine", shift=-15), [("error", "Hand lands 15 mm off; at most 4 mm.")])

    def test_a_knock_counts_only_while_the_hand_comes_down_and_presses(self):
        knocked = lambda at, far=40: said("panda", "button", knock=far, knock_at=at)
        self.assertEqual(knocked(0.6), [("note", "Past runs with knocks like this one: it comes before the hand goes down.")])
        self.assertEqual(knocked(3), [("error", "Knocked 40 mm as it presses; at most 25 mm.")])
        self.assertEqual(knocked(3, 15), [("note", "Past runs with errors like this one: 15 mm off, up to 25 mm works.")])
        self.assertEqual(knocked(5), [("note", "Past runs with knocks like this one: it comes after the press.")])
        self.assertEqual(knocked(1.7)[0][0], "warning")       # right at the start it may still get there

    def test_an_error_that_jumps_makes_it_less_sure(self):
        self.assertEqual(said("ur5e", "sequence", blur=18)[0][0], "note")
        self.assertEqual(said("ur5e", "sequence", blur=18, shake=8)[0][0], "warning")

    def test_the_page_shows_it_for_every_robot(self):
        """The page keeps "aim" back for robots without measured grip rules. The SO-101 with a position error of 10 mm said "Not checked" there, seen on 1 January 2027."""
        for body in ("so101", "g1", "panda"):
            self.assertEqual({p["kind"] for p in check(dict(body=body, brain="watch", task="sequence", seed=0, settings=dict(blur=30))) if p["level"] != "note"}, {"blind"}, body)

    def test_the_advice_is_a_smaller_error(self):
        """It said "No single setting fixes this", seen on the page on 1 January 2027."""
        for body, task, s in (("so101", "sequence", dict(blur=10)), ("g1", "sequence", dict(blur=25)), ("panda", "button", dict(knock=40, knock_at=3))):
            (p,) = check(dict(body=body, brain="watch", task=task, seed=0, settings=s))
            self.assertRegex(p["fix"], "Position error, steady|steady position error|Knocked while", (body, task))
            self.assertTrue(p["changes"], (body, task))

    def test_it_is_silent_where_nothing_was_run(self):
        for s in (dict(blur=5, spring=2.0), dict(blur=5, knock=20), dict(blur=5, look=1)):
            self.assertFalse(any("mm works" in x or "; at most" in x for _, x in said("panda", "button", **s)), s)
        self.assertFalse(any("mm works" in x for _, x in said("talos", "button", blur=5)))       # its limits come and go
        self.assertFalse(any("knocks like" in x or "; at most" in x for _, x in said("panda", "sequence", knock=40)))       # when a knock counts with three buttons was not measured

    def test_the_aloha_says_that_its_count_hangs_on_mujoco(self):
        for task in ("sequence", "button"):
            (p,) = check(dict(body="aloha", brain="watch", task=task, settings={}))
            self.assertTrue(p["short"].endswith("passed with the usual settings; in Drake 0 of 20."), p["short"])
            self.assertIn("friction that holds", p["text"])

    def test_the_xarm_7s_crank_says_that_half_its_count_hangs_on_joint_friction(self):
        """1 January 2027: the side load lands on the limit, so it is 10 of 20 and not none."""
        (p,) = check(dict(body="xarm7", brain="watch", task="crank", settings={}))
        self.assertIn("; with joint friction that holds 10 of 20.", p["short"])

    def test_two_of_those_runs_again(self):
        """If this fails, the press or a hand has changed, and measured_landing.json has to be measured again."""
        for shift, passes in ((18, True), (24, False)):
            self.assertEqual(run(clean(dict(body="ur5e", brain="routine", task="button", seed=0, settings=dict(shift=shift))), False)["passed"], passes)


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
