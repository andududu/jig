"""Check the recording labels independently of how well a particular network trains."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import numpy as np

from .brains.base import Now
from .brains.trained import Trained
from .learn import pairs
from .train import fit, stable_actions


def reach(offset):
    # The hand gets closer to the target than the panel centre. The
    # two destinations have the same height, speed and grip.
    x = np.linspace(.35, .49, 10)
    hand = np.column_stack((x, np.zeros_like(x), np.full_like(x, .12)))
    panel = np.tile([.45, 0, .05], (len(x), 1))
    command = np.tile([.45 + offset, 0, .11, 0, 1, .2], (len(x), 1))
    return pairs(dict(hand=hand, seen=panel[:, None], names=["panel"], command=command, done=np.zeros(len(x))))


class Targets(unittest.TestCase):
    def test_offset_stays_with_panel(self):
        x, a, _, _ = reach(.06)
        self.assertEqual(set(a[:, 0]), {0, 1})
        moves = stable_actions(x[:, :6].reshape(-1, 2, 3), a)
        np.testing.assert_allclose(moves[:, 0], 1)
        np.testing.assert_allclose(moves[:, 1], .06)
        np.testing.assert_array_equal(moves[:, 3:], a[:, 3:])

    def test_lift_stays_with_hand(self):
        x, a, _, _ = reach(.06)
        a[-1, :3] = 0
        moves = stable_actions(x[:, :6].reshape(-1, 2, 3), a)
        np.testing.assert_array_equal(moves[-1], a[-1])

    def test_separate_destinations_and_legacy_files(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.npz"
            examples = [reach(.06), reach(-.06)]
            fit(examples, path, steps=1)
            with np.load(path) as net:
                self.assertEqual(net["version"], 2)
                np.testing.assert_allclose(net["actions"][:, :3], [[1, -.06, 0], [1, .06, 0]])
            task = SimpleNamespace(__module__="engine.tasks.test", FIELDS=[])
            cls = type("Test", (Trained,), dict(weights=path, JOBS=("test",), RANGES={}, LEARNED=[]))
            now = Now(0, np.array([.41, 0, .12]), {"panel": np.array([.55, .1, .05])})
            move = cls(task, {}).act(now)
            self.assertAlmostEqual(abs(move.pos[0] - .55), .06)
            self.assertAlmostEqual(move.pos[1], .1)
            fit(examples, path, steps=1, legacy=True)
            with np.load(path) as net:
                self.assertNotIn("version", net)
                self.assertIn(0, net["actions"][:, 0])
                self.assertEqual(net["actions"].shape[1], 8)
            self.assertTrue(np.isfinite(cls(task, {}).act(now).pos).all())
            np.savez(path, version=99)
            with self.assertRaisesRegex(ValueError, "Unknown version"):
                cls(task, {})

    def test_centred_fit_is_identical(self):
        with TemporaryDirectory() as folder:
            old, new = Path(folder) / "old.npz", Path(folder) / "new.npz"
            fit([reach(0)], old, steps=1, legacy=True)
            fit([reach(0)], new, steps=1)
            with np.load(old) as a, np.load(new) as b:
                self.assertEqual(sorted(a), sorted(b))
                for name in a:
                    np.testing.assert_array_equal(a[name], b[name])


from .needs import needs  # noqa: E402

setUpModule = needs("torch", robots=True)
