"""Boxes a little off square: since 29 December 2026 a hand keeps its usual grip on them, which can be across the longer side."""
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from .check_job import KEPT, check, closes_on


def said(body="panda", task="tray", **settings):
    return [(p["level"], p["kind"], p["short"], p["text"]) for p in check(dict(body=body, brain="watch", task=task, settings=dict(dict(shift=0), **settings)))]


class KeptBoxes(unittest.TestCase):

    def test_the_table_has_the_five_arms(self):
        table = json.loads(Path(__file__).with_name("measured_kept.json").read_text())
        self.assertEqual(table, KEPT)
        self.assertEqual(sorted(table["arms"]), ["gen3", "iiwa", "panda", "ur5e", "xarm7"])
        for arm, row in table["arms"].items():
            self.assertEqual(row["boxes"], 6, arm)
            self.assertLess(row["ratio"][0], row["ratio"][1], arm)

    def test_a_box_held_across_its_longer_side_is_answered_like_a_cube_that_wide(self):
        """On 250 fresh runs (30 December): "will fail" 31 times and all 31 failed; nothing said 184 times and all passed;
        too close to call 35 times, 24 passed and 11 failed."""
        self.assertEqual(said(depth=44), [])
        self.assertEqual(said(depth=58, mass=700, grip=0.1), [])
        (level, kind, short, text), = said(depth=58, mass=1200, grip=0.1)
        self.assertEqual((level, kind, short), ("error", "squeeze", "Grip too weak: needs 59 N, has 40 to 45 N."))
        self.assertEqual([(a[0], a[1]) for a in said(depth=58, mass=900, grip=0.1)], [("warning", "squeeze")])

    def test_what_was_not_run_held_that_way_stays_open(self):
        for task, settings, word in (("tray", dict(depth=44, offset=10), "with the weight in the middle"),      # a weight off centre
                                     ("stack", dict(depth=50), "into the tray"),                            # another job
                                     ("tray", dict(size=70, depth=76), "25 to 65 mm on their narrow side")):    # wider than anything run
            notes = [a for a in said(task=task, **settings) if a[1] == "unknown"]
            self.assertEqual(len(notes), 1, (task, settings))
            self.assertIn("so it closes on this one's", notes[0][3])
            self.assertIn(word, notes[0][3], (task, settings))
            self.assertIn("the side the fingers close on, weight and friction were checked", notes[0][3])


if __name__ == "__main__":
    unittest.main()
