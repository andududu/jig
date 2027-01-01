"""Routing, menu facts and scoring splits without training a model or drawing a scene."""
import json
import os
import tempfile
import unittest
from http.client import HTTPException
from pathlib import Path
from unittest.mock import patch

import numpy as np

from . import brains, job
from .brains import models
from .brains.base import Move, Now
from .picture_aim import aim
from .picture_eval import starts_for
from .picture_starts import KNOCKS, TEST, WATCH, lists
from .run import BRAINS, clean
from .tasks import TASKS


class Pictures(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_menu(self):
        live = self.root / "live.json"
        record = dict(steps=10000, recordings=200, score="40 of 50")
        loaded = [dict(kind="diffusion", pair=k) for k in ("tray-panda", "drawer-panda", "tray-ur5e")]
        loaded.append(dict(kind="act", pair="stack-panda"))
        with patch.object(models, "LIVE", live), patch.object(models, "get", return_value=loaded), \
                patch.dict(os.environ, ENGINE_PICTURE_MODELS="diffusion"):
            live.write_text(json.dumps(dict(diffusion=record)))
            self.assertEqual(list(models.menu("diffusion", 278)), ["tray-panda"])
            live.write_text(json.dumps(dict(diffusion={"tray-panda": record, "stack-panda": record,
                                                        "tray-ur5e": dict(record, score="30 of 50")})))
            class Trial(models.Diffusion):
                pass
            self.assertTrue(Trial.ready())
            self.assertEqual(set(Trial.PAIRS), {"tray-panda", "tray-ur5e"})
            self.assertEqual(Trial.PAIRS["tray-panda"]["card"]["score"], "40 of 50")
            self.assertEqual(Trial.PAIRS["tray-ur5e"]["card"]["score"], "30 of 50")
            self.assertNotIn("score", Trial.CARD)
            with patch.dict(brains.KINDS, trial=Trial):
                self.assertTrue(brains.knows("trial", "tray", "ur5e"))
                self.assertFalse(brains.knows("trial", "tray", "xarm7"))
                self.assertFalse(brains.knows("trial", "stack", "panda"))

    @patch.object(models, "get", return_value=["wrist"])
    @patch.object(models, "post", return_value=(Move([0, 0, 0]), False, []))
    def test_request(self, post, get):
        task = TASKS["tray"]({})
        task.body = "ur5e"
        brain = models.Diffusion(task, {})
        brain.seed = 31
        brain.act(Now(0, [0.4, 0, 0.2], {}, lambda c: np.zeros((240, 320, 3)), joints=[0] * 6))
        self.assertEqual([c.args for c in get.call_args_list], [("/diffusion/tray-ur5e/cameras", brain.target[1]), ("/models", brain.target[1])])      # which training it is, once per attempt
        data = json.loads(post.call_args.args[1])
        self.assertEqual((data["task"], data["body"], data["seed"]), ("tray", "ur5e", 31))
        self.assertEqual(len(data["state"]), 11)
        self.assertEqual(list(data["png"]), ["wrist"])

    @patch.object(models, "get", return_value=["top", "front"])
    @patch.object(models, "post", return_value=(Move([0, 0, 0]), False, []))
    def test_drawer_is_told_how_far(self, post, get):
        """The asked opening goes along, in metres, from the job's settings. The tray job sends no such thing."""
        task = TASKS["drawer"](dict(open=130, drag=4, load=500))
        brain = models.Diffusion(task, {})
        brain.act(Now(0, [0.4, 0, 0.2], {}, lambda c: np.zeros((240, 320, 3)), joints=[0] * 7))
        data = json.loads(post.call_args.args[1])
        self.assertEqual(data["told"], [0.13])
        self.assertEqual(len(data["state"]), 12)
        tray = models.Diffusion(TASKS["tray"]({}), {})
        tray.act(Now(0, [0.4, 0, 0.2], {}, lambda c: np.zeros((240, 320, 3)), joints=[0] * 7))
        self.assertNotIn("told", json.loads(post.call_args.args[1]))

    @patch.object(models, "post", return_value=(Move([0, 0, 0]), False, []))
    def test_a_job_can_name_the_training(self, post):
        """The name goes into the route, and the result can say which files answered. Without a name nothing changes."""
        there = [dict(kind="diffusion", pair="tray-panda", files="aaa"), dict(kind="diffusion", pair="tray-panda@wide44", files="bbb", height_mm=[26.0, 240.0])]
        for named, files in ((None, "aaa"), ("wide44", "bbb"), ("gone", None)):
            with patch.object(models, "get", side_effect=lambda path, port=None: there if path == "/models" else ["top"]) as get:
                brain = models.Diffusion(TASKS["tray"]({}), {})
                brain.named = named
                brain.act(Now(0, [0.4, 0, 0.2], {}, lambda c: np.zeros((240, 320, 3)), joints=[0] * 7))
            self.assertEqual(get.call_args_list[0].args[0], f"/diffusion/tray-panda{'@' + named if named else ''}/cameras")
            self.assertEqual(json.loads(post.call_args.args[1]).get("training"), named)
            self.assertEqual((brain.model["training"], brain.model.get("files")), (named or "", files))
        with patch.object(models, "get", side_effect=lambda path, port=None: ["tray"] if path == "/models" else ["top"]):       # a server that lists something else
            self.assertEqual(models.which("diffusion", "tray-panda"), {})

    def test_the_training_line(self):
        plain = dict(body="panda", brain="watch", task="tray")
        with self.assertRaisesRegex(ValueError, "no trainings to choose from"):
            clean(dict(plain, training="wide44"))
        class Trial(models.Diffusion):
            PAIRS = {"tray-panda": {}}
        card = dict(BRAINS["watch"], name="Trial", ask=(), pairs={"tray-panda": {}})
        with patch.dict(brains.KINDS, trial=Trial), patch.dict(BRAINS, trial=card):
            config = clean(dict(plain, brain="trial", training="wide44-4975"))
            self.assertEqual(config["training"], "wide44-4975")
            self.assertIn("\ntraining: wide44-4975\n", job.write(config))
            self.assertEqual(job.read(job.write(config)).config()["training"], "wide44-4975")
            self.assertNotIn("training", clean(dict(plain, brain="trial")))
            for bad in ("../x", "a b", "", 3):
                with self.assertRaises(ValueError):
                    clean(dict(plain, brain="trial", training=bad))
        back = job.read(job.write(dict(clean(plain), training="wide44")))
        self.assertTrue(any("no trainings" in p.text for p in back.bad()))

    @patch.object(models, "get", side_effect=HTTPException(404))
    def test_missing(self, _):
        for key, body, label in (("stack", "panda", "Franka Panda"), ("tray", "ur5e", "UR5e")):
            task = TASKS[key]({})
            task.body = body
            brain = models.Diffusion(task, {})
            brain.act(Now(0, [0, 0, 0], {}))
            self.assertTrue(brain.done)
            self.assertIn(f"{key} job on the {label}", brain.failure)

    def test_lists(self):
        self.assertEqual(starts_for("tray", "panda"), TEST)
        self.assertEqual(starts_for("tray", "panda", watch=True), WATCH)
        self.assertEqual(starts_for("tray", "panda", knocks=True), KNOCKS)
        self.assertEqual(starts_for("tray", "ur5e", watch=True), lists("tray", "ur5e")[1])
        with self.assertRaises(ValueError):
            starts_for("drawer", "panda", knocks=True)
        meta = self.root / "meta"
        meta.mkdir()
        (meta / "starts.json").write_text(json.dumps({"episodes": [{"config": dict(task="drawer", body="panda")}]}))
        (meta / "test_starts.json").write_text('[{"shift":2}]')
        (meta / "watching_starts.json").write_text('[{"shift":7}]')
        self.assertEqual(starts_for("drawer", "panda", self.root), [{"shift": 2}])
        self.assertEqual(starts_for("drawer", "panda", self.root, watch=True), [{"shift": 7}])
        with self.assertRaises(ValueError):
            starts_for("stack", "panda", self.root)

    @patch("engine.picture_aim.cameras_for", return_value=("top_close",))
    @patch("engine.picture_aim.post", return_value=(Move([0, .02, 0]), True, []))
    @patch("engine.picture_aim.episode")
    def test_aim(self, film, post, _):
        film.return_value = dict(photo_at=[0], t=[0], hand=[[0, 0, 0]], yaw=[0], grip=[0], joints=[[0] * 7],
                                 photos={"top_close": [np.zeros((240, 320, 3))]}, command=[[0, 0, 0]])
        self.assertEqual(aim("diffusion", task="drawer", count=1), (20, 20, 20))
        self.assertEqual(film.call_args.args[0]["settings"], lists("drawer", "panda")[1][0])
        payload = json.loads(post.call_args.args[1])
        self.assertEqual(payload["job"], TASKS["drawer"].name)
        self.assertEqual((payload["task"], payload["body"]), ("drawer", "panda"))
        self.assertEqual(list(payload["png"]), ["top_close"])


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)
