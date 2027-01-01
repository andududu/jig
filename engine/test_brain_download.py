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

    def test_same_commands_and_stop(self):
        for version in (1, 2):
            with self.subTest(version=version):
                rng = np.random.default_rng(71)
                m = dict(mean=np.zeros(20), scale=np.ones(20), names=["block", "tray"], limit=10,
                         actions=[[1, .01, .02, .03, 0, 1, .1, 0], [2, .02, .03, .04, .1, 0, .2, 0]])
                if version == 2:
                    m.update(version=2)
                for i, (a, b) in enumerate(((20, 4), (4, 4), (4, 2))):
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
                brain = Brain(self.home / "weights.npz")
                jig = SimpleNamespace(net=brain.net, done=False, previous=np.zeros(6), age=0, ticks=0, log=[], name="test")
                for i in range(12):
                    hand = rng.random(3)
                    seen = {name: rng.random(3) for name in ("tray", "block")}
                    move = Learned.act(jig, SimpleNamespace(t=i / 50, hand=hand, seen=seen))
                    out = brain.move(hand, seen)
                    self.assertEqual(list(out.values()), [*move.pos, move.yaw, move.grip, move.speed, jig.done])
                    self.assertEqual(brain.done, i >= 9)
