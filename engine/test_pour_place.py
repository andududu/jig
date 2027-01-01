"""The jug has to come back to where it stood in this run, not to where it usually stands."""
import unittest
from unittest import mock

import numpy as np

from . import run as R


class TestPourPlace(unittest.TestCase):
    def test_a_jug_that_starts_elsewhere_is_measured_from_there(self):
        place, first = R._place, [True]

        def moved(m, d, name, offset):
            place(m, d, name, offset)
            if first[0]:
                first[0] = False
                for part in ("jug", "bead0", "bead1", "bead2", "bead3"):
                    place(m, d, part, np.array([0, 0.06, 0]))

        with mock.patch.object(R, "_place", moved):
            out = R.run(R.clean(dict(body="ur5e", brain="watch", task="pour", settings=dict(shift=0))), False)
        self.assertTrue(out["passed"], out["why"])
        self.assertLess(next(c["got"] for c in out["checks"] if c["key"] == "off"), 5)


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
