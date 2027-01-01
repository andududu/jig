"""The recording says where the brain believes the thing it is handling to be, frame by frame, and only what the brain really holds."""
import base64
import unittest
import unittest.mock

import numpy as np

from . import brains
from .brains.base import Brain, Move
from .run import clean, run


def recorded(brain, **settings):
    r = run(clean(dict(body="panda", brain=brain, task="tray", seed=3, settings=settings)))
    poses = np.frombuffer(base64.b64decode(r["poses"]), np.float32).reshape(r["frames"], -1, 7)
    return r, poses


def off(r, poses, name="block"):
    """Per frame in which the brain is handling that thing: mm between where it believes it to be and where it is, on the table's plane."""
    return [(i, 1000 * float(np.linalg.norm(np.array(e["pos"][:2]) - poses[i, e["body"], :2]))) for i, e in enumerate(r["thinks"]) if e and e["name"] == name]


class Thinks(unittest.TestCase):
    def test_one_entry_a_frame_and_the_thing_in_hand(self):
        r, poses = recorded("watch", shift=40)
        self.assertEqual(len(r["thinks"]), r["frames"])
        names = [e["name"] for e in r["thinks"]]
        self.assertEqual(list(dict.fromkeys(names)), ["block", "tray"])       # the block until it has it, then the tray it carries it to
        self.assertEqual(set(r["thinks"][0]), {"name", "body", "pos"})         # a place, no turn: no brain holds one
        self.assertLess(max(mm for _, mm in off(r, poses)), 1.5)                # told the place 50 times a second: its idea sits on the block

    def test_one_look_stays_behind_after_a_knock(self):
        r, poses = recorded("glance", shift=0, knock=40, knock_at=1.2)
        gaps = dict(off(r, poses))
        before = [mm for i, mm in gaps.items() if i / r["fps"] < 1.1]
        after = [mm for i, mm in gaps.items() if i / r["fps"] > 1.5]
        self.assertLess(max(before), 1.5)
        self.assertTrue(after and min(after) > 35, "after the knock its idea of the block is where the block was")

    def test_blind_holds_the_usual_place(self):
        r, poses = recorded("routine", shift=60)
        self.assertAlmostEqual(off(r, poses)[0][1], 60, delta=1.5)

    def test_position_errors_show(self):
        r, poses = recorded("watch", shift=0, blur=20)
        self.assertAlmostEqual(off(r, poses)[0][1], 20, delta=1.5)

    def test_no_field_for_a_brain_that_holds_no_idea(self):
        class Still(Brain):
            name, about = "Stands still", "Holds no idea of where anything is, like a model that works from pictures."

            def act(self, now):
                self.done = now.t > 0.2
                return Move(now.hand, speed=0)

        with unittest.mock.patch.dict(brains.KINDS, still=Still), unittest.mock.patch.dict(brains.BRAINS, still=dict(name=Still.name)):
            r, _ = recorded("still", shift=0)
        self.assertNotIn("thinks", r)
        self.assertNotIn("thinks", run(clean(dict(body="panda", brain="watch", task="tray", settings=dict(shift=0))), False))     # nor without a recording


if __name__ == "__main__":
    unittest.main()
