"""Every start of a scoring pass must get its own look.

The light, colours and camera placement of a run are drawn from the run's seed. On 28 December 2026 a whole pass
shared one seed, so fifty "varied" starts were one look fifty times. These tests fail if that happens again.
"""
import unittest
from unittest import mock

import numpy as np

from . import picture_score
from .picture_starts import KNOCKS, config
from .run import run


class OneLookPerStart(unittest.TestCase):
    def test_every_run_of_a_score_has_its_own_seed(self):
        seen = []

        def fake(cfg, record=True, watch=None):
            seen.append(cfg["seed"])
            return dict(passed=True, why="", tries=1, drops=0)

        with mock.patch.object(picture_score, "run", fake):
            for seed in (0, 1, 2):
                picture_score.score("watch", KNOCKS, None, seed)
            picture_score.score("watch", KNOCKS[17:34], None, 0, first=17)      # a part of a pass gives the same seeds as the whole
        whole, part = seen[:150], seen[150:]
        self.assertEqual(len(set(whole)), 150, "two runs of the three passes share a seed, so they share a look")
        self.assertEqual(part, whole[17:34])

    def test_two_starts_of_one_pass_look_different(self):
        def first_picture(index):
            box = {}

            def watch(now, move, done):
                box.setdefault("top", now.photo("top").astype(int))

            run(config(KNOCKS[index], seed=picture_score.own(0, index)), False, watch)
            return box["top"][:40, :40]         # a corner of the table with nothing on it

        a, b = first_picture(0), first_picture(1)
        self.assertGreater(np.abs(a - b).mean(), 1, "two starts of one pass have the same light and camera placement")

    def test_told_another_opening(self):
        """The wrong-number check tells the drawer model the mirrored opening and leaves everything else alone."""
        import json
        from unittest.mock import patch

        import numpy as np

        from . import brains
        from .brains import models
        from .brains.base import Move, Now
        from .picture_score import mistold
        from .tasks import TASKS

        brains.KINDS.setdefault("diffusion", models.Diffusion)
        brains.BRAINS.setdefault("diffusion", dict(name="Diffusion Policy"))
        wrong = brains.KINDS[mistold("diffusion")]
        with patch.object(models, "get", return_value=["top"]), patch.object(
                models, "post", return_value=(Move([0, 0, 0]), False, [])) as post:
            for kind, told in ((models.Diffusion, 0.13), (wrong, 0.07)):
                brain = kind(TASKS["drawer"](dict(open=130, drag=4, load=500)), {})
                brain.act(Now(0, [0.4, 0, 0.2], {}, lambda c: np.zeros((240, 320, 3)), joints=[0] * 7))
                sent = json.loads(post.call_args.args[1])
                self.assertAlmostEqual(sent["told"][0], told)
                self.assertEqual(len(sent["state"]), 12)

    def test_closings_are_counted_from_the_commands(self):
        """One grip is one closing; opening and closing again is two; a hand that never moves is none."""
        from .picture_score import closings

        self.assertEqual(closings([0, 0, 1, 1, 1, 0, 0]), 1)
        self.assertEqual(closings([0, 1, 1, 0, 0, 1, 1, 0]), 2)
        self.assertEqual(closings([0.45, 0.45, 1.0, 1.0, 0.45, 1.0, 0.45]), 2)
        self.assertEqual(closings([1, 1, 0, 0]), 1)
        self.assertEqual(closings([0.5] * 10), 0)
        self.assertEqual(closings([]), 0)
        # A one-command flip at 1.6 s is two closings by the plain count and one when the hand must have been told
        # to stay open for 0.3 s. A real second grip after a second of "open" counts either way.
        t = [i / 10 for i in range(40)]
        flip = [0] * 15 + [1] + [0] + [1] * 16 + [0] * 7
        self.assertEqual((closings(flip), closings(flip, t, 0.3)), (2, 1))
        again = [0] * 10 + [1] * 5 + [0] * 10 + [1] * 10 + [0] * 5
        self.assertEqual((closings(again), closings(again, t, 0.3)), (2, 2))
        self.assertEqual(closings([1, 1, 0, 0], [0, 0.1, 0.2, 0.3], 0.3), 1)


if __name__ == "__main__":
    unittest.main()


