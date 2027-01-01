"""Check the split without simulating or grading any held-back starts."""
import hashlib
import json
import unittest
from itertools import islice

from .picture_starts import KNOCKS, TEST, WATCH, lists, training


class PictureStarts(unittest.TestCase):
    def test_original_tray_lists(self):
        def digest(rows):
            return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()

        self.assertEqual(digest(TEST), "fc85cc39c1922ea2289941eed8b17b1368771808b48223c500d4f4b37d44e968")
        self.assertEqual(digest(WATCH), "186adc1f604e6ae61b429194e5b4ebbfb70dc5f68f511a9cc6d35a726a7b8ab5")
        self.assertEqual(lists("tray", "panda"), (TEST, WATCH))
        self.assertEqual(len(KNOCKS), 50)
        self.assertGreater(len({s["knock_at"] for s in KNOCKS if s["knock"]}), 25)

    def test_separate_starts(self):
        for task in ("tray", "stack", "drawer"):
            for body in ("panda", "ur5e"):
                with self.subTest(task=task, body=body):
                    tests, watch = lists(task, body)
                    self.assertEqual((len(tests), len(watch)), (50, 12))
                    held = tests + KNOCKS if (task, body) == ("tray", "panda") else tests     # the UR5e has its own fifty
                    for seed in (1, 72):
                        def draw():
                            return list(islice(training(seed, task=task, body=body), 400))

                        rows = draw()
                        self.assertEqual(rows, draw())
                        for a, b, distance in ((rows, held, 1), (rows, watch, 0.5), (watch, held, 1)):
                            self.assertGreaterEqual(min(abs(s["shift"] - t["shift"]) for s in a for t in b), distance)
                        self.assertTrue(all(s["look"] == 1 and abs(s["shift"]) <= 100 for s in rows))
                        knocked = [s for s in rows if s["knock"]]
                        self.assertEqual(len(knocked), 300 if (task, body) == ("tray", "panda") else 200)
                        self.assertTrue(all(20 <= abs(s["knock"]) <= 60 and 0.4 <= s["knock_at"] <= 2.4
                                            for s in knocked))
                        key, lo, hi = {"tray": ("size", 30, 55), "stack": ("size", 38, 52),
                                       "drawer": ("open", 70, 130)}[task]
                        self.assertTrue(all(lo <= s[key] <= hi for s in rows))

    def test_replace_failed_knock(self):
        starts = training(task="stack", indices=[0, 1, 1, 2])
        self.assertEqual([bool(s["knock"]) for s in starts], [False, True, True, False])
