"""A run that MuJoCo's box contact has spoilt is done again, and says so; every other run keeps its number.

From MuJoCo 3.12.0 on nothing is thrown any more: then the same runs pass at the first go, and nothing is done again."""
import importlib.util
import unittest
from pathlib import Path

from .run import Ghosts, build, clean, geoms, run

VISITOR = dict(body="gen3", brain="watch", task="tray", seed=16, settings=dict(size=75, depth=45, height=190, mass=480, grip=0.7, shift=0))


class TestGhosts(unittest.TestCase):
    def test_the_visitors_box_stands_where_it_was_put(self):
        out = run(clean(VISITOR), False)        # as a box it stood in the tray and then flew 754 mm
        self.assertTrue(out["passed"], out["why"])
        self.assertEqual("box_as_mesh" in out, Ghosts.FAULTY)

    def test_an_ordinary_cube_too(self):
        out = run(clean(dict(body="panda", brain="watch", task="tray", seed=234, settings=dict(look=1, size=51, shift=63.55, knock=42.9898, knock_high=113.5))), False)
        self.assertTrue(out["passed"], out["why"])
        self.assertEqual("box_as_mesh" in out, Ghosts.FAULTY)     # 95 mm deep in the tray's wall for one step

    def test_a_thrown_cylinder_is_done_again_with_the_older_collisions(self):
        out = run(clean(dict(body="iiwa", brain="watch", task="tray", settings=dict(shape=1, size=25, height=220, mass=100, grip=0.8, shift=0))), False)
        self.assertTrue(out["passed"], out["why"])      # it stood in the tray and then left at 15 m/s
        self.assertEqual("older_collisions" in out, Ghosts.FAULTY)
        self.assertNotIn("box_as_mesh", out)

    def test_a_usual_run_is_not_done_again(self):
        self.assertNotIn("box_as_mesh", run(clean(dict(body="ur5e", brain="watch", task="tray", settings=dict(shift=60))), False))

    def test_it_is_drawn_as_the_box_it_is(self):
        plain, solid = (geoms(build(clean(VISITOR), solid=s)[1], "gen3") for s in (False, True))
        self.assertEqual(plain, solid)


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)



if __name__ == "__main__":
    unittest.main()
