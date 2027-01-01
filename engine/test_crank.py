"""Counterexamples for the crank. Arriving at the mark alone must never pass."""
import unittest
from unittest.mock import patch

from .brains import Step
from .run import run
from .tasks.crank import Crank


class TestCrank(unittest.TestCase):
    def attempt(self, **settings):
        return run(dict(body="panda", brain="watch", task="crank", settings=dict(shift=0, **settings)))

    def unloaded_for(self, readings):
        """The usual turn, with the pads' force read as zero for so many readings from 180 degrees on. The pads stay where they
        are: MuJoCo 3.8.1 unloads them for a moment by itself, 4.2.0 never does in a turn that passes."""
        grip, left = Crank._grip, [readings]

        def read(task, m, d, angle):
            if angle < 180 or not left[0]:
                return grip(task, m, d, angle)
            left[0] -= 1
            with patch.object(task.sim, "contacts", lambda found=list(task.sim.contacts()): [(a, b, 0.0) for a, b, _ in found]):
                return grip(task, m, d, angle)

        with patch.object(Crank, "_grip", read):
            result = self.attempt()
        self.assertEqual(left[0], 0)
        return result, dict(zip(result["columns"], result["rows"][-1]))

    def test_unloaded_pads_still_against_the_handle(self):
        result, final = self.unloaded_for(2)
        self.assertLess(final["loaded_turn"], 360)
        self.assertGreaterEqual(final["bridged"], 2)
        self.assertLessEqual(final["separation"], 0.1)
        self.assertEqual(final["regrips"], 0)
        self.assertTrue(result["passed"], result["why"])

    def test_pads_unloaded_for_too_long_do_not_carry_the_turn(self):
        result, final = self.unloaded_for(Crank.GAP_READINGS + 1)
        self.assertGreaterEqual(final["regrips"], 1)
        self.assertFalse(result["passed"])

    def test_fixed_handle_slides_even_though_it_reaches_the_mark(self):
        result = self.attempt(swivel=0)
        checks = {c["key"]: c["passed"] for c in result["checks"]}
        self.assertTrue(checks["error"])
        self.assertFalse(checks["slip"])
        self.assertFalse(result["passed"])

    def test_open_fingers_do_not_carry_the_turn_across_the_gap(self):
        original = Crank.steps

        def release(task):
            steps = original(task)
            at = next(i for i, step in enumerate(steps) if step.name == "Wind to 182 degrees") + 1
            steps[at:at] = [Step("Open halfway", wait=0.55),
                            Step("Take hold again", grip=1, wait=1, feel=True, settle=0.42)]
            return steps

        with patch.object(Crank, "steps", release):
            result = self.attempt()
        rows = [dict(zip(result["columns"], r)) for r in result["rows"]]
        self.assertTrue(any(r["clear"] and 150 < r["angle"] < 210 for r in rows))
        self.assertGreaterEqual(rows[-1]["regrips"], 1)
        checks = {c["key"]: c["passed"] for c in result["checks"]}
        self.assertTrue(checks["error"])
        self.assertFalse(checks["carried"])
        self.assertFalse(result["passed"])
