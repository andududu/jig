"""The optional arm must start clear and the check must not borrow another arm's limits."""
import unittest
from unittest.mock import patch

import numpy as np

from .bodies import BODIES, MODELS
from .check_job import check
from .robot_pose import overlaps, pose
from .run import TASKS, clean


class NewArm(unittest.TestCase):
    def test_optional(self):
        self.assertEqual("piper" in BODIES, (MODELS / "agilex_piper/piper.xml").is_file())

    def test_unknown_does_not_inherit_a_prediction(self):
        # Exercise the check even on a machine without the optional model.
        with patch.dict(BODIES, trial=dict(BODIES["panda"], name="Trial arm", unmeasured=True)):
            for task in ("tray", "drawer", "door"):
                for brain in ("watch", "routine", "glance"):
                    said = check(clean(dict(body="trial", task=task, brain=brain, settings=dict(shift=95))))
                    self.assertEqual([(p["level"], p["kind"]) for p in said], [("note", "unknown")])
                    self.assertIn("Can't say", said[0]["short"])
                    self.assertEqual(said.room, [])

    def test_a_known_jaw_stop_still_applies(self):
        row = dict(BODIES["panda"], name="Trial arm", opening=(0.080, 0.078, 0.035), unmeasured=True)
        with patch.dict(BODIES, trial=row):
            for task, settings in (("bolt", dict(width=20)), ("battery", {})):
                said = check(clean(dict(body="trial", task=task, brain="watch", settings=settings)))
                self.assertIn(("error", "opening"), [(p["level"], p["kind"]) for p in said])

    @unittest.skipUnless("piper" in BODIES, "install agilex_piper to check the model")
    def test_open_above_the_table(self):
        for task in ("tray", "drawer", "door"):
            with self.subTest(task=task):
                m, d, arm = pose("piper", task)
                self.assertEqual(list(overlaps(m, d, arm)), [])
                np.testing.assert_allclose(arm.tcp(), (0.42, 0, 0.22), atol=1e-4)
                np.testing.assert_allclose(d.site_xmat[arm.site].reshape(3, 3)[:, 2], (0, 0, -1), atol=1e-4)
                left, right = (d.body("r_link" + n).xpos for n in ("7", "8"))
                self.assertAlmostEqual(np.linalg.norm(left - right), 0.070, places=5)
                self.assertGreater(d.body("r_link3").xpos[2], d.body("r_link5").xpos[2])

    @unittest.skipUnless("piper" in BODIES, "install agilex_piper to check the model")
    def test_only_structural_refusals(self):
        for task, kind in (("carry", "hands"), ("tray", "opening")):
            settings = dict(size=90) if task == "tray" else {}
            said = check(clean(dict(body="piper", task=task, brain="watch", settings=settings)))
            self.assertIn(("error", kind), [(p["level"], p["kind"]) for p in said])
        for task, spec in TASKS.items():
            if spec.HANDS == 1 and not spec.refuses("piper"):      # a job only some arms may do refuses the others itself
                said = check(clean(dict(body="piper", task=task, brain="watch")))
                self.assertEqual([p["kind"] for p in said], ["unknown"], task)
