"""The optional VLA transport must not change when a model looks or a hand moves."""
import json
import os
import unittest
from collections import deque
from types import SimpleNamespace
from unittest.mock import patch

from . import picture_plan
from .brains import models
from .brains.base import Now
from .tasks import TASKS


class PlanTest(unittest.TestCase):
    def test_action_queue_only(self):
        def command(action, attempt, t, start):
            return dict(pos=[action, 0, 0], done=t >= 8)

        q = deque([2, 3])
        model = SimpleNamespace(_queues={"action": q})
        policy = SimpleNamespace(attempts={"a": model}, how={"look_every": 3}, command=command)
        result = picture_plan.planned(policy, "a", 1, 7.9, 0)
        self.assertEqual([r["pos"][0] for r in result], [1, 2])
        self.assertTrue(result[-1]["done"])
        with self.assertRaises(ValueError):  # partially played plan
            picture_plan.planned(policy, "a", 1, 0, 0)
        q.append(4)
        model._queues["camera"] = deque()
        with self.assertRaises(ValueError):  # policies with observation history
            picture_plan.planned(policy, "a", 1, 0, 0)

    def test_opt_in(self):
        with patch.dict(os.environ, ENGINE_DIFFUSION_PLAN="1", ENGINE_SMOLVLA_PLAN="0", ENGINE_XVLA_PLAN="1"):
            self.assertFalse(picture_plan.enabled("diffusion"))
            self.assertFalse(picture_plan.enabled("smolvla"))
            self.assertTrue(picture_plan.enabled("xvla"))

    @patch.dict(os.environ, ENGINE_SMOLVLA_PLAN="1")
    @patch.object(models, "png", return_value="photo")
    @patch.object(models, "get", side_effect=[["top"], []])
    def test_planned_commands_at_ten_hz(self, get, png):
        arm = models.SmolVLA(TASKS["tray"]({}), {})
        looks = []

        def post(target, payload, limit, *, attempt, decode):
            data = json.loads(payload)
            self.assertTrue(data["plan"])
            looks.append(data["t"])
            i = round(data["t"] * 10)
            return decode([dict(pos=[i+j, 0, 0]) for j in range(8)])

        with patch.object(models, "post", post):
            for tick in range(46):
                now = Now(tick / 50, [0, 0, 0], {}, lambda _: None, joints=[0] * 7)
                self.assertEqual(arm.act(now).pos[0], tick // 5)
        self.assertEqual(looks, [0, .8])
        self.assertEqual(png.call_count, 2)

    def test_bad_plan(self):
        first = dict(pos=[0, 0, 0])
        for bad in ([], first, [first] * 17, [dict(first, done=True), first], [first, dict(first, speed=-1)]):
            with self.assertRaises(ValueError):
                picture_plan.decode(bad)
