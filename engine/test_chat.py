"""Offline checks. No Codex calls or subscription required."""
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import numpy as np

from .bodies import spots
from .brains.base import Now, View
from .brains.chat import USE, Chat, parse
from .tasks.button import Button
from .tasks.tray import Tray
from .chat_cli import ask
from .run import clean, run


class ChatTest(unittest.TestCase):
    def test_loads_in_either_order_and_knows_the_button_in_the_job(self):
        for first in ("tasks", "brains"):
            code = (f"import engine.{first}; from engine.brains import chat; from engine.tasks import button; "
                    "assert chat.USE is button.USE")
            subprocess.run([sys.executable, "-B", "-c", code], cwd=Path(__file__).parents[1], check=True)

    def test_reject_whole_plan_before_moving(self):
        for move in ['["unknown"]', '["down","missing"]', '["lift",999]',
                     '["press","block",true]', '["above","block",NaN]']:
            with self.subTest(move=move), self.assertRaises(ValueError):
                parse('[["open"],' + move + ']', {"block": None})

    @patch("engine.brains.chat.ask", side_effect=['[["close"]]', '[["open"]]', 'oops'])
    def test_retry_empty_grip_then_failed_goal(self, answer):
        result = run(dict(body="panda", brain="chat", task="tray", settings={"blur": 25}), False)
        self.assertFalse(result["passed"])
        self.assertEqual(answer.call_count, 3)
        first, second, third = (call.args[0] for call in answer.call_args_list)
        self.assertNotIn("block [480.0, -120.0", first)
        self.assertIn("closed on nothing", second)
        self.assertIn("does not appear to be inside the tray", third)
        self.assertIn("allowed moves", result["why"])

    @patch("engine.brains.chat.ask", side_effect=['[["lift",200]]', '[["open"]]'])
    def test_recovery_does_not_keep_an_unreachable_goal(self, _):
        task = Tray({"size": 40, "mass": 100, "grip": 0.8})
        brain = Chat(task, task.usual())
        hand = np.array([0.4, 0, 0.1])
        for t in (0, 6.1, 6.2, 6.3):
            move = brain.act(Now(t, hand, task.usual()))
        self.assertEqual(brain.tries, 2)
        np.testing.assert_array_equal(move.pos, hand)
        self.assertEqual(move.grip, 0)

    @patch("engine.brains.chat.ask", return_value='[["press","button",2]]')
    def test_closes_before_it_presses(self, _):
        task = Button(clean(dict(body="panda", brain="chat", task="button"))["settings"])
        task.spots = spots("panda", "button")
        brain, usual = Chat(task, task.usual()), task.usual()
        low = usual["button"] + [0, 0, 0.04]
        first = brain.act(Now(0, low, usual))
        self.assertEqual(first.grip, 0)                                      # right over the cap: up first, still open
        np.testing.assert_allclose(first.pos, usual["button"] + [0, 0, 0.12])
        high = first.pos.copy()
        for t in (0.5, 0.6):
            shut = brain.act(Now(t, high, usual))
        self.assertEqual((shut.grip, shut.pos[2]), (1, high[2]))             # it closes up there
        self.assertEqual(brain.act(Now(0.9, high, usual)).pos[2], high[2])
        for t in (1.4, 1.6, 1.7):
            last = brain.act(Now(t, high, usual))
        above = usual["button"][2] + USE["top"] + task.tip + 0.004
        self.assertAlmostEqual(last.pos[2], above)                           # then quickly to just above the cap
        for t in (2.0, 2.1):
            press = brain.act(Now(t, last.pos, usual))
        self.assertLess(press.pos[2], above - 0.004)                         # and slowly in: a heavy arm hits the stop hard otherwise
        self.assertEqual(press.speed, 0.01)
        self.assertEqual([line for _, line in brain.log], ["Press button"])  # one move in the plan, one line on the page
        self.assertAlmostEqual(brain.free_at, above)                         # a finger that already touches here is counted from here
        brain.act(Now(2.2, last.pos - [0, 0, 0.002], usual, touch=1))
        self.assertAlmostEqual(brain.free_at, above)

    @patch("engine.brains.chat.ask", return_value='[["open"]]')
    def test_the_hand_keeps_the_angle_it_starts_with(self, _):
        task = Button(clean(dict(body="talos", brain="chat", task="button"))["settings"])
        task.spots = spots("talos", "button")
        self.assertAlmostEqual(Chat(task, task.usual()).act(Now(0, np.array([0.45, 0, 0.2]), task.usual())).yaw, task.spots["neutral"])

    @patch("engine.brains.chat.ask", return_value='[["down","button",2]]')
    def test_going_down_to_the_button_stops_above_its_cap(self, _):
        task = Button(clean(dict(body="panda", brain="chat", task="button"))["settings"])
        task.spots = spots("panda", "button")
        brain, now = Chat(task, task.usual()), Now(0, np.array([0.4, 0, 0.3]), task.usual())
        brain.replan(now)
        brain.begin(now)
        self.assertAlmostEqual(brain.goal[2], task.usual()["button"][2] + USE["top"] + task.tip + 0.032)       # open: higher

    def test_a_finger_that_bends_still_counts_as_pressing(self):
        """The G1's finger gives 4 mm: the button was right down and the brain called it a miss (31 December 2026)."""
        task = Button(clean(dict(body="g1", brain="chat", task="button"))["settings"])
        task.spots = spots("g1", "button")
        brain, seen = Chat(task, task.usual()), task.usual()
        high = seen["button"][2] + USE["top"] + task.tip + 0.004
        hand = lambda sunk: np.array([0.4, 0, high - sunk])
        self.assertIsNotNone(brain.check_position(Now(1, hand(0.002), seen, touch=2)))      # nothing known about where it began
        brain.free_at = high
        self.assertIsNone(brain.check_position(Now(1, hand(0.002), seen, touch=2)))
        self.assertIsNotNone(brain.check_position(Now(1, hand(0.001), seen, touch=2)))      # not far enough
        self.assertIsNotNone(brain.check_position(Now(1, hand(0.002), seen, touch=0)))      # nothing felt

    @patch("engine.brains.chat.ask", side_effect=['[["close"],["lift",200]]', '[["open"]]'])
    def test_a_shut_hand_that_feels_nothing_is_said_as_that(self, answer):
        """After a lift with nothing between the fingers the brain knows two readings, not what happened to the block."""
        task = Tray({"size": 40, "mass": 100, "grip": 0.8})
        brain = Chat(task, task.usual())
        low, high = np.array([0.4, 0, 0.02]), np.array([0.4, 0, 0.2])
        for t, hand, touch in ((0, low, 2), (0.7, low, 2), (0.8, high, 0), (0.9, high, 0), (1.0, high, 0)):
            brain.act(Now(t, hand, task.usual(), touch=touch))
        said = "The hand is closed and feels nothing."
        self.assertIn("What went wrong: " + said, answer.call_args_list[1].args[0])
        self.assertIn(("What went wrong", said), brain.notes)
        self.assertNotIn("lost its grip", " ".join(str(n) for n in brain.notes))

    @patch("engine.chat_cli.shutil.which", return_value=None)
    def test_missing_cli(self, _):
        result = run(dict(body="panda", brain="chat", task="tray"), False)
        self.assertFalse(result["passed"])
        self.assertIn("missing", result["why"])
        self.assertEqual(len(result["steps"]), 1)
        self.assertEqual(result["events"], [])

    @patch("engine.chat_cli.shutil.which", return_value="/bin/echo")
    @patch("engine.chat_cli.subprocess.run")
    @patch("engine.chat_cli.Path.exists", return_value=True)
    def test_refuse_other_login_and_timeout(self, _, invoke, which):
        invoke.return_value = subprocess.CompletedProcess([], 0, "", "Logged in using an API key")
        with self.assertRaisesRegex(RuntimeError, "sign-in"):
            ask("test")
        self.assertEqual(invoke.call_count, 1)
        invoke.side_effect = subprocess.TimeoutExpired("codex", 4)
        with self.assertRaisesRegex(RuntimeError, "too long"):
            ask("test")

    @patch("engine.chat_cli.shutil.which", return_value="/bin/echo")
    def test_image_is_the_only_file(self, _):
        def fake(args, cwd, env, timeout, **kwargs):
            self.assertEqual(set(env), {"HOME", "PATH"})
            if "status" in args:
                self.assertFalse(list(Path(cwd).iterdir()))
                return subprocess.CompletedProcess([], 0, "", "Logged in using ChatGPT")
            self.assertIn("read-only", args)
            self.assertEqual(timeout, 20)
            self.assertEqual(kwargs["input"], "plan")
            image = Path(args[args.index("--image") + 1])
            self.assertEqual(list(Path(cwd).iterdir()), [image])
            self.assertTrue(image.read_bytes().startswith(b"\x89PNG"))
            return subprocess.CompletedProcess([], 0, '[["open"]]', "")
        with patch("engine.chat_cli.subprocess.run", side_effect=fake):
            self.assertEqual(ask("plan", np.zeros((4, 4, 3), dtype=np.uint8)), '[["open"]]')


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)
