"""A wrist that cannot turn all the way round takes its quarter turn the way that stays off its stop."""
import unittest

from .bodies import BODIES
from .run import clean, run


class Wrist(unittest.TestCase):
    def test_the_small_arms_stack_a_block_deeper_than_wide(self):
        # 45 by 60 mm: too deep for the 48 mm jaw, so the hand turns a quarter. Turned the usual way the wrist reached its
        # stop on the way to the blue block and the block landed 17 mm off: none of 20 starts passed, on either arm.
        for key in ("so100", "so101"):
            if key in BODIES:
                with self.subTest(key):
                    out = run(clean(dict(body=key, brain="watch", task="stack", seed=0, settings=dict(depth=60))), False)
                    self.assertTrue(out["passed"], out["why"])


if __name__ == "__main__":
    unittest.main()
