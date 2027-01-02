"""A knock set by the hand's height that will not come: the check says so from the measured heights (measure_knock_high.py)."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from .check_job import HIGH, check


def said(body="panda", brain="watch", task="door", **settings):
    return [(p["level"], p["kind"], p["short"], p["text"], p.get("fix")) for p in check(dict(body=body, brain=brain, task=task, settings=settings))]


class KnockByHeight(unittest.TestCase):
    def test_the_table_has_five_arms_and_the_heights_that_were_found(self):
        """On the drawer the knock did not come at 60 and 80 mm on any robot, on the button not at 5 mm ."""
        table = json.loads(Path(__file__).with_name("measured_knock_high.json").read_text())
        self.assertEqual(table, HIGH)
        self.assertEqual(sorted(table["arms"]), ["gen3", "iiwa", "panda", "ur5e", "xarm7"])
        self.assertEqual({arm: jobs["drawer"]["watch"] for arm, jobs in table["arms"].items() if "drawer" in jobs}, dict(iiwa=95, panda=95, ur5e=95, xarm7=95))       # on the Gen3 it depends on where the drawer stands, so nothing is said
        self.assertTrue(all(jobs["button"]["watch"] > 5 and jobs["peg"]["watch"] > 5 and jobs["sequence"]["watch"] > 5 for arm, jobs in table["arms"].items() if arm != "xarm7"))      # the xArm 7 comes down to 5 mm

    def test_below_the_height_it_first_comes_at_the_check_says_it_will_not_come(self):
        for height in (60, 100, 135):
            (level, kind, short, text, fix), = [a for a in said(knock=20, knock_high=height) if a[1] == "knock"]
            self.assertEqual((level, short, fix), ("note", "This knock will not come.", "Set it to 140 mm or more."), height)
            self.assertIn(f"when the hand is {height} mm above the ", text)
            self.assertIn("the knock first comes at 140 mm", text)
            self.assertIn("says nothing about surviving one", text)
        # the job is then judged as it will run, without the knock: nothing else is said that the job without it does not get
        rest = lambda found: [(a[0], a[1], a[2]) for a in found if a[1] != "knock"]
        self.assertEqual(rest(said(knock=20, knock_high=60)), rest(said()))
        found = lambda: [a[2] for a in said(task="button", knock=10, knock_high=5, shift=0) if a[1] == "knock"]
        self.assertEqual(found(), [])       # the heights are the old button's, so this table is silent until the real one is measured (check_job.CHANGED)
        with patch("engine.check_job.CHANGED", ()):
            self.assertEqual(found(), ["This knock will not come."])
        # the drawer's are the springy handle's, which sat 8 mm higher: silent too, since 1 January 2027
        self.assertEqual([a for a in said(task="drawer", knock=20, knock_high=60) if a[1] == "knock"], [])

    def test_where_it_comes_or_nothing_was_measured_nothing_is_said_about_that(self):
        for body, brain, task, settings in (("panda", "watch", "door", dict(knock=20, knock_high=140)),      # it comes from here on
                                            ("panda", "watch", "door", dict(knock=20, knock_high=60, shift=90)),      # further aside than was run
                                            ("panda", "watch", "tray", dict(knock=20, knock_high=60, height=120)),      # another part: the hand comes down elsewhere
                                            ("so100", "watch", "door", dict(knock=20, knock_high=60)),      # an arm that was not run
                                            ("panda", "watch", "door", dict(knock=20, knock_at=3))):         # a knock by the clock
            self.assertNotIn("knock", {a[1] for a in said(body, brain, task, **settings)}, (body, task, settings))


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
