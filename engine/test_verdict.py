"""Small recorded examples. No models or simulation workers needed."""
import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from . import verdict

BUTTON = """body: panda
brain: watch
task: button
seed: 999999
"""

TRAY = """body: panda
brain: watch
task: tray
done:
  off <= 10 mm
"""


@patch.dict(os.environ, ENGINE_WORKERS="1", ENGINE_SLOTS="")
class TestVerdict(unittest.TestCase):
    def setUp(self):
        self.checker = patch.dict(sys.modules, {"engine.check_job": None})
        self.checker.start()
        self.addCleanup(self.checker.stop)

    def test_errors_stop_before_simulation(self):
        with patch.object(verdict.run, "run") as simulate:
            bad = verdict.verdict(TRAY + "  from_place <= 3 g")
            self.assertEqual(bad["problems"][0]["line"], 6)
            self.assertFalse(bad["runs"])
            issue = dict(level="error", line=3, text="Arm cannot reach.")
            sys.modules["engine.check_job"] = SimpleNamespace(check_text=lambda text: {"problems": [issue]})
            self.assertEqual(verdict.verdict(BUTTON)["problems"], [issue])
            simulate.assert_not_called()

    def test_only_physical_predictions_can_be_overridden(self):
        issue = dict(level="error", kind="press", line=3, text="Too stiff.")
        sys.modules["engine.check_job"] = SimpleNamespace(check_text=lambda text: {"problems": [issue]})
        with patch.object(verdict.run, "run", return_value=dict(columns=["t", "depth", "force"], rows=[[0, 0, 1]])):
            self.assertEqual(verdict.verdict(BUTTON)["total"], 0)
            self.assertEqual(verdict.verdict(BUTTON, anyway=True)["total"], 5)
            self.assertEqual(verdict.verdict("body: missing", anyway=True)["total"], 0)

    def test_hold_and_never(self):
        data = dict(columns=["force", "depth", "t"], rows=[[26, 0, 0], [2, 1.5, 0.6], [1, 2.2, 1]])
        spec = verdict.job.read(BUTTON)
        checks = verdict._grade(spec, verdict.run.clean(spec.config()), data)
        self.assertEqual([c["margin"] for c in checks], [0, -1])
        spec = verdict.job.read(BUTTON + "done:\n  depth >= 2.5 mm\nnever:\n  force < 1 N")
        checks = verdict._grade(spec, verdict.run.clean(spec.config()), data)
        self.assertEqual([c["margin"] for c in checks], [-1, -1, 0])       # the job forbids more than 25 N and read 26: own lines under done don't lift that

    def test_ranges_corners_and_seeds(self):
        text = TRAY + "seed: 999999\nsurvive:\n  mass: 50 to 200 g\n  shift: -20 to 20 mm\n  seeds: 2"
        def simulate(config, record):
            self.assertTrue(record)
            s = config["settings"]
            fails = s["mass"] == 200 and s["shift"] == -20 and config["seed"] == 0
            return dict(columns=["t", "off"], rows=[[0, 11 if fails else 4]])
        with patch.object(verdict.run, "run", simulate):
            result = verdict.verdict(text, quick=True)
        scored = [r["config"] for r in result["runs"] if r["phase"] == "job"]
        pairs = {(c["settings"]["mass"], c["settings"]["shift"]) for c in scored}
        self.assertEqual(len(pairs), 10)  # as written + four single changes + four corners + one inside
        self.assertEqual((result["passed"], result["total"]), (19, 20))
        self.assertEqual(result["worst"]["config"]["seed"], 0)
        self.assertEqual(result["worst"]["closest"]["margin"], -1)
        self.assertFalse(result["holds"])
        self.assertLessEqual(len(result["runs"]), 40)
        json.dumps(result, allow_nan=False)

    def test_one_setting_at_a_time_on_the_same_starts(self):
        text = TRAY + "seed: 7\nsettings:\n  mass: 200 g\nsurvive:\n  one at a time: weight, friction by 10 50 percent\n  seeds: 3"
        spec = verdict.job.read(text)
        self.assertEqual((spec.single["keys"], spec.single["steps"]), (["mass", "grip"], [-50, -10, 10, 50]))
        def simulate(config, record):
            s = config["settings"]      # heavier than 250 g fails; a start of its own (seed 8) fails once the block is slippery, and only passes when it is light
            fails = s["mass"] > 250 or (config["seed"] == 8 and (s["grip"] < 0.5 or s["mass"] >= 200))
            return dict(columns=["t", "off"], rows=[[0, 11 if fails else 4]])
        with patch.object(verdict.run, "run", simulate):
            out = verdict.verdict(text)
        self.assertEqual((out["total"], out["starts"]), (27, 3))       # the job as written and eight steps, three starts each
        rows = {(r["key"], r["percent"]): r for r in out["table"]}
        self.assertEqual((rows[None, 0]["passed"], rows[None, 0]["total"]), (2, 3))        # the control
        self.assertEqual((rows["mass", 50]["passed"], rows["mass", 50]["lost"], rows["mass", 50]["won"]), (0, 2, 0))
        self.assertEqual((rows["mass", -10]["passed"], rows["mass", -10]["won"]), (3, 1))
        self.assertEqual((rows["grip", -50]["passed"], rows["grip", -50]["lost"]), (2, 0))
        self.assertEqual(rows["mass", 10]["value"], 220)
        seeds = [[r["config"]["seed"] for r in out["runs"][i:i + 3]] for i in range(0, 27, 3)]
        self.assertTrue(all(s == [7, 8, 9] for s in seeds))        # the same starts in every row
        said = verdict.describe(out, "tray")
        self.assertIn("as written", said)
        self.assertRegex(said, r"block weight\s+\+50 %\s+300 g\s+0 of 3\s+lost 2")
        self.assertFalse(out["alike"])
        json.dumps(out, allow_nan=False)

    def test_one_at_a_time_says_what_it_cannot_do(self):
        head = "body: panda\nbrain: watch\ntask: tray\nsurvive:\n  one at a time: "
        errors = lambda line: [p.short for p in verdict.job.read(head + line).problems if p.level == "error"]
        self.assertEqual(errors("grip, mass by 10 20 percent"), [])
        self.assertEqual(errors("knock by 10 percent"), ["`knock` can't be varied in percent."])       # it is 0 in this job
        self.assertEqual(errors("colour by 10 percent"), ["No one setting called `colour`."])
        self.assertEqual(errors("block by 10 percent"), ["No one setting called `block`."])          # block weight or block friction?
        self.assertEqual(errors("mass by ten"), ["Can't read the `one at a time` line."])
        with patch.object(verdict.run, "run", lambda config, record: dict(columns=["t", "off"], rows=[[0, 4]])):
            out = verdict.verdict(TRAY + "survive:\n  one at a time: size by 60 percent\n  seeds: 2")      # 40 mm less 60% is under the 20 mm the job takes
        row = [r for r in out["table"] if r["percent"] == -60][0]
        self.assertTrue(row["outside"] and "passed" not in row)
        self.assertEqual(out["total"], 4)
        self.assertTrue(out["alike"])
        self.assertIn("not run", verdict.describe(out))

    def test_what_the_brain_believes(self):
        head = "body: panda\nbrain: routine\ntask: tray\nsettings:\n  size: 44 mm\n"
        spec = verdict.job.read(head + "believed:\n  size: 40 mm\n")
        self.assertEqual((spec.problems, spec.believed, spec.config()["believed"]), ([], dict(size=40), dict(size=40)))
        self.assertEqual(verdict.run.clean(spec.config())["believed"], dict(size=40))
        self.assertNotIn("believed", verdict.job.read(head + "believed:\n  size: 44 mm\n").config())       # what is true is not a belief
        errors = lambda text: [p.short for p in verdict.job.read(head + text).problems if p.level == "error"]
        self.assertEqual(errors("believed:\n  shift: 10 mm\n"), ["A brain can't believe something else about `shift`."])       # where a thing stands it sees or doesn't
        self.assertEqual(errors("believed:\n  size: 40 g\n"), ["Wrong unit: g, should be mm."])
        self.assertEqual(len(errors("believed:\n  size: 400 mm\n")), 1)
        again = verdict.job.read(verdict.job.write(spec.config()))        # a saved choice keeps it
        self.assertEqual((again.problems, again.believed), ([], dict(size=40)))

    def test_one_at_a_time_unknown_to_the_brain(self):
        text = TRAY + "settings:\n  mass: 200 g\nsurvive:\n  one at a time, unknown to the brain: weight, size by 10 percent\n  seeds: 2"
        seen = []
        def simulate(config, record):
            seen.append(config)
            return dict(columns=["t", "off"], rows=[[0, 4]])
        with patch.object(verdict.run, "run", simulate):
            out = verdict.verdict(text)
        self.assertTrue(out["unknown"])
        self.assertEqual([c.get("believed") for c in seen[:2]], [None, None])       # the job as written: nothing to believe
        self.assertEqual({(c["settings"]["mass"], c["believed"]["mass"]) for c in seen if "mass" in c.get("believed", {})}, {(180, 200), (220, 200)})
        self.assertEqual({(c["settings"]["size"], c["believed"]["size"]) for c in seen if "size" in c.get("believed", {})}, {(36, 40), (44, 40)})
        self.assertIn("The brain is not told", verdict.describe(out))
        spec = verdict.job.read("body: panda\nbrain: watch\ntask: tray\nsettings:\n  blur: 10 mm\nsurvive:\n  one at a time, unknown to the brain: blur by 10 percent\n")
        self.assertEqual([p.short for p in spec.problems], ["`blur` can't be unknown to the brain."])

    def test_a_setting_that_is_on_or_off_is_not_tried_halfway(self):
        seen = []
        def simulate(config, record):
            seen.append(config["settings"]["look"])
            return dict(columns=["t", "off"], rows=[[0, 11 if config["settings"]["look"] else 4]])
        with patch.object(verdict.run, "run", simulate):
            out = verdict.verdict(TRAY + "survive:\n  seeds: 1")      # used to stop with "Choose 0 or 1 for look" at 0.25
        self.assertEqual(set(seen), {0, 1})
        self.assertIn("look", [p["key"] for p in out["breaks"]])

    def test_a_knock_that_never_came(self):
        """The hand never gets within 60 mm of the drawer's front, so the run passes without its knock. That isn't holding (29 December)."""
        text = "body: panda\nbrain: watch\ntask: drawer\nseed: 1\nsettings:\n  knock: 30 mm\n  knock_high: {} mm\nsurvive:\n  seeds: 1\n"
        out = verdict.verdict(text.format(60), quick=True)
        self.assertEqual((out["passed"], out["total"], out["unknocked"], out["holds"]), (1, 1, 1, False))
        said = verdict.describe(out, "drawer")
        self.assertIn("drawer: NOT TESTED", said)
        self.assertIn("in 1 of 1 attempts the knock never came", said)
        out = verdict.verdict(text.format(100), quick=True)
        self.assertEqual((out["unknocked"], out["holds"]), (0, out["passed"] == out["total"]))
        self.assertNotIn("NOT TESTED", verdict.describe(out, "drawer"))

    def test_search_is_separate(self):
        def simulate(config, record):
            return dict(columns=["t", "off"], rows=[[0, config["settings"]["mass"] / 62]])
        with patch.object(verdict.run, "run", simulate):
            result = verdict.verdict(TRAY)
        self.assertTrue(result["holds"])
        self.assertEqual(result["passed"], 5)
        p, = result["breaks"]
        self.assertLessEqual(p["good"], 620)
        self.assertGreater(p["bad"], 620)
        self.assertLessEqual(p["bad"] - p["good"], 10)
        self.assertIn("HOLDS", verdict.describe(result))

    def test_interior_failure_with_passing_endpoints(self):
        def simulate(config, record):
            mass = config["settings"]["mass"]
            return dict(columns=["t", "off"], rows=[[0, 15 if 300 <= mass <= 420 else 0]])
        with patch.object(verdict.run, "run", simulate):
            result = verdict.verdict(TRAY + "survive:\n  mass: 400 to 500 g\n  seeds: 1", quick=True)
        self.assertFalse(result["holds"])
        self.assertLessEqual(result["breaks"][0]["bad"], 310)

    def test_many_corners_and_budget(self):
        text = TRAY + """survive:
  mass: 50 to 200 g
  size: 25 to 50 mm
  shift: -20 to 20 mm
  blur: 1 to 10 mm
  shake: 1 to 10 mm
  seeds: 4
"""
        with patch.object(verdict.run, "run", return_value=dict(columns=["t", "off"], rows=[[0, 1]])):
            result = verdict.verdict(text)
            self.assertTrue(result["holds"])
            self.assertEqual(result["total"], (1 + 10 + 16 + 4) * 4)
            self.assertLessEqual(len(result["runs"]), 150)
            self.assertFalse(result["breaks"])
            preview = verdict.verdict(text, quick=True)
            self.assertEqual(preview["total"], 28)
            self.assertLessEqual(len(preview["runs"]), 45)
            self.assertIn("1 of the 4 seeds", verdict.describe(preview))
