"""How deep the cups must nest: the usual 40 mm, less for straighter walls, never more."""
import unittest

from .run import TASKS, clean
from .tasks.cups import required_depth


class TestTheCupsMark(unittest.TestCase):
    def test_the_usual_cups_keep_their_mark(self):
        self.assertEqual(required_depth(22), 40.0)
        self.assertEqual([required_depth(t) for t in (24, 26)], [40.0, 40.0])       # never more than 40

    def test_straighter_walls_ask_for_less(self):
        marks = [required_depth(t) for t in (6, 8, 10, 14, 18, 22)]
        self.assertEqual(marks, sorted(marks))
        self.assertAlmostEqual(marks[0], 10.9, places=1)
        self.assertAlmostEqual(marks[4], 37.6, places=1)

    def test_walls_that_allow_no_depth_keep_the_old_mark(self):
        self.assertEqual(required_depth(4), 40.0)        # nothing nests there, and zero depth must never pass

    def test_the_check_reads_the_mark_of_its_own_cups(self):
        job = TASKS["cups"](clean(dict(body="panda", brain="watch", task="cups", settings=dict(taper=10)))["settings"])
        depth = next(c for c in job.checks() if c[1] == "depth")
        self.assertAlmostEqual(depth[3], required_depth(10))
        self.assertIsInstance(depth[3], float)


if __name__ == "__main__":
    unittest.main()
