"""A block a few millimetres off square is taken like a square one: the hand keeps its usual grip while the block fits it
and is not clearly longer than wide (LONG and ROOM in tasks/_part.py). Hands that lose by it keep a line of their own."""
import unittest

from .bodies import BODIES, spots
from .run import clean, run
from .tasks._part import LONG, ROOM


def sort(body, **block):
    return run(clean(dict(body=body, brain="watch", task="sort", seed=0, settings=block)), False)


class Keep(unittest.TestCase):
    def test_the_numbers_are_the_ones_that_were_counted(self):
        # 29 Dec: 6,020 runs each way on 20 hands, then 1,020 on three more. Change them only with a new count.
        self.assertEqual((LONG, ROOM), (1.5, 2))

    def test_hands_that_lose_by_keeping_their_grip_have_a_line_of_their_own(self):
        # keeping its grip the Allegro sorted 4 of 20 at 52 by 40 mm, the Koch stacked none of 20 at 45 by 40.5 mm,
        # and the SO-ARM100 sorted 9 of 20 at 40 by 44 mm where turned it sorts 15
        self.assertEqual([spots(b, "sort").get("keep_grip") for b in ("allegro", "koch", "so100")], [0, 0, 42])
        out = sort("allegro", size=52, depth=40)
        self.assertTrue(out["passed"], out["why"])


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
