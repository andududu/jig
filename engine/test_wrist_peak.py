"""An axis maximum from a different instant cannot increase a sample's total force."""
import unittest
from types import SimpleNamespace

from .sensors import Wrench


class TestWristPeak(unittest.TestCase):
    def test_disjoint_and_simultaneous_peaks(self):
        w = SimpleNamespace(COLUMNS=Wrench.COLUMNS, product={"key": "test"}, hz=100, noise=None, fine=None, beyond=False,
                            rows=[[0.01, 3, 0, 0, -3, 4, 0], [0.02, 0, -4, 0, 0, 0, -1]])
        for series in (True, False):
            result = Wrench.report(w, series)
            self.assertEqual(result["most"], dict(force=5, torque=5.099))
            self.assertEqual(result["peak"], dict(force=4, torque=5))
        w.rows = []
        self.assertEqual(Wrench.report(w, False)["peak"], dict(force=0, torque=0))
