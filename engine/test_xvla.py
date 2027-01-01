"""X-VLA uses the same Panda commands and camera names in Jig and on the scorer."""
import json
import unittest
from unittest.mock import patch

import numpy as np

from .brains import models
from .brains.base import Move, Now
from .picture_eval import MODELS
from .tasks import TASKS


class XVLATest(unittest.TestCase):
    def test_tray_request(self):
        views = ["top", "front", "wrist"]
        reply = Move([0.48, -0.2, 0.16], 0.1, 1, 0.2)
        arm = MODELS["xvla"](TASKS["tray"]({}), {})
        now = Now(0, [0.4, 0, 0.2], {"block": [9, 9, 9]}, lambda _: np.zeros((240, 320, 3)), joints=[0] * 7)
        with patch.object(models, "get", side_effect=[views, []]) as get, \
                patch.object(models, "post", return_value=(reply, False, [])) as post:
            self.assertEqual(arm.act(now), reply)
        self.assertEqual(get.call_args_list[0].args[0], "/xvla/tray-panda/cameras")
        target, body, timeout = post.call_args.args
        self.assertEqual(target[2], "/xvla")
        self.assertEqual(timeout, arm.timeout)
        data = json.loads(body)
        self.assertEqual(list(data["png"]), views)
        self.assertEqual(len(data["state"]), 12)
        self.assertEqual(set(data), {"task", "body", "t", "seed", "job", "state", "png"})
