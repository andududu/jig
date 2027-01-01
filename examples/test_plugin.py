"""Run with python -m unittest examples.test_plugin."""
import json
import os
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from engine.brains import BRAINS, KINDS, Now
from engine.brains.plugins import discover
from engine.brains.remote import Remote, endpoint, command
from engine.run import run
from engine.tasks import TASKS
from examples.http.tray import act

ADDRESS = "http://127.0.0.1:4975/act"


class PluginTest(unittest.TestCase):
    def test_destinations(self):
        self.assertEqual(BRAINS["remote"]["help"], "own-brain.html")
        self.assertEqual(BRAINS["remote"]["ask"][0][2], "")
        with patch.dict(os.environ, ENGINE_BRAIN_HOSTS="lab.example:8000"):
            self.assertEqual(endpoint("http://localhost:4975"), ("127.0.0.1", 4975, "/"))
            self.assertEqual(endpoint("http://lab.example:8000/act"), ("lab.example", 8000, "/act"))
            for address in ["http://127.0.0.1.example:80", "http://localhost@outside:80",
                            "http://lab.example:8080", "http://192.168.1.2:4975/", ADDRESS+"?foo",
                            "http://0.0.0.0:80", "file:///tmp/test", ADDRESS+"\r\nHost: evil"]:
                with self.assertRaises(ValueError):
                    endpoint(address)
        for address, why in [("", "empty"), ("https://localhost:80", "http://"),
                             ("http://localhost/act", "no port"), ("http://localhost:70000", "70000"),
                             ("http://localhost:8000/a b", "path"), (ADDRESS + "?a", "query")]:
            with self.subTest(address=address), self.assertRaisesRegex(ValueError, why):
                endpoint(address)

    def test_reply(self):
        for data, why in [([], "JSON object"), ({}, "pos is missing"), (dict(pos=[0]), "three numbers"),
                          (dict(pos=[0, 0, float("nan")]), r"pos\[2\] was NaN"), (dict(speed=-1), "-1.*m/s"),
                          (dict(grip=1.4), "grip was 1.4.*between 0 and 1"), (dict(done=1), "done was 1.*true or false"),
                          (dict(yaw=True), "yaw was true.*radians"), (dict(notes=["bad"]), r"notes\[0\].*strings"),
                          (dict(hand=2), "hand was 2"), (dict(tilt=1), "tilt was 1"), (dict(gripp=1), "gripp")]:
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, why):
                command({"pos": [0, 0, 0], **data} if data else data)

    @patch("engine.brains.remote.HTTPConnection")
    def test_sampling(self, connection):
        response = connection.return_value.getresponse.return_value.__enter__.return_value
        response.status = 200
        response.read.side_effect = [b'{"pos":[0,0,0]}', b'{"pos":[1,0,0],"done":true,"notes":[["Job","Done"]]}']
        task = TASKS["tray"]({})
        task.body = "ur5e"
        brain = Remote(task, {}, address=ADDRESS, cameras="top")
        for i in range(12):
            now = Now(i/50, np.zeros(3), {"block": np.zeros(3)}, lambda c: np.zeros((1, 1, 3)))
            self.assertEqual(brain.act(now).pos[0], int(i >= 5))
        self.assertEqual(brain.notes, [["Job", "Done"]])
        self.assertEqual(connection.call_count, 2)
        data = json.loads(connection.return_value.request.call_args.args[2])
        self.assertEqual(data["t"], 0.1)
        self.assertEqual(data["body"], "ur5e")
        self.assertTrue(data["png"]["top"].startswith("data:image/png;base64,"))

    @patch("engine.brains.remote.TIMEOUT", 0.1)
    @patch("engine.brains.remote.HTTPConnection")
    def test_verdict(self, connection):
        reply = connection.return_value.getresponse
        response = reply.return_value.__enter__.return_value
        cases = [(200, None, b'{"pos":[1]}', "pos was [1]"),
                 (200, None, b'{"pos":[0,0,0],"grip":1.4}', "grip was 1.4"),
                 (200, None, b"<html>", "not valid JSON at line 1, column 1"),
                 (200, None, b"", "empty reply"), (200, None, b"x"*4097, "4096 bytes"),
                 (302, None, b"", "HTTP 302"), (200, ConnectionRefusedError, b"", "did not answer"),
                 (200, lambda: time.sleep(1), b"", "too long")]
        for status, effect, body, reason in cases:
            response.read.return_value = body
            response.status, reply.side_effect = status, effect
            result = run(dict(body="panda", brain="remote", told=dict(address=ADDRESS), task="tray"), False)
            self.assertFalse(result["passed"])
            self.assertIn(reason, result["why"])
            self.assertLess(result["seconds"], 1)
        self.assertEqual(connection.call_count, len(cases))

    @patch("engine.brains.remote.HTTPConnection")
    def test_tray_examples(self, connection):
        # Only the socket is replaced. Use the page's run function, simulator and both example files.
        response = connection.return_value.getresponse.return_value.__enter__.return_value
        response.status = 200
        requests = []

        def answer(size):
            data = json.loads(connection.return_value.request.call_args.args[2])
            requests.append(data)
            return json.dumps(act(data)).encode()

        response.read.side_effect = answer
        config = dict(body="panda", task="tray")
        readings = []
        result = run(dict(config, brain="remote", told=dict(address=ADDRESS)), False,
                     watch=lambda now, move, done: readings.append(now))
        self.assertTrue(result["passed"], result["why"])
        self.assertEqual(len(requests), 66)
        self.assertTrue(any(d["touch"] and d["grip"] > 0 for d in requests))
        for data, now in zip(requests, readings[::5]):
            self.assertEqual(data, dict(t=round(now.t, 3), body="panda", task="tray",
                                        job=dict(name=TASKS["tray"].name, about=TASKS["tray"].about),
                                        hand=now.hand.tolist(), seen={k: v.tolist() for k, v in now.seen.items()},
                                        grip=now.grip, yaw=now.yaw, touch=now.touch, fingers=now.fingers,
                                        joints=now.joints.tolist(), joint_names=now.joint_names))
        with patch.dict(os.environ, ENGINE_BRAINS=str(Path(__file__).parent / "python")):
            plugins = {}
            discover(plugins)
        with patch.dict(KINDS, plugins), patch.dict(BRAINS, my_tray=dict(name=plugins["my_tray"].name)):
            result = run(dict(config, brain="my_tray"), False)
            self.assertTrue(result["passed"], result["why"])