class NumberedCases(unittest.TestCase):
    """A frozen list in a job file: a script runs each case once with the case's seed, a model three times with seeds of its own."""

    def file(self, folder):
        from .job import write
        from .run import clean
        text = write(clean(config(dict(shift=0), "watch", 7)), "two-kinds", cases=[
            dict(name="far 1", settings=dict(shift=-95), seed=751), dict(name="far 2", settings=dict(shift=95), seed=752),
            dict(name="knocked late 1", settings=dict(knock=40, knock_at=2.0), seed=753)])
        path = folder / "two-kinds.job"
        path.write_text(text)
        return path

    def test_seeds_and_tally(self):
        import tempfile
        from pathlib import Path
        asked = []

        def attempt(c):
            asked.append((c["brain"], c["seed"], c["settings"]["shift"], c["settings"]["knock"]))
            return dict(passed=not (c["settings"]["shift"] == 95 and c["seed"] % 1000 == 1), why="", tries=1, drops=0, checks=[])

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(picture_score, "attempt", attempt):
            path = self.file(Path(folder))
            script = picture_score.numbered("watch", path, 3)
            self.assertEqual([a[1] for a in asked], [751, 752, 753])
            self.assertEqual((script["of"], script["draws"], script["every_draw"]), (3, 1, 3))
            asked.clear()
            with mock.patch.dict(picture_score.MODELS, {"sampler": picture_score.MODELS["diffusion"]}):
                model = picture_score.numbered("sampler", path, 3)
                first_calls = list(asked)
                asked.clear()
                single = picture_score.numbered("sampler", path, draw_index=1)
                self.assertEqual(single["draws"], 1)
                self.assertEqual(single["rows"], model["rows"][3:6])
                self.assertEqual(asked, first_calls[3:6])
                asked.clear()
                parts = [picture_score.numbered("sampler", path, draw_index=1, case_slice=part)
                         for part in ("0:1", "1:3")]
                self.assertEqual(parts[0]["rows"] + parts[1]["rows"], single["rows"])
                self.assertEqual(asked, first_calls[3:6])
                for bad in ("1:1", "1:4", "-1:2", ":", "1", "0:1:2"):
                    with self.assertRaises(SystemExit):
                        picture_score.numbered("sampler", path, case_slice=bad)
                self.assertEqual(asked, first_calls[3:6])
        self.assertEqual([a[1] for a in first_calls], [751000, 752000, 753000, 751001, 752001, 753001, 751002, 752002, 753002])
        self.assertEqual([a[2:] for a in first_calls[:3]], [(-95, 0), (95, 0), (0, 40)])
        self.assertEqual((model["passed"], model["of"], model["cases"]), (8, 9, 3))
        self.assertEqual((model["every_draw"], model["some_draws"], model["no_draw"]), (2, 1, 0))
        self.assertEqual(list(model["by_kind"]), ["far", "knocked late"])
        self.assertEqual((model["by_kind"]["far"]["passed"], model["by_kind"]["far"]["every_draw"], model["by_kind"]["far"]["some_draws"]), (5, 1, 1))
        self.assertEqual(picture_score.kind_of("early-negative 12"), "early-negative")

    def test_where_the_hand_was_when_the_knock_came(self):
        knocked = picture_score.attempt(config(dict(shift=0, knock=40, knock_at=1.2), "watch", 3))
        self.assertTrue(knocked["passed"])
        at = knocked["at_knock"]
        self.assertTrue(1.15 < at["t"] <= 1.2, at)
        self.assertTrue(20 < at["hand_z"] < 200, at)
        self.assertEqual(at["touch"], 0, "live tracking is still above the block at 1.2 s")
        self.assertFalse(at["touched"])
        self.assertAlmostEqual(at["above_mm"], at["hand_z"] - 20, delta=25)       # a 40 mm block: its centre is 20 mm up; the two are read a tick apart
        late = picture_score.attempt(config(dict(shift=0, knock=40, knock_at=2.3), "watch", 3))["at_knock"]
        self.assertLess(late["hand_z"], at["hand_z"])
        self.assertGreaterEqual(late["touch"], 1, "by 2.3 s its fingers are on the block")
        self.assertTrue(late["touched"])
        self.assertIsNone(picture_score.attempt(config(dict(shift=0), "watch", 3))["at_knock"])
