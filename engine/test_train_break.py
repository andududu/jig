"""Regression cases for training from the page. No simulation or worker needed."""
import unittest
from types import SimpleNamespace

from . import train
from .run import clean


class HeldOutStarts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tests = train.lists("tray", "panda")
        cls.first = cls.tests[0]["cases"][0][1]

    def picked(self, **settings):
        return clean(dict(self.first, brain="watch", settings=self.first["settings"] | settings))

    def test_unused_knock_controls(self):
        self.assertEqual(self.first["settings"]["knock"], 0)
        for change in (dict(knock_at=1.7), dict(knock_high=100), dict(knock_push=1)):
            with self.subTest(change=change):
                self.assertTrue(train.same_start(self.picked(**change), self.tests))

    def test_script_does_not_see_the_lighting(self):
        self.assertTrue(train.same_start(self.picked(look=1), self.tests))

    def test_explicit_dimensions_of_the_same_cube(self):
        # Zero height and depth both mean the width in tasks/_part.py.
        width = self.first["settings"]["size"]
        self.assertTrue(train.same_start(self.picked(depth=width, height=width), self.tests))

    def test_inclusive_distance_limit(self):
        shift = self.first["settings"]["shift"]
        self.assertTrue(train.same_start(self.picked(shift=shift + train.SAME), self.tests))
        self.assertFalse(train.same_start(self.picked(shift=shift + train.SAME + .0001), self.tests))


class SavedRunRules(unittest.TestCase):
    def test_picked_runs_keep_their_own_verdict_rule(self):
        rule = dict(done=[["off", "<=", 20]], never=[])
        rows = {str(i): dict(config=clean(dict(body="panda", task="tray", brain="watch",
                                                settings=dict(shift=i))), own=rule, passed=True)
                for i in range(4)}
        server = SimpleNamespace(store=SimpleNamespace(load=rows.__getitem__))
        _, _, saved = train.pick(dict(runs=list(rows)), server)
        self.assertEqual(saved, rule)
