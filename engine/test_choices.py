"""What the page offers: no robot for a task it has no pose for, and a warning on pairs that never passed."""
import unittest

from . import job
from .check_job import SOLID, SOME
from .run import BODIES, NEVER, TASKS, catalog, clean, lacks


class Choices(unittest.TestCase):
    def test_only_a_missing_brain_points_to_the_python_folder(self):
        text = "body: panda\nbrain: watch\ntask: tray\n"
        fix = job.read(text.replace("watch", "watc")).bad()[0].fix
        self.assertIn("Did you mean watch?", fix)
        self.assertIn("ENGINE_BRAINS", fix)
        for word in ("panda", "tray"):
            self.assertNotIn("ENGINE_BRAINS", job.read(text.replace(word, "unknown")).bad()[0].fix)

    def test_a_task_without_a_pose_is_refused_in_words(self):
        self.assertIn("carry", lacks("talos"))
        with self.assertRaisesRegex(ValueError, "TALOS can't do this task yet"):
            clean(dict(body="talos", brain="watch", task="carry"))
        clean(dict(body="talos", brain="watch", task="tray"))

    def test_a_mistyped_setting_is_refused_with_the_right_names(self):
        with self.assertRaisesRegex(ValueError, r"no setting called friction.*grip \(block friction\)"):
            clean(dict(body="panda", brain="watch", task="tray", settings=dict(friction=0.1)))

    def test_every_pose_has_its_task_on_the_page(self):
        for body, row in catalog()["bodies"].items():
            self.assertFalse({t for t in row["lacks"] if not TASKS[t].refuses(body)} & set(BODIES[body].get("stance", {})), body)       # a job only some arms may do says so itself

    def test_whoever_passed_none_of_20_has_a_line_in_the_menu(self):
        """The counts with real products stand under some, and the menu read only the pairs that never passed: five robots lost their mark for the mug, eleven for the plate rack
        (31 December 2026). It says "0 of 20 passed" for them, not "hasn't passed yet": the DG-5F passes the cups 15 times of 20 with the script that looks once."""
        rows = catalog()["bodies"]
        for (body, task), (_, passed) in SOME.items():
            if body in BODIES and task in TASKS and task not in lacks(body) and BODIES[body].get("hands", 1) >= TASKS[task].HANDS:       # the first cut has a record and is off the menu
                self.assertEqual(task in rows[body]["none"], passed == 0, f"{body} {task}: {passed} of 20")
        for body, row in rows.items():
            self.assertFalse(set(row["none"]) & (set(row["never"]) | set(SOLID.get(body, ()))), body)       # a robot has one record per job
        self.assertIn("peg", rows["koch"]["none"])      # passes some starts with another script
        self.assertIn("mug", rows["g1"]["never"])
        self.assertEqual(rows["g1"]["never"], NEVER["g1"])


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)



if __name__ == "__main__":
    unittest.main()
