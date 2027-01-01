"""Training coverage, without a server, rendering or loading picture weights."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from .brains import learned, models
from .brains.base import Move, Now
from .picture_ranges import dataset_ranges, ranges, training_notes
from .run import catalog
from .tasks import TASKS


class TrainingRanges(unittest.TestCase):
    def test_only_saved_episodes_and_actual_knocks(self):
        with tempfile.TemporaryDirectory() as folder:
            meta = Path(folder) / "meta"
            meta.mkdir()
            def row(shift, knock, **settings):
                return dict(config=dict(settings=dict(shift=shift, knock=knock, **settings)))
            manifest = dict(episodes=[row(-15, -30), row(9, 0, knock_at=5), row(10, 20, knock_at=1.2)],
                            dropped_failures=[row(-100, 60)])
            (meta / "starts.json").write_text(json.dumps(manifest))
            self.assertEqual(dataset_ranges(Path(folder)), dict(shift=[-15, 10], knock=[-30, 20],
                                                               knock_at=[0.6, 1.2], look=0))

    def picture(self, **settings):
        class Trial(models.Diffusion):
            pass
        # A record of its own, so the test does not move when the page gets new weights: the first tray set's ranges.
        record = dict(weights="test", steps=10000, recordings=200, score="a score", ranges=dict(
            look=0, size=[30, 55], mass=100, grip=0.8, shift=[-98.9, 99.2], knock=[-48.9, 49.3], blur=0, shake=0, knock_at=0.6))
        live = Path(tempfile.mkdtemp()) / "live.json"
        live.write_text(json.dumps(dict(diffusion={"tray-panda": record})))
        with patch.dict(os.environ, ENGINE_PICTURE_MODELS="diffusion"), patch.object(models, "LIVE", live), patch.object(
                models, "get", return_value=[dict(kind="diffusion", pair="tray-panda")]):
            self.assertTrue(Trial.ready())
        task = TASKS["tray"](dict(dict(size=40, mass=100, grip=0.8, shift=60, knock=0,
                                       knock_at=0.6, look=0, blur=0, shake=0), **settings))
        task.body = "panda"
        return Trial(task, {})

    def test_inside_and_endpoints(self):
        self.assertEqual(self.picture(size=52, knock=30).notes, [])
        self.assertEqual(self.picture(size=30, shift=-98.9, knock=49.3).notes, [])
        self.assertEqual(self.picture(size=55, shift=99.2, knock=-48.9).notes, [])
        self.assertEqual(self.picture(knock=0, knock_at=6).notes, [])

    def test_outside_block_and_model_notes(self):
        brain = self.picture(size=52, mass=740, grip=0.25, knock=30)
        expected = ("Outside the training range", "With a 30 mm knock, the block weight is 740 g "
                    "(100 g in training) and the block friction is 0.25 (0.8 in training).")
        self.assertEqual(brain.notes, [expected])
        with patch.object(models, "model_cameras", return_value=("top",)), patch.object(
                brain, "pictures", return_value={}), patch.object(
                models, "post", return_value=(Move([0, 0, 0]), True, [("Model", "Done")])) as post:
            brain.act(Now(0, [0, 0, 0], {}))
        self.assertEqual(brain.notes, [expected, ("Model", "Done")])
        self.assertNotIn("settings", json.loads(post.call_args.args[1]))
        self.assertFalse(brain.failure)

    def test_large_or_late_knock(self):
        self.assertEqual(self.picture(knock=30, knock_at=2).notes[0][1],
                         "The knock time is 2 s (0.6 s in training).")
        self.assertEqual(self.picture(knock=-55).notes[0][1],
                         "The knock is -55 mm (-48.9 to 49.3 mm in training).")
        self.assertIn("light, colours and cameras", self.picture(look=1).notes[0][1])

    def test_other_jobs(self):
        record = json.loads(models.LIVE.read_text())["diffusion"]["drawer-panda"]
        task = TASKS["drawer"](dict(open=150, drag=4, load=500, look=1))
        self.assertEqual(training_notes(task, record["ranges"])[0][1],
                         "The requested opening is 150 mm (70 to 130 mm in training).")
        self.assertEqual(training_notes(task, {}), [])

    def test_networks_use_their_own_examples(self):
        for cls in (learned.Ten, learned.Fifty, learned.TwoHundred):
            trained = catalog()["brains"][cls.key]["ranges"]["tray-panda"]
            starts = [learned.situation(seed) for seed in learned.MIXED_TRAIN[:cls.CARD["recordings"]]]
            self.assertEqual(trained["size"], ranges(starts)["size"])
            task = TASKS["tray"](starts[0])
            self.assertEqual(cls(task, {}).notes, learned.NOTES)
            task.s["mass"] = 740
            notes = cls(task, {}).notes
            self.assertIn("740 g", notes[0][1])
            self.assertEqual(notes[1:], learned.NOTES)
