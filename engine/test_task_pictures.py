"""Every job on the page has its small picture, and the picture is one the page can use."""
import unittest

import numpy as np
from PIL import Image

from .task_pictures import FOLDER, MOMENTS, SMALL, frame, place
from .tasks import TASKS


class TaskPictures(unittest.TestCase):
    def test_every_job_has_one(self):
        missing = [key for key in TASKS if not place(key).exists()]
        self.assertEqual(missing, [], "run: python -B -m engine.task_pictures")

    def test_square_with_nothing_behind(self):
        for key in TASKS:
            with self.subTest(key):
                picture = Image.open(place(key)).convert("RGBA")
                self.assertEqual(picture.size, (SMALL, SMALL))
                alpha = np.asarray(picture)[..., 3]
                self.assertEqual(int(alpha[[0, 0, -1, -1], [0, -1, 0, -1]].max()), 0, "a corner is not see-through")
                self.assertGreater((alpha > 200).mean(), 0.05, "next to nothing is drawn")

    def test_moment_by_step_name(self):
        out = dict(fps=25, frames=100, steps=[(0.0, "Reach"), (1.0, "Lower it"), (2.0, "Reach"), (3.0, "Lower it")])
        self.assertEqual(frame(out, "Lower it"), 25)
        self.assertEqual(frame(out, "Lower it+0.4"), 35)
        self.assertEqual(frame(out, "Lower it#2+0.4"), 85)
        self.assertEqual(frame(out, 0.5), 50)
        self.assertEqual(frame(out, "Lower it#2+9"), 99)
        with self.assertRaises(SystemExit):
            frame(out, "Carry it")


if __name__ == "__main__":
    unittest.main()
