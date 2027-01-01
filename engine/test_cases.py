"""python -m unittest engine.test_cases"""
import unittest
from unittest.mock import patch

from . import cases, job
from .job_server import job_request

TEXT = """body: panda
brain: watch
task: tray
seed: 7
settings:
  mass: 200 g
cases:
  far 1: shift=-95 mm, seed=3
  far 2: shift=95
  slippery 1: grip=0.1, mass=1500 g      # no hand of this strength holds it
"""


class Cases(unittest.TestCase):
    def test_a_line_changes_only_what_it_names(self):
        spec = job.read(TEXT)
        self.assertEqual(spec.problems, [])
        got = [(c["settings"].get("shift"), c["settings"]["mass"], c["seed"]) for c in spec.configs()]
        self.assertEqual(got, [(-95, 200, 3), (95, 200, 7), (None, 1500, 7)])
        self.assertEqual(len(job.read(TEXT.split("cases:")[0]).configs()), 1)       # no list: the job itself

    def test_written_and_read_again_it_is_the_same_list(self):
        spec = job.read(TEXT)
        again = job.read(job.write(spec.config(), cases=spec.cases))
        self.assertEqual(again.problems, [])
        self.assertEqual([(c["name"], c["settings"], c["seed"]) for c in again.cases], [(c["name"], c["settings"], c["seed"]) for c in spec.cases])

    def test_mistakes_are_named_with_their_line(self):
        for bad, word in (("far: shift", "looks like"), ("far: shift=500 mm", "takes"), ("far: colour=3", "no setting"), ("far: mass=3 kg", "kg"),
                          ("far: seed=1.5", "whole number"), ("far: shift=1, shift=2", "once")):
            spec = job.read(TEXT + "  " + bad + "\n")
            self.assertEqual([p.line for p in spec.bad()], [11], bad)
            self.assertIn(word, spec.bad()[0].text, bad)

    def test_every_brain_gets_the_same_list(self):
        todo = cases.runs(job.read(TEXT), ["watch", "glance"])
        self.assertEqual([c["settings"] for _, c, _ in todo[:3]], [c["settings"] for _, c, _ in todo[3:]])
        rows = [cases._one(t) for t in todo[:3]]
        self.assertEqual([r["passed"] for r in rows], [True, True, False])
        self.assertEqual(cases.table(rows).split("\n")[1:], ["far       2 of 2", "slippery  0 of 1", "all       2 of 3"])
        with self.assertRaises(ValueError):
            cases.runs(job.read(TEXT.split("cases:")[0]))

    def test_two_lines_that_differ_only_in_what_the_brain_believes(self):
        """The same part, the same start: once the brain is told its true width, once it assumes the usual 40 mm."""
        head = TEXT.split("cases:")[0].replace("mass: 200 g", "size: 52 mm")
        spec = job.read(head + "cases:\n  told: seed=3\n  assumed: seed=3, believed.size=40 mm\n")
        self.assertEqual(spec.problems, [])
        told, assumed = spec.configs()
        self.assertEqual({k for k in told.keys() | assumed.keys() if told.get(k) != assumed.get(k)}, {"believed"})
        self.assertEqual((told.get("believed"), assumed["believed"], assumed["settings"]["size"]), (None, dict(size=40), 52))
        self.assertEqual([c.get("believed") for _, c, _ in cases.runs(spec)], [None, dict(size=40)])       # and so it reaches the run
        # written `believed size=40 mm` too; several numbers; and a line's own setting is what its belief is held against
        more = job.read(head + "cases:\n  a: believed size=40 mm, believed.mass=80 g\n  b: size=40 mm, believed.size=40 mm\n")
        self.assertEqual([c.get("believed") for c in more.configs()], [dict(size=40, mass=80), None])
        # the file's own belief holds for every line; a line can replace it, or tell the truth for once
        whole = job.read(head + "believed:\n  size: 40 mm\ncases:\n  assumed: seed=1\n  told: seed=1, believed.size=52 mm\n  nearly: seed=1, believed.size=50 mm\n")
        self.assertEqual([c.get("believed") for c in whole.configs()], [dict(size=40), None, dict(size=50)])
        again = job.read(job.write(spec.config(), cases=spec.cases))
        self.assertEqual((again.problems, [c.get("believed") for c in again.configs()]), ([], [None, dict(size=40)]))
        for bad, word in (("x: believed.shift=10 mm", "not one of the job's own settings"), ("x: believed.size=40 g", "mm"), ("x: believed.size=400 mm", "takes"),
                          ("x: believed.size=40 mm, believed.size=41 mm", "once"), ("x: believed.size", "looks like")):
            (p,) = job.read(head + "cases:\n  " + bad + "\n").bad()
            self.assertEqual(p.line, 8, bad)
            self.assertIn(word, p.text + p.fix, bad)

    def test_a_belief_that_is_the_usual_value_holds_for_the_lines_that_change_it(self):
        """"The brain assumes the usual jar" over a list of jars: until 30 December the reader dropped a belief equal to the
        file's own value before it came to the lines, and every line ran with the brain knowing the truth."""
        spec = job.read("body: panda\nbrain: watch\ntask: jar\nbelieved:\n  turns: 0.5\ncases:\n  short: turns=0.4\n  usual: turns=0.5\n  long: turns=0.6\n  longer: turns=0.7\n")
        self.assertEqual(spec.problems, [])
        self.assertEqual([(c["settings"]["turns"], c.get("believed")) for c in spec.configs()], [(0.4, dict(turns=0.5)), (0.5, None), (0.6, dict(turns=0.5)), (0.7, dict(turns=0.5))])
        self.assertEqual([c.get("believed") for _, c, _ in cases.runs(spec)], [dict(turns=0.5), None, dict(turns=0.5), dict(turns=0.5)])       # and so it reaches the run
        self.assertNotIn("believed", spec.config())         # the file's own job, with no line: what is true is no belief
        # the same where the file sets the value itself and a line changes it
        own = job.read("body: panda\nbrain: watch\ntask: jar\nsettings:\n  turns: 0.75\nbelieved:\n  turns: 0.75\ncases:\n  as it is: seed=1\n  longer: turns=1\n")
        self.assertEqual([c.get("believed") for c in own.configs()], [None, dict(turns=0.75)])
        # written out and read again, the file still says what the brain assumes for every line
        again = job.read(job.write(spec.config(), cases=spec.cases, assumed=spec.assumed))
        self.assertEqual((again.problems, [c.get("believed") for c in again.configs()]), ([], [dict(turns=0.5), None, dict(turns=0.5), dict(turns=0.5)]))

    def test_two_lines_that_differ_only_in_the_simulator(self):
        """The same run in two simulators, from one file. A made-up second simulator stands in, so the test needs none installed."""
        head = TEXT.split("cases:")[0]
        with patch.dict(job.SIMS, {"other": dict(name="Other One", arms=("panda", "ur5e"), jobs=("tray",))}):
            spec = job.read(head + "cases:\n  here: seed=3\n  there: seed=3, simulator=other\n  by its name: seed=3, sim=Other One\n  back: seed=3, simulator=mujoco\n")
            self.assertEqual(spec.problems, [])
            here, there, named, back = spec.configs()
            self.assertEqual({k for k in here.keys() | there.keys() if here.get(k) != there.get(k)}, {"sim"})
            self.assertEqual([c.get("sim") for c in (here, there, named, back)], [None, "other", "other", None])
            whole = job.read(head.replace("seed: 7", "simulator: other\nseed: 7") + "cases:\n  there: seed=3\n  here: seed=3, simulator=mujoco\n")       # the file's own simulator, and a line that leaves it
            self.assertEqual((whole.problems, [c.get("sim") for c in whole.configs()]), ([], ["other", None]))
            again = job.read(job.write(spec.config(), cases=spec.cases))
            self.assertEqual((again.problems, [c.get("sim") for c in again.configs()]), ([], [None, "other", "other", None]))
            both = job.read(head + "cases:\n  x: seed=3, believed.mass=100 g, simulator=other\n").configs()[0]
            self.assertEqual((both["believed"], both["sim"]), (dict(mass=100), "other"))
            for text, word in ((head + "cases:\n  x: simulator=gazebo\n", "no simulator called `gazebo`"), (head + "cases:\n  x: sim=other, sim=mujoco\n", "once"),
                               (head.replace("body: panda", "body: gen3") + "cases:\n  x: simulator=other\n", "can't run the Kinova Gen3 yet"),
                               (head.replace("task: tray", "task: stack").replace("  mass: 200 g\n", "") + "cases:\n  x: simulator=other\n", "can't run the job `stack` yet")):
                (p,) = job.read(text).bad()
                self.assertIn(word, p.text, text)

    def test_the_export_says_what_each_controller_knew_and_what_every_check_read(self):
        head = TEXT.split("cases:")[0].replace("mass: 200 g", "size: 52 mm\n  shift: 0 mm")
        spec = job.read(head + "cases:\n  told: seed=3\n  assumed: seed=3, believed.size=40 mm\n  nearly: seed=3, believed.size=50 mm\n")
        rows = [cases._one(t) for t in cases.runs(spec, ["routine"])]
        self.assertEqual([r["told"] for r in rows], ["true settings", "usual settings: size 40 mm (true 52 mm)", "believed: size 50 mm (true 52 mm)"])
        table = cases.sheet(rows, "tray")
        head, first, second = table[0], dict(zip(table[0], table[1])), dict(zip(table[0], table[2]))
        self.assertEqual(head[:5], ["case", "brain", "simulator", "told", "seed"])
        self.assertEqual((first["simulator"], first["believed_size"], second["believed_size"], second["size"]), ("MuJoCo", "", 40, 52))
        # every check of the job with what was measured, what was needed and whether it held
        self.assertIn("measured_off_mm", head)
        self.assertRegex(first["needed_off"], r"^at most \d+ mm from the middle$")
        self.assertIsInstance(first["measured_off_mm"], float)
        self.assertIs(first["held_off"], first["passed"])
        self.assertEqual(len(head), len(set(head)))
        # a brain that is not given the job's numbers
        self.assertEqual(cases.told(dict(body="panda", brain="remote", task="tray", settings={})), "position and clock only")
        self.assertEqual(cases.told(dict(body="panda", brain="learned10", task="tray", settings={})), "position and clock only")

    def test_the_page_says_it_does_not_run_the_list(self):
        said = job_request("read", dict(text=TEXT, draws=True, grades=True))
        self.assertTrue(said["ok"])
        self.assertIn("not the 3 runs under `cases:`", said["problems"][0]["text"])


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
