"""Camera geometry, checkpoint names and the pictures sent to the model."""
import itertools
import json
import unittest
from unittest.mock import patch

import numpy as np

from .brains.base import Move, Now
from .brains.models import ACT
from .export import features
from .eyes import SIZE, calibration
from .tasks import TASKS
from .views import DEFAULT, camera_names, checkpoint_cameras


class Views(unittest.TestCase):
    def test_wrist_camera_goes_with_the_hand_in_every_simulator(self):
        """One second into a tray run the camera on the wrist is where the hand has carried it, whichever simulator
        does the physics. On 29 December 2026 it had stayed where the hand started in all but MuJoCo (242 to 295 mm
        off), and every model that works from the wrist picture closed on nothing there."""
        import mujoco

        from .run import clean, run
        from .sims import SIMS

        class Seen(Exception):
            pass

        def watch(now, move, done):
            if now.t >= 1.0:
                m, d = now._eye.m, now._eye.d
                fresh = mujoco.MjData(m)
                fresh.qpos[:], fresh.mocap_pos[:], fresh.mocap_quat[:] = d.qpos, d.mocap_pos, d.mocap_quat
                mujoco.mj_forward(m, fresh)
                c = m.camera("wrist").id
                raise Seen(1000 * np.linalg.norm(d.cam_xpos[c] - fresh.cam_xpos[c]), 1000 * np.linalg.norm(d.xpos[m.cam_bodyid[c]] - fresh.xpos[m.cam_bodyid[c]]))

        for key in SIMS:
            with self.subTest(key):
                with self.assertRaises(Seen) as seen:
                    run(clean(dict(body="panda", brain="watch", task="tray", sim=key, settings=dict(shift=0))), False, watch)
                camera, hand = seen.exception.args
                self.assertLess(hand, 2, "the hand itself is not where the joints say; this test cannot tell")
                self.assertLess(camera, 2, f"mm between where the wrist camera is drawn and where the hand is, in {SIMS[key]['name']}")

    def test_close_framing(self):
        origin, axes, focal = calibration("top_close")
        original, _, wide = calibration("top")
        np.testing.assert_array_equal(original, origin)
        self.assertGreater(focal, wide)
        # Full block width and travel including the largest permitted knock.
        block = itertools.product((0.4475, 0.5125), (-0.3725, 0.0125), (0, 0.065))
        tray = itertools.product((0.391, 0.569), (0.111, 0.289), (0, 0.034))
        # Keep the rim well clear of the border, including the upper right.
        for corners, margin in ((block, 12), (tray, 32)):
            points = (np.array(list(corners)) - origin) @ axes
            xy = points[:, :2] * focal / -points[:, 2:]
            self.assertTrue((np.abs(xy) < np.array(SIZE[::-1]) / 2 - margin).all())

    def test_features(self):
        for cameras in [DEFAULT, ("wrist",), ("top_close", "wrist", "front")]:
            keys = features([], [], seen=False, cameras=cameras)
            images = [key for key in keys if key.startswith("observation.images.")]
            self.assertEqual(tuple(checkpoint_cameras(images, {}, "act")), cameras)
        for bad in ["", "top,top", "side"]:
            with self.assertRaises(ValueError):
                camera_names(bad)

    def test_saved_renames(self):
        prefix = "observation.images."
        keys = [prefix + f"camera{i}" for i in (1, 2, 3)]
        self.assertEqual(tuple(checkpoint_cameras(keys, {}, "smolvla")), DEFAULT)
        aliases = {prefix + "wrist": keys[1], prefix + "top_close": keys[0]}
        self.assertEqual(checkpoint_cameras(keys, aliases, "smolvla"),
                         {"top_close": keys[0], "wrist": keys[1]})

    @patch("engine.brains.models.model_cameras", return_value=("wrist", "top_close"))
    @patch("engine.brains.models.post", return_value=(Move([0, 0, 0]), False, []))
    def test_requests(self, post, discover):
        class NoSensor(Now):
            def __getattribute__(self, name):
                if name == "seen":
                    raise AssertionError("Model used the object sensor")
                return super().__getattribute__(name)

        photos = []
        def capture(camera):
            photos.append(camera)
            return np.zeros((*SIZE, 3), dtype=np.uint8)

        model = ACT(TASKS["tray"], {})
        for tick in range(6):
            model.act(NoSensor(tick / 50, [0, 0, 0], {}, capture, joints=[0] * 7))
        self.assertEqual(discover.call_count, 1)
        self.assertEqual(photos, ["wrist", "top_close"] * 2)
        self.assertEqual(list(json.loads(post.call_args.args[1])["png"]), ["wrist", "top_close"])
