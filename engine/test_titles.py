"""A run's name says at a glance which one it is."""
import unittest

from .run import BODIES, BRAINS, TASKS, clean
from .titles import ROBOT, batch, title


TRAINED = dict(body="ur5e", brain="diffusion", task="tray", settings=dict(knock=40, knock_at=1.2))       # not through clean(): the model is only there where the model server is


def name(body="panda", task="tray", brain="watch", **settings):
    more = {k: settings.pop(k) for k in ("sim", "believed", "force") if k in settings}
    return title(clean(dict(body=body, brain=brain, task=task, settings=settings, **more)))


class TestTitles(unittest.TestCase):

    def test_batches(self):
        c = clean(dict(body="panda", brain="watch", task="tray"))
        self.assertEqual(batch("many", c, ["mass", "grip", "shift", "mass"]), "Panda tray, weight × friction")
        self.assertEqual(batch("many", c, ["shift"]), "Panda tray, many places")
        rod = dict(c, object="Recheck rod")
        self.assertEqual(batch("many", rod, ["size"]), "Panda tray, recheck rod, width")
        self.assertEqual(batch("many", rod, ["shift"]), "Panda tray, recheck rod")
        self.assertEqual(batch("compare", c, ["shift"]), "All robots, tray")
        # Five batches of one visitor were all called "SO-101 tray, 30 mm": the script's and the trained brain's, near and far, and at two grip forces.
        cube = clean(dict(body="so101", brain="watch", task="tray", settings=dict(size=30, mass=20)))
        learned, far = dict(cube, brain="trained-20261230-051309-aa11"), dict(cube, survive=dict(shift=[-100, -61]))
        self.assertEqual([batch("many", x, ["shift"]) for x in (cube, learned, far, dict(learned, survive=far["survive"]), dict(cube, force=20))],
                         ["SO-101 tray, 30 mm", "SO-101 tray, trained, 30 mm", "SO-101 tray, 30 mm, −100 to −61 mm", "SO-101 tray, trained, 30 mm, −100 to −61 mm", "SO-101 tray, 30 mm, 20 N"])

    def test_every_choice_has_a_short_one(self):
        for body in BODIES:
            for task in TASKS:
                self.assertLessEqual(len(title(dict(body=body, brain="watch", task=task))), 30)
        for brain in BRAINS:
            self.assertTrue(title(dict(body="panda", brain=brain, task="tray")).startswith("Panda tray"))
        self.assertEqual(title(dict(body="gone", brain="gone", task="gone")), "gone gone")      # an old run of something that has left the page


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
