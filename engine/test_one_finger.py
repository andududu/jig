"""Hands whose jaws don't meet press a small button with one finger."""
import unittest

from .bodies import BODIES, spots
from .brains.base import View
from .run import TASKS, clean


def presses(body):
    """The turn of the hand, and how far beside each button's middle it presses, in mm."""
    import numpy as np
    job = TASKS["sequence"](clean(dict(body=body, brain="watch", task="sequence"))["settings"])
    job.body, job.spots = body, spots(body, "sequence")
    row = BODIES[body]
    job.opening = row.get("hand", row).get("opening")
    view = View({n: np.array(p, float) for n, p in job.usual().items()}, np.zeros(3), True)
    steps = [s for s in job.steps() if s.name.startswith("Press ")]
    return steps[0].yaw, [round(float((s.to(view) - view.at("panel"))[1]) * 1000, 1) for s in steps]


class TestOneFinger(unittest.TestCase):
    def test_a_hand_that_closes_presses_with_its_middle_as_before(self):
        yaw, beside = presses("ur5e")
        self.assertGreater(yaw, 1.5)
        self.assertEqual(beside, [0, 0, 0])


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)



if __name__ == "__main__":
    unittest.main()
