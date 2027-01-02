"""Load the ZIP as a lab would, compare every move with Jig, and check the stop limit."""
import json
import subprocess
import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np

from .brain_download import archive
from .brains.learned import Learned
from .use_brain import Brain


class TestTakeAway(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.name = "20261230-000000-aaaa"
        self.folder = self.home / self.name
        self.folder.mkdir()
        self.key = "trained-" + self.name
        about = dict(robot="Test arm", body="panda", task="tray", job="Tray", key=self.key, made_with=dict(jig="test", mujoco="3"))
        (self.folder / "about.json").write_text(json.dumps(about))
        (self.folder / "state.json").write_text('{"ready":true}')
        (self.folder / "log.txt").write_text("private")
        (self.folder / (self.key + "-draw.npz")).touch()

    def test_only_the_ready_brain(self):
        (self.folder / "state.json").write_text('{"ready":false}')
        for name in (self.name, "../" + self.name, self.name + "-draw"):
            with self.assertRaises(FileNotFoundError):
                archive(self.home, name)

    def test_only_a_job_that_tilts_gets_the_tilt(self):
        from .learn import pairs
        rng = np.random.default_rng(5)
        e = dict(names=["block", "tray"], hand=rng.random((6, 3)), seen=rng.random((6, 2, 3)), command=rng.random((6, 6)), done=np.arange(6) == 5)
        before, upright = pairs(e), pairs(dict(e, tilt=np.zeros(6)))
        for a, b in zip(before[:3], upright[:3]):
            np.testing.assert_array_equal(a, b)
        self.assertEqual((upright[0].shape[1], upright[1].shape[1]), (20, 8))
        tilts = pairs(dict(e, tilt=np.array([0, .3, -.5, .2, 0, 0])))
        self.assertEqual((tilts[0].shape[1], tilts[1].shape[1]), (22, 9))
        np.testing.assert_array_equal(tilts[0][:, -1], [0, 0, .3, .5, .5, .5])       # what it had asked for before this reading
        np.testing.assert_array_equal(tilts[1][:, 7], [0, .3, -.5, .2, 0, 0])
        # One run of a tilting job that never tilted, and one from before recordings kept it: the same columns as the rest. Without any tilt nothing is added.
        from .learn import every_pair, fit
        mixed = every_pair([e, dict(e, tilt=np.zeros(6)), dict(e, tilt=np.array([0, .3, -.5, .2, 0, 0]))])
        self.assertEqual([(x.shape[1], a.shape[1]) for x, a, *_ in mixed], [(22, 9)] * 3)
        np.testing.assert_array_equal(mixed[0][1][:, 7], np.zeros(6))
        np.testing.assert_array_equal(mixed[2][0], tilts[0])
        self.assertEqual([a.shape[1] for _, a, *_ in every_pair([e, e])], [8, 8])
        with self.assertRaisesRegex(ValueError, "keep the hand upright"):
            fit(mixed, self.folder)

    def test_same_commands_and_stop(self):
        for version in (1, 2, 3):        # 3: a job that tilts the hand
            with self.subTest(version=version):
                rng = np.random.default_rng(71)
                m = dict(mean=np.zeros(20), scale=np.ones(20), names=["block", "tray"], limit=10,
                         actions=[[1, .01, .02, .03, 0, 1, .1, 0], [2, .02, .03, .04, .1, 0, .2, 0]])
                if version > 1:
                    m.update(version=version)
                if version == 3:
                    m.update(mean=np.zeros(22), scale=np.ones(22), actions=[[*a[:7], tilt, 0] for a, tilt in zip(m["actions"], (-.3, 1.8))])
                for i, (a, b) in enumerate(((len(m["mean"]), 4), (4, 4), (4, 2))):
                    m[f"w{i}"] = rng.normal(size=(a, b)).astype(np.float32)
                    m[f"b{i}"] = rng.normal(size=b).astype(np.float32)
                np.savez(self.folder / (self.key + ".npz"), **m)
                with ZipFile(BytesIO(archive(self.home, self.name))) as z:
                    self.assertEqual(set(z.namelist()), {"weights.npz", "example.json", "expected.json", "use_brain.py",
                                                         "about.json", "state.json", "README.md"})
                    z.extractall(self.home)
                sample = json.loads(subprocess.check_output([sys.executable, "-I", "use_brain.py"], cwd=self.home))
                self.assertFalse(sample["done"])
                self.assertEqual(sample, json.loads((self.home / "expected.json").read_text()))
                guide = (self.home / "README.md").read_text()
                self.assertIn("Geometric centre of the part", guide)
                self.assertIn("Last 0.5 s", guide)
                self.assertIn("0.1034 m", guide)
                self.assertIn("place it goes to always stays the same", guide)
                self.assertEqual(("previous seven commands" in guide, "largest tilt asked for so far" in guide, "previous six commands" in guide), (version == 3, version == 3, version < 3))
                if version == 3:       # which way it tips, against the arm itself: pointing down, turned by a positive tilt
                    from .bodies import Arm
                    self.assertIn("swings the fingertips towards -x", guide)
                    self.assertLess((Arm._leaning(SimpleNamespace(tilt=.5, roll=0.0), 0.0) @ [0, 0, -1])[0], -.4)
                brain = Brain(self.home / "weights.npz")
                jig = SimpleNamespace(net=brain.net, done=False, previous=np.zeros(7 if version == 3 else 6), most=0.0, age=0, ticks=0, log=[], name="test")
                leaned = set()
                for i in range(12):
                    hand = rng.random(3)
                    seen = {name: rng.random(3) for name in ("tray", "block")}
                    move = Learned.act(jig, SimpleNamespace(t=i / 50, hand=hand, seen=seen))
                    out = brain.move(hand, seen)
                    self.assertEqual(list(out.values()), [*move.pos, move.yaw, move.grip, move.speed, *([move.tilt] if version == 3 else []), jig.done])
                    self.assertEqual(list(out)[-2:], ["tilt_rad" if version == 3 else "speed_m_s", "done"])
                    leaned.add(move.tilt)
                    self.assertEqual((brain.done, getattr(brain, "most"), jig.most), (i >= 9, jig.most, brain.most))
                self.assertEqual(any(leaned), version == 3)
