"""The script with the camera has its own counts (camera_counts.json), and the check says them. Nothing is simulated."""
import unittest

from .brains import BRAINS
from .check_job import CAMERA, check
from .run import BODIES, TASKS, lacks


def said(body, task, brain="camera", **settings):
    return [(p["level"], p["short"]) for p in check(dict(body=body, brain=brain, task=task, seed=0, settings=settings))]


class CameraCounts(unittest.TestCase):
    def test_every_job_its_menu_offers_is_counted_on_every_robot(self):
        self.assertLessEqual(set(CAMERA["jobs"]), set(BRAINS["camera"]["jobs"]))
        for task, row in CAMERA["jobs"].items():
            self.assertEqual(set(row) & set(BODIES), {b for b in BODIES if task not in lacks(b) and BODIES[b].get("hands", 1) >= TASKS[task].HANDS}, task)
            self.assertTrue(all(0 <= n <= CAMERA["of"] for n in row.values()), task)

    def test_the_count_is_said_for_exactly_that_choice(self):
        line = "Past runs in MuJoCo 4.2.0 · {} of 20 passed with the camera."
        for body, task in (("panda", "tray"), ("leap", "peg"), ("allegro", "push"), ("g1", "drawer"), ("xarm7", "table")):
            self.assertEqual(said(body, task), [("note", line.format(CAMERA["jobs"][task][body]))], (body, task))
        for other in (said("panda", "push", shift=95), said("panda", "push", look=1), said("panda", "push", "watch"), said("panda", "push", "glance")):
            self.assertFalse(any("with the camera" in short for _, short in other), other)

    def test_a_reason_from_a_table_keeps_its_place_and_gets_the_count(self):
        (level, short), *_ = said("allegro", "peg")
        self.assertEqual((level, short[-26:]), ("warning", " 0 of 20 past runs passed."))


if __name__ == "__main__":
    unittest.main()
