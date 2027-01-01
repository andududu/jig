"""Drawing variations from a job's ranges, and a job file that carries everything its run needs. Nothing is simulated."""
import re
import unittest
from unittest.mock import patch

from . import job, ranges, run
from .bodies import BODIES
from .job_server import job_request

WATCH = f"the brain “{run.BRAINS['watch']['name']}”"       # a brain is named in a sentence as the page names it, whatever that is this week

JOB = """body: panda
brain: watch
task: tray
seed: 3

settings:
  size: 52 mm
  mass: 740 g
  grip: 0.25

survive:
  mass: 600 to 900 g
  grip: 0.1 to 0.3
"""
SURVIVE = dict(mass=[600, 900], grip=[0.1, 0.3])
# The button's measured rules are off since it is a real one (check_job.CHANGED, 30 December 2026). These tests are about how such rules speak, so they
# switch them on for themselves. Once the button is measured again its numbers here change, and this goes.
MEASURED_BUTTON = patch("engine.check_job.CHANGED", ())


class TestRanges(unittest.TestCase):
    def config(self):
        return run.clean(job.read(JOB).config())

    def test_every_run_is_inside_the_ranges_and_none_is_the_same(self):
        todo = ranges.draw(self.config(), SURVIVE, 20)
        self.assertEqual(len(todo), 20)
        points = [(c["settings"]["mass"], c["settings"]["grip"]) for c in todo]
        self.assertEqual(len(set(points)), 20)
        for mass, grip in points:
            self.assertTrue(600 <= mass <= 900 and 0.1 <= grip <= 0.3)
        self.assertTrue(all(c["settings"]["size"] == 52 for c in todo))        # what isn't listed stays as written
        self.assertEqual([c["seed"] for c in todo], list(range(3, 23)))

    def test_the_heavy_slippery_corner_comes_first_then_the_other_corners(self):
        points = [(c["settings"]["mass"], c["settings"]["grip"]) for c in ranges.draw(self.config(), SURVIVE, 20)]
        self.assertEqual(points[0], (900, 0.1))
        self.assertEqual(set(points[:4]), {(600, 0.1), (600, 0.3), (900, 0.1), (900, 0.3)})

    def test_the_draws_are_spread_evenly(self):
        rest = ranges.draw(self.config(), SURVIVE, 20)[4:]
        for key, (low, high) in SURVIVE.items():
            values = sorted(c["settings"][key] for c in rest)
            slice_ = (high - low) / len(rest)
            for i, v in enumerate(values):      # one draw in every slice of the range, give or take the rounding
                self.assertAlmostEqual(v, low + slice_ * (i + 0.5), delta=slice_ / 2 + 0.006)

    def test_the_same_job_gives_the_same_runs(self):
        self.assertEqual(ranges.draw(self.config(), SURVIVE, 20), ranges.draw(self.config(), SURVIVE, 20))
        other = ranges.draw(dict(self.config(), seed=4), SURVIVE, 20)
        self.assertNotEqual([c["settings"] for c in other[4:]], [c["settings"] for c in ranges.draw(self.config(), SURVIVE, 20)[4:]])

    def test_a_range_that_cannot_be_run_is_refused_in_words(self):
        for survive, word in ((dict(mass=[600, 5000]), "can go from 20 to 4000 g"), (dict(thickness=[1, 2]), "no setting called thickness"),
                              (dict(mass=[900, 600]), "runs backwards"), (dict(mass=[600]), "a low and a high"), (dict(mass=["a", "b"]), "a low and a high")):
            with self.assertRaises(ValueError) as e:
                ranges.draw(self.config(), survive, 20)
            self.assertIn(word, str(e.exception))

    def test_the_server_calls(self):
        ask = dict(self.config(), count=20, survive=SURVIVE)
        usual = lambda a, n: ["usual"] * n
        self.assertEqual(ranges.batch(dict(self.config()), 5, usual), ["usual"] * 5)
        self.assertEqual(len(ranges.batch(ask, 20, usual)), 20)
        kept = ranges.record(ask, self.config())
        self.assertEqual(kept["survive"], SURVIVE)
        self.assertEqual(ranges.record(self.config(), self.config()), self.config())
        b = dict(kind="many", config=kept, runs=[dict(config=c, passed=True, why="") for c in ranges.batch(ask, 20, usual)])
        self.assertEqual(ranges.result(b)["told"]["line"], "20 of 20 passed, block weight 600 to 900 g, block friction 0.1 to 0.3")
        self.assertNotIn("told", ranges.result(dict(b, config=self.config())))


class TestEdges(unittest.TestCase):
    """How far a range holds. The numbers come from the measured grip, so only their order is fixed here."""
    def said(self, survive):
        from .check_job import check_text
        config = run.clean(dict(body="panda", brain="watch", task="tray", settings=dict(size=52, mass=740, grip=0.25)))
        found = check_text(job.write(config, survive=survive, seeds=1))
        return [p for p in found["problems"] if p["kind"] == "survive"], found["job"].edges

    def test_a_range_that_goes_too_far_says_where_it_stops_holding(self):
        problems, edges = self.said(dict(mass=(600, 4000), grip=(0.1, 0.3)))
        self.assertEqual(problems[0]["level"], "error")
        self.assertRegex(problems[0]["text"], r"At block friction 0\.1, nothing stops it up to block weight \d+ g; from there to \d+ g it is too close to call, and above that it will fail\.")
        self.assertRegex(problems[0]["fix"], r"'Block weight' 600 to \d+ g")
        mass = next(e for e in edges if e["key"] == "mass")
        self.assertTrue(600 <= mass["sure"] < mass["fails"] <= 4000)
        self.assertEqual((mass["far"], mass["near"], mass["at"]["grip"]), (600, 4000, 0.1))

    def test_a_range_the_check_has_nothing_against_says_nothing(self):
        self.assertEqual(self.said(dict(mass=(100, 300), grip=(0.5, 0.9))), ([], []))

    def test_walking_one_setting(self):
        from .check_job import along
        spec = job.read(job.write(run.clean(dict(body="panda", brain="watch", task="tray", settings=dict(size=52, mass=740, grip=0.25))), survive={}, seeds=1))
        sure, fails = along(spec, "size", dict(size=120), 40, 0.5)
        self.assertTrue(40 < sure <= fails < 120)
        self.assertEqual(along(spec, "size", dict(size=60), 40, 0.5), (60, None))       # clear all the way
        self.assertIsNone(along(spec, "size", dict(size=120), 119, 0.5))               # even the good end isn't clear


class TestJobFile(unittest.TestCase):
    def test_reading_hands_the_ranges_to_the_page(self):
        refused = job_request("read", dict(text=JOB))       # a page that would run every variation at one value
        self.assertFalse(refused["ok"])
        self.assertEqual((refused["config"], refused["survive"]), (None, {}))
        self.assertIn("can't run a range yet", refused["problems"][0]["text"])
        out = job_request("read", dict(text=JOB, draws=True))
        self.assertTrue(out["ok"])
        self.assertEqual(out["survive"], dict(mass=[600, 900], grip=[0.1, 0.3]))
        self.assertEqual(out["over"], "block weight 600 to 900 g, block friction 0.1 to 0.3")
        self.assertFalse([p for p in out["problems"] if p["level"] == "error"])

    def test_writing_keeps_the_ranges_the_job_still_has(self):
        out = job_request("write", dict(self.remote(), survive=dict(mass=[600, 900], spring=[1, 2], grip=[0.3, 0.1]), seeds=4))
        self.assertEqual(out["survive"], dict(mass=[600, 900]))
        back = job.read(out["text"])
        self.assertEqual((back.survive, back.seeds, back.problems), (dict(mass=(600, 900)), 4, []))

    def remote(self):
        return run.clean(dict(body="panda", brain="remote", task="tray", seed=7, told=dict(address="http://127.0.0.1:4999/act", cameras="top"),
                              settings=dict(size=52, mass=740, grip=0.25)))

    def test_a_saved_file_gives_the_same_run_back(self):
        for config in (self.remote(), run.clean(dict(body="ur5e", brain="watch", task="drawer", seed=12)), run.clean(dict(body="panda", brain="remote", task="tray"))):
            text = job.write(config)
            back = job.read(text)
            self.assertEqual(back.problems, [])
            self.assertEqual(run.clean(back.config()), config)
            self.assertIn("simulator: mujoco", text)
        self.assertIn("address: http://127.0.0.1:4999/act", job.write(self.remote()))

    def test_simulator_and_brain_lines(self):
        base = job.write(run.clean(dict(body="ur5e", brain="watch", task="drawer")))
        for line, word in (("simulator: gazebo", "no simulator called `gazebo`"), ("adress: http://x", "I don't know what `adress` is"),
                           ("address: http://x", "I don't know what `address` is")):
            found = job.read(base.replace("seed: 0", line)).problems
            self.assertEqual([p.line for p in found], [base.splitlines().index("seed: 0") + 1])
            self.assertIn(word, found[0].text)
        self.assertEqual(job.read(base.replace("simulator: mujoco", "simulator: MuJoCo")).problems, [])
        typo = job.read(job.write(self.remote()).replace("address:", "adress:")).problems
        self.assertIn("Did you mean address?", typo[0].fix)


class TestDrops(unittest.TestCase):
    TEXT = "body: panda\nbrain: watch\ntask: tray\ndone:\n  off <= 60 mm\nnever:\n  drop\n"

    def test_a_job_can_forbid_drops(self):
        from . import verdict
        spec = job.read(self.TEXT)
        self.assertEqual((spec.problems, spec.never), ([], [("drops", ">", 0.0, "")]))
        config = run.clean(spec.config())
        clean_run = dict(columns=["t", "off", "drops"], rows=[[0, 300, 0], [5, 1, 0]])
        dropped = dict(columns=["t", "off", "drops"], rows=[[0, 300, 0], [2, 200, 1], [5, 1, 1]])
        self.assertTrue(all(c["passed"] for c in verdict._grade(spec, config, clean_run)))
        bad = [c for c in verdict._grade(spec, config, dropped) if not c["passed"]]
        self.assertEqual([(c["part"], c["key"], c["got"]) for c in bad], [("never", "drops", 1)])
        # without the line a drop that is picked up again still counts as done
        plain = job.read(self.TEXT.replace("never:\n  drop\n", ""))
        self.assertTrue(all(c["passed"] for c in verdict._grade(plain, config, dropped)))

    def test_the_written_file_says_how(self):
        text = job.write(run.clean(dict(body="panda", brain="watch", task="tray")))
        self.assertIn("For example:   drop", text)
        self.assertEqual(job.read(text).never, [])


class TestOwnLines(unittest.TestCase):
    """A file's own lines under done: and never:, for runs started from the page."""
    def config(self):
        return run.clean(dict(body="panda", brain="watch", task="tray"))

    def recording(self, drops=0, off=1.0):
        from . import own
        usual = [dict(label=label, key=key, passed=True, got=0.0, limit=limit, need="at most" if op != ">=" else "at least", unit=unit)
                 for label, key, op, limit, unit in run.TASKS["tray"](self.config()["settings"]).checks()]
        columns = ["t", "off", "drops"]
        rows = [[0.0, 300.0, 0], [3.0, 200.0, drops], [6.0, off, drops]]
        return dict(config=self.config(), grippers=2, passed=True, why="", checks=usual, seconds=6.0, tries=1, drops=drops, columns=columns, rows=rows)

    def test_reading_and_writing_carry_them(self):
        text = job.write(self.config()).replace("never:\n", "never:\n  drop\n")
        refused = job_request("read", dict(text=text))
        self.assertFalse(refused["ok"])
        self.assertIsNone(refused["own"])
        got = job_request("read", dict(text=text, grades=True))
        self.assertTrue(got["ok"])
        self.assertEqual(got["own"], dict(done=None, never=[["drops", ">", 0.0]]))
        written = job_request("write", dict(self.config(), own=got["own"]))
        self.assertIn("  drops > 0", written["text"])
        self.assertEqual(job_request("read", dict(text=written["text"], grades=True))["own"], got["own"])
        self.assertIsNone(job_request("read", dict(text=job.write(self.config()), grades=True))["own"])
        dropped = job_request("write", dict(self.config(), own=dict(done=[["tower", "<=", 3]], never=[])))       # a line the job can't read is not kept
        self.assertIsNone(dropped["own"])

    def test_a_drop_fails_the_run_when_the_file_forbids_it(self):
        from . import own
        lines = dict(done=None, never=[["drops", ">", 0]])
        clean_run = own.judge(self.recording(), lines)
        self.assertTrue(clean_run["passed"])
        self.assertEqual(len(clean_run["checks"]), len(self.recording()["checks"]) + 1)
        self.assertEqual({k: clean_run["checks"][-1][k] for k in ("label", "need", "got", "passed", "own")},
                         dict(label="Dropped what it was holding", need="never", got=0.0, passed=True, own=True))
        bad = own.judge(self.recording(drops=2), lines)
        self.assertFalse(bad["passed"])
        self.assertEqual(bad["why"], "Your own line failed: it dropped what it was holding twice, and the file says never.")
        self.assertEqual(bad["own"], dict(done=None, never=[["drops", ">", 0.0]]))
        self.assertEqual(own.judge(self.recording(drops=2), None), self.recording(drops=2))       # no lines: the run as the engine judged it

    def test_own_done_lines_replace_the_usual_ones(self):
        from . import own
        strict = own.judge(self.recording(off=30.0), dict(done=[["off", "<=", 20]], never=[]))
        self.assertFalse(strict["passed"])
        mine = [c for c in strict["checks"] if c.get("own")]
        self.assertEqual([(c["need"], c["got"], c["passed"]) for c in mine], [("at most 20 mm", 30.0, False)])
        forbidden = sum(op == "never >" for _, _, op, *_ in run.TASKS["tray"](self.config()["settings"]).checks())
        self.assertEqual(len(strict["checks"]), forbidden + 1)       # what the job forbids at any time stays, its checks of the end are replaced
        self.assertTrue(own.judge(self.recording(off=10.0), dict(done=[["off", "<=", 20]], never=[]))["passed"])

    def test_lines_the_job_cannot_read_are_refused_in_words(self):
        from . import own
        for lines, word in ((dict(done=[["tower", "<=", 3]]), "doesn't record anything called tower"), (dict(never=[["drops", ">=", 0]]), "Under never use < or >"),
                            (dict(done=[["off", "<=", "far"]]), "has to be a number"), (dict(done="off <= 3"), "have to be a list")):
            with self.assertRaises(ValueError) as e:
                own.checked("tray", lines)
            self.assertIn(word, str(e.exception))
        self.assertIsNone(own.checked("tray", None))
        self.assertIsNone(own.checked("tray", dict(done=None, never=[])))


class TestGripForce(unittest.TestCase):
    def config(self, **more):
        return run.clean(dict(body="panda", brain="watch", task="tray", settings=dict(size=40, mass=700, grip=0.1), **more))

    def test_the_file_carries_the_force_and_the_makers_range(self):
        text = job.write(self.config(force=55))
        self.assertIn("force: 55 N", text)
        self.assertIn("Franka Hand manual, p. 12: 30 to 70 N", text)
        self.assertEqual(run.clean(job.read(text).config()), self.config(force=55))
        usual = job.write(self.config())
        self.assertIn("force: 50 N", usual)                                     # the usual force is written too, so the file says what the run used
        self.assertEqual(run.clean(job.read(usual).config()), self.config())      # and read back it is no change
        with patch.dict(BODIES, {"xarm7": dict(BODIES["xarm7"], force=None)}):      # a gripper with no figure at all has no such line
            self.assertNotIn("force:", job.write(run.clean(dict(body="xarm7", brain="watch", task="tray"))))
        ours = job.write(run.clean(dict(body="g1", brain="watch", task="tray", force=12)))
        self.assertIn("force: 12 N", ours)
        self.assertIn("Our estimate, not the maker's figure", ours)             # where the range is ours, the file says so

    def test_a_force_the_maker_does_not_allow_is_refused(self):
        text = job.write(self.config(force=55))
        for line, word in (("force: 80 N", "10 N too high"), ("force: 20 N", "10 N too low"), ("force: 55 kg", "set in N"), ("force: lots", "looks like")):
            found = job.read(text.replace("force: 55 N", line)).problems
            self.assertEqual([(p.level, p.line) for p in found], [("error", 4)])
            self.assertIn(word, found[0].text)
        with patch.dict(BODIES, {"xarm7": dict(BODIES["xarm7"], force=dict(now=32, source="one figure and no range"))}):      # a gripper with one figure only
            fixed = job.write(run.clean(dict(body="xarm7", brain="watch", task="tray"))).replace("brain: watch", "force: 30 N\nbrain: watch")
            self.assertIn("can't be changed", job.read(fixed).problems[0].text)

    def test_the_check_answers_for_the_force_that_is_set(self):
        from .check_job import check
        weak, usual = check(self.config(force=30)), check(self.config())
        self.assertEqual([(p["level"], p["kind"]) for p in weak], [("error", "squeeze")])
        self.assertIn("grip force set to 30 N instead of the usual 50", weak[0]["text"])
        self.assertRegex(weak[0]["fix"], r"[Tt]urn the grip force up to \d+ N or more \(now 30 N; Franka Hand manual")
        self.assertEqual(usual, [])
        heavy = check(run.clean(dict(body="panda", brain="watch", task="tray", settings=dict(size=40, mass=1500, grip=0.1))))
        self.assertIn("(grip force 50 N; Franka Hand manual, p. 12: 30 to 70 N)", heavy[0]["text"])


class TestShapes(unittest.TestCase):
    """A weight set outside the part: the engine doesn't build it, so the check says so for every robot. Against real
    runs: on 1,350 stored tray and stack ones the rule spoke 103 times, each time where the run gave that reason, and
    missed none; push, sort and the table job were tried by hand."""

    def said(self, body="panda", task="tray", **settings):
        from .check_job import check
        return check(dict(body=body, brain="watch", task=task, settings=settings))

    def test_weight_outside_the_part(self):
        for task, settings, outside in (("tray", dict(offset=19), False), ("tray", dict(offset=20), True), ("tray", dict(offset=-25), True),
                                        ("tray", dict(offset=30, depth=80), False), ("tray", dict(offset=40, depth=80), True),
                                        ("tray", dict(shape=1, offset=30, depth=80), True),       # a cylinder has no depth
                                        ("stack", dict(offset=22), False), ("stack", dict(offset=23), True), ("push", dict(offset=39), False), ("push", dict(offset=40), True),
                                        ("sort", dict(offset=20), True)):
            found = [p for p in self.said(task=task, **settings) if p["kind"] == "weight"]
            self.assertEqual(bool(found), outside, (task, settings))
            self.assertTrue(all(p["level"] == "error" for p in found))

    def test_every_robot_and_the_words(self):
        for body in ("panda", "so100", "allegro"):
            (p,) = [p for p in self.said(body=body, offset=25) if p["level"] == "error"]
            self.assertEqual(p["kind"], "weight")
            self.assertIn("25 mm off centre", p["text"])
            self.assertIn("edge is 20 mm from the centre", p["text"])

    def test_a_fix_says_what_stays_unchecked(self):
        from .check_job import check
        (p,) = [p for p in check(dict(body="panda", brain="watch", task="stack", settings=dict(offset=25))) if p["kind"] == "weight"]
        self.assertIn("15 mm or less", p["fix"])        # 22 mm would be inside the part, but on the stack only 15 mm was weighed: the fix goes on to where nothing is left
        self.assertIn("nothing is left against the job", p["fix"])
        (p,) = [p for p in self.said(height=160, mass=3000, grip=0.2) if p["level"] != "note"]
        self.assertTrue(p["fix"].endswith("Still not checked then: this shape (this part is 160 mm tall and the Franka Panda's fingers are 78 mm long, "
                                          "so it is taken near its top, and that way of holding has not been measured yet)."), p["fix"])
        (q,) = [p for p in self.said(offset=25) if p["kind"] == "weight"]       # in the tray job 19 mm off centre was weighed
        self.assertIn("19 mm", q["fix"])
        self.assertIn("nothing is left against the job", q["fix"])
        (q,) = [p for p in self.said(mass=3000, grip=0.2) if p["kind"] == "squeeze"]
        self.assertIn("nothing is left against the job", q["fix"])


class TestOtherShapes(unittest.TestCase):
    """Parts that are not the job's usual cube, inside what measure_shapes.py measured (measured_shapes.json)."""

    def said(self, body="panda", brain="watch", task="tray", **settings):
        from .check_job import check
        return check(dict(body=body, brain=brain, task=task, settings=dict(dict(shift=0), **settings)))

    def unchecked(self, found):
        return " ".join(p["text"] for p in found if p["kind"] == "unknown")

    def test_what_is_answered_for(self):
        for settings in (dict(shape=1), dict(shape=1, size=30, height=60), dict(depth=100), dict(size=100, depth=40, height=40), dict(depth=10),
                         dict(height=20), dict(height=78), dict(offset=15), dict(depth=100, offset=40)):       # 78 mm: as tall as the Panda's fingers are long
            self.assertEqual(self.said(**settings), [], settings)        # nothing stops it, and nothing is left unchecked
        self.assertEqual(self.said(task="stack", height=60), [])
        self.assertEqual(self.said(task="stack", depth=100), [])
        self.assertEqual(self.said(task="stack", offset=15, mass=1000), [])       # weighed on the stack up to 15 mm off centre and 1000 g

    def test_what_is_still_not_checked(self):
        for task, settings, word in (("stack", dict(shape=1), "rolled off"), ("tray", dict(shape=1, offset=10), "rolls"), ("stack", dict(offset=20), "up to 15 mm off centre"),
                                     ("tray", dict(depth=4), "thinner than 6 mm"), ("stack", dict(depth=110), "up to 100 mm long"), ("tray", dict(height=86, depth=60), "86 mm tall"),
                                     ("tray", dict(size=100, depth=40), "100 mm tall"),       # a height left out follows the width
                                     ("tray", dict(height=8), "8 mm high"), ("tray", dict(size=60, height=20), "this low")):
            found = self.said(task=task, **settings)
            self.assertIn(word, self.unchecked(found), (task, settings))
            self.assertFalse([p for p in found if p["level"] != "note"], (task, settings))

    def test_a_cylinder_has_its_own_table(self):
        from .check_job import MEASURED, SHAPES
        G = 9.81
        cube, cyl = dict(MEASURED["squeeze"]["panda"])[40], dict(SHAPES["round"]["panda"])[40]
        self.assertGreater(cyl, cube)       # measured: the Panda keeps a 40 mm cylinder a little heavier than a 40 mm cube
        between = round((cube + cyl) / 2 * 2 * 0.1 / G * 1000 / 20) * 20 + 140        # grams at friction 0.1, past the cube's doubt and inside the cylinder's
        self.assertEqual([p["level"] for p in self.said(shape=1, mass=4000, grip=0.1) if p["kind"] == "squeeze"], ["error"])
        self.assertEqual([p["level"] for p in self.said(shape=1, mass=300, grip=0.1)], [])
        thin = [p for p in self.said(depth=10, mass=600, grip=0.1) if p["kind"] == "squeeze"]      # 10 mm across: about 300 g at this friction
        self.assertEqual([p["level"] for p in thin], ["error"])
        self.assertEqual(self.said(depth=10, mass=200, grip=0.1), [])
        self.assertTrue(between)

    def test_camera_error_beyond_what_was_tried(self):
        ok = self.said(shape=1, shake=10)
        self.assertEqual(ok, [])
        for settings in (dict(shape=1, blur=12), dict(depth=100, blur=20)):
            found = [p for p in self.said(**settings) if p["level"] != "note"]
            self.assertTrue(found and all(p["level"] == "warning" and p["kind"] == "aim" for p in found), settings)


class TestLateKnocks(unittest.TestCase):
    """A knock at another moment than 0.6 s, from the knocks measured at 0.2 to 6 s (measured_knocks.json)."""

    def said(self, brain="watch", task="tray", body="panda", **settings):
        from .check_job import check
        return check(dict(body=body, brain=brain, task=task, settings=dict(dict(shift=0), **settings)))

    def test_when_it_no_longer_matters(self):
        self.assertEqual(self.said(knock=40, knock_at=3.2), [])                     # the block is in the hand, the brain keeps looking
        self.assertEqual(self.said("routine", knock=60, knock_at=2.5), [])          # in the hand before the knock, measured at 2 and 3 s
        # The drawer stood here too. Its knocks were measured with the springy handle, so this is open again until they are measured with the real one.
        self.assertEqual([(p["level"], p["kind"]) for p in self.said(task="drawer", knock=60, knock_at=4.4)], [("note", "unknown")])

    def test_another_part_is_answered_as_far_as_it_was_knocked(self):
        self.assertEqual(self.said(knock=40, knock_at=3.2, mass=2000), [])           # the same knocks were measured at 300 g, 1 kg and 2 kg
        self.assertEqual(self.said(knock=40, knock_at=3.2, mass=700, grip=0.4), [])  # between the usual block and 1 kg, and down to friction 0.3

    def test_before_the_hand_goes_down_it_is_the_usual_knock(self):
        for at in (0.3, 0.9):
            late, usual = self.said("routine", knock=45, knock_at=at), self.said("routine", knock=45)
            self.assertEqual([(p["level"], p["kind"]) for p in late], [(p["level"], p["kind"]) for p in usual])
            self.assertTrue(any(p["level"] == "error" for p in late))                # the brain that never looks is 45 mm off

    def test_where_nothing_measured_answers(self):
        unchecked = lambda found: [p for p in found if p["kind"] == "unknown" and "knock" in p["text"]]
        self.assertTrue(unchecked(self.said("routine", knock=30, knock_at=1.2)))     # between "20 mm is fine" at 1 s and "all fine" at 1.5 s
        self.assertTrue(unchecked(self.said(knock=40, knock_at=3.2, mass=3000)))     # knocks were measured with blocks up to 2 kg
        self.assertTrue(unchecked(self.said(knock=40, knock_at=3.2, offset=10)))     # and never with the weight off centre
        self.assertTrue(unchecked(self.said(task="stack", knock=20, knock_at=5.5)))  # fine at 5 s, the tower falls at 6 s
        self.assertEqual(self.said("glance", knock=60, knock_at=3.7, shift=-100), [])           # measured at five starts, 100 mm away among them
        self.assertEqual(self.said("glance", knock=60, knock_at=3.7, shift=40), [])
        self.assertTrue(unchecked(self.said("glance", knock=60, knock_at=3.7, shake=11)))       # measured without camera error

    @MEASURED_BUTTON
    def test_a_measured_failure_is_too_close_for_the_brain_that_looks(self):
        found = [p for p in self.said(task="button", knock=60, knock_at=2.5) if p["level"] != "note"]
        self.assertEqual([(p["level"], p["kind"]) for p in found], [("warning", "aim")])
        self.assertIn("2.5 s", found[0]["text"])


class TestAimWhereTheRestIsOpen(unittest.TestCase):
    """A hand that misses the part misses it whatever else is unknown: the aim is judged for shapes nothing was measured
    for and for knocks the tables say nothing about. What stays unknown still gets its note."""

    def said(self, brain="watch", task="tray", body="panda", seed=3, **settings):
        from .check_job import check
        return check(dict(body=body, brain=brain, task=task, seed=seed, settings=dict(dict(shift=0), **settings)))

    def kinds(self, found):
        return {(p["level"], p["kind"]) for p in found}

    def test_a_shape_nothing_was_measured_for(self):
        tall = self.said("routine", height=130, shift=60)                 # 130 mm high: unmeasured; 60 mm from where the routine goes
        self.assertIn(("error", "aim"), self.kinds(tall))
        self.assertIn(("note", "unknown"), self.kinds(self.said(body="iiwa", task="stack", height=130)))       # with nothing against it, it stays unchecked
        self.assertIn(("note", "tall"), self.kinds(self.said(height=130)))        # the Panda's tall parts were run again: the runs answer (test_tall.py)

    def test_a_knock_the_tables_say_nothing_about(self):
        found = self.said("glance", seed=1, knock=5, knock_at=3.2, mass=3000, blur=30)       # a 3 kg part: the knock is unmeasured; the camera is 30 mm off
        self.assertIn(("error", "aim"), self.kinds(found))
        late = self.said("glance", knock=40, knock_at=3.2, mass=3000)               # the one look came before the knock: a miss after it, not before
        self.assertNotIn(("error", "aim"), self.kinds(late))
        self.assertIn(("note", "unknown"), self.kinds(late))

    def test_the_brain_that_never_looks_takes_nothing_from_the_camera(self):
        short = lambda found: [(p["level"], p["kind"]) for p in found]
        with_it = short(self.said("routine", knock=60, knock_at=2.5, blur=20, shake=20))
        self.assertEqual(with_it, short(self.said("routine", knock=60, knock_at=2.5)) + [("note", "unused")])       # and one line says the position error is not used

    def test_the_edge_with_another_friction_or_weight(self):
        # The Gen3 took a 3.26 kg block with friction 1.3 that stood 30 mm off; the sweep at friction 0.8 and 100 g failed from 27.
        heavy = self.said("routine", body="gen3", shift=30, mass=3260, grip=1.3)
        self.assertNotIn("error", {p["level"] for p in heavy})
        self.assertIn(("warning", "aim"), self.kinds(heavy))
        self.assertIn(("error", "aim"), self.kinds(self.said("routine", body="gen3", shift=30)))         # the usual block: as swept
        self.assertIn(("error", "aim"), self.kinds(self.said("routine", body="gen3", shift=40, mass=3260, grip=1.3)))


class TestSeventhSet(unittest.TestCase):
    """The three answers the seventh unseen set showed wrong are "too close to call" now, each for a reason that was measured."""

    def levels(self, body, brain, task, seed, **settings):
        from .check_job import check
        return {p["level"] for p in check(dict(body=body, brain=brain, task=task, seed=seed, settings=settings))}

    def test_a_knock_that_carries_the_hole_past_the_peg(self):
        # 20 mm to one side before the knock, 35 mm to the other after it: the peg dropped in as the hole came by
        self.assertEqual(self.levels("iiwa", "routine", "peg", 854, gap=4, depth=15, shift=-20, knock=55, knock_at=5.1) - {"note"}, {"warning"})
        self.assertIn("error", self.levels("iiwa", "routine", "peg", 854, gap=4, depth=15, shift=20, knock=55, knock_at=5.1))      # 20 mm off before, 75 after: the same side

    @MEASURED_BUTTON
    def test_off_both_ways_at_once_on_the_button(self):
        self.assertEqual(self.levels("panda", "glance", "button", 655, shift=95, knock=40, knock_at=0.8, blur=27), {"warning"})

    def test_a_hole_2_mm_wider_has_no_clean_edge(self):
        self.assertEqual(self.levels("iiwa", "glance", "peg", 308, gap=2, shift=0, blur=20), {"warning"})
        self.assertIn("error", self.levels("iiwa", "glance", "peg", 308, gap=1, shift=0, blur=20))


class TestFixesAPersonWouldUse(unittest.TestCase):
    """A fix is something one would really do: no knock or camera error is added to cancel another fault out, another
    brain comes first, another arm is named only if the check then has nothing left, and two ways are enough."""

    def fixes(self, body="panda", brain="routine", task="tray", **settings):
        from .check_job import check
        return [p["fix"] for p in check(dict(body=body, brain=brain, task=task, settings=settings)) if p["level"] != "note"]

    def test_no_knock_is_added_and_the_brain_comes_first(self):
        fix, = self.fixes(shift=-30)                     # with the drawer, until its handle changed, it was: moved -15 mm; knocked 5 mm; the brain “Script, live tracking”
        self.assertNotIn("knock", fix)
        self.assertTrue(fix.startswith(f"Use {WATCH}, or set 'Moved from its usual spot' to"), fix)

    def test_less_of_a_knock_that_is_there_may_be_offered(self):
        fix, = self.fixes("ur5e", "glance", "tray", knock=40)
        self.assertRegex(fix, "^" + re.escape(f"Use {WATCH}, or bring 'Knocked while the arm is on its way' down to ") + r"\d+ mm or less\.")

    def test_never_more_than_two_ways_and_never_the_brain_that_does_not_look(self):
        for found in (self.fixes(shift=-30), self.fixes("panda", "watch", "tray", mass=3000, grip=0.2), self.fixes("xarm7", "watch", "tray", blur=28),
                      self.fixes("gen3", "routine", "button", spring=2.7, knock=25, shake=7)):
            for fix in found:
                self.assertLessEqual(fix.count(";"), 1, fix)
                self.assertNotIn(run.BRAINS["routine"]["name"], fix)


class TestTheEnginesOwnRefusals(unittest.TestCase):
    """What the engine refuses before the first step is a "will fail" for every robot, with rules of its own or not."""

    def said(self, body, task="tray", **settings):
        from .check_job import check
        return [(p["level"], p["kind"], p["short"]) for p in check(dict(body=body, brain="watch", task=task, settings=settings)) if p["level"] != "note"]

    def test_a_part_that_does_not_fit_the_hand(self):
        # an outside tester's job, 29 December: all 21 runs failed with the engine's sentence, and the check had said nothing
        self.assertEqual(self.said("so100", size=50, depth=50, height=90, mass=1200), [("error", "opening", "Can't start: 50 mm, the hand opens 48 mm.")])
        self.assertEqual(self.said("koch", "stack", size=50)[0][:2], ("error", "opening"))
        self.assertEqual(self.said("talos", size=90, depth=85)[0][2], "Can't start: 85 mm, the hand opens 84 mm.")      # the narrow side counts
        self.assertEqual(self.said("panda", size=81)[0][:2], ("error", "opening"))       # was "barely fits": the engine refuses it
        self.assertNotIn("opening", {kind for _, kind, _ in self.said("so100", size=48)})
        self.assertEqual(self.said("so100", "push", size=100), [])                     # nothing is held in that job

    def test_comparison_label_counts_only_the_brains_the_server_will_run(self):
        from .brains import EVERY, knows
        brains = run.catalog()["brains"]
        for task in ("tray", "drawer", "carry"):
            offered = {k for k, b in brains.items() if b.get("sweep") and (not b["jobs"] or task in b["jobs"])}
            self.assertEqual(offered, {k for k in EVERY if knows(k, task)})
        self.assertFalse(brains["wristcam"]["sweep"])

    def test_a_comparison_over_ranges_starts_at_the_ends(self):
        from . import ranges
        ask = dict(body="panda", brain="watch", task="tray", seed=0, settings=dict(), survive=dict(size=[45, 55], mass=[800, 1200]), compare=True)
        points = [(c["settings"]["size"], c["settings"]["mass"]) for c in ranges.batch(ask, 3, None)]
        self.assertEqual(len(set(points)), 3)
        self.assertTrue(all(size in (45, 55) and mass in (800, 1200) for size, mass in points))
        self.assertEqual({points[0][0], points[1][0]}, {45, 55})       # the second is the corner opposite the first
        self.assertEqual({points[0][1], points[1][1]}, {800, 1200})
        self.assertEqual(len(ranges.batch(dict(ask, compare=False), 3, None)), 3)       # "Run 20 variations" still spreads its runs

    def test_a_range_under_settings_says_where_it_belongs(self):
        found = job.read("body: panda\nbrain: watch\ntask: tray\nsettings:\n  size: 45 to 55 mm\n")
        (p,) = [p for p in found.problems if p.level == "error"]
        self.assertIn("belongs under `survive:`", p.text)
        self.assertIn("`size: 45 to 55 mm` under `survive:`", p.fix)
        self.assertEqual(p.line, 5)


class TestSmallHands(unittest.TestCase):
    """What the small hands hold at weights and frictions together (measured_hands.json): only ever a "will fail"."""

    def said(self, body, **settings):
        from .check_job import check
        return [p for p in check(dict(body=body, brain="watch", task="tray", settings=dict(dict(shift=0), **settings))) if p["kind"] == "squeeze"]

    def test_too_heavy_for_what_it_kept(self):
        for body in ("allegro", "g1"):
            (p,) = self.said(body, mass=900, grip=0.1)
            self.assertEqual(p["level"], "error")
            self.assertIn("900 g", p["text"])
        self.assertEqual(self.said("so100", mass=900, grip=0.1), [])       # it kept 880 g: inside the rule's margin, so nothing is said
        self.assertEqual([p["level"] for p in self.said("so100", mass=1400, grip=0.1)], ["error"])
        self.assertEqual(self.said("allegro", mass=100, grip=0.1), [])     # kept 80 g at 40 mm: 100 g is within the margin
        self.assertEqual(self.said("allegro", mass=900, grip=0.9), [])     # not weighed with more friction than 0.5


class TestSorting(unittest.TestCase):
    """check_job.shows sorts failed runs by words in the run's sentence. If run.py stops saying one of them, this fails
    instead of the scores going quietly wrong."""

    def test_the_run_still_says_the_words(self):
        import inspect
        from .check_job import SAID, shows
        source = inspect.getsource(run)
        for word in SAID.values():
            self.assertIn(word, source)
        from .check_job import LOST
        self.assertIn(f'"{LOST}."', source)       # run.py cuts the full stop off for the events
        from .check_job import OUTSIDE
        from .tasks import _part
        self.assertIn(OUTSIDE, inspect.getsource(_part))
        self.assertTrue(shows("weight", dict(config=dict(task="tray", settings={}), passed=False, checks=[],
                                             why="The weight would sit outside the part. Keep it less than 20 mm from the centre.")))
        failed = lambda why, **more: dict(dict(config=dict(task="tray", settings={}), passed=False, why=why, checks=[]), **more)
        self.assertTrue(shows("squeeze", failed("It lost its grip.")))
        # the failed checks lead when it took hold again, and the warning follows in lower case
        self.assertTrue(shows("squeeze", failed("One check failed: block speed at the end, measured 17 mm/s, needed at most 10 mm/s. Before that, at 2.68 s: it lost its grip.")))
        self.assertTrue(shows("aim", failed("The gripper closed on nothing. The block was 50 mm from where this brain thought it was.")))
        self.assertFalse(shows("squeeze", failed("It lost its grip. The block was 10 mm from where this brain thought it was.")))
        self.assertTrue(shows("aim", failed("It never touched anything.")))

    def test_fields_come_before_words(self):
        """A run says its cause and how far off the brain was; the sentence is then not read."""
        from .check_job import shows
        failed = lambda cause, miss=None, why="", **more: dict(dict(config=dict(task="tray", settings={}), passed=False, why=why, cause=cause, miss_mm=miss, checks=[]), **more)
        self.assertTrue(shows("squeeze", failed("lost_grip", 1.2)))
        self.assertTrue(shows("squeeze", failed("dropped", 0.4)))
        self.assertFalse(shows("squeeze", failed("lost_grip", 12.0)))       # it had the place wrong: that is the aim
        self.assertTrue(shows("aim", failed("lost_grip", 12.0)))
        self.assertTrue(shows("aim", failed("closed_on_nothing")))
        self.assertTrue(shows("aim", failed("never_touched")))
        # it lost it once, took hold again and failed its checks: the engine calls that checks, and the count of drops says the rest
        late = "One check failed: block speed at the end. Before that, at 2.68 s: it lost its grip."
        self.assertTrue(shows("squeeze", failed("checks", 0.5, late, drops=1)))
        self.assertFalse(shows("squeeze", failed("checks", 0.5, late, drops=0)))       # the sentence alone no longer decides
        self.assertTrue(shows("squeeze", failed("checks", 0.5, late, drops=0, events=[[1.9, "Touches it"], [2.68, "It lost its grip"], [3.4, "Touches it"]])))
        self.assertFalse(shows("aim", failed("checks", 0.5, late, events=[[2.68, "It lost its grip"]], checks=[dict(label="Block in the tray", key="off", passed=False)])))
        self.assertFalse(shows("squeeze", failed("closed_on_nothing", 3.0, events=[[2.68, "It lost its grip"], [5.1, "The gripper closed on nothing"]])))
        off = dict(label="Block in the tray", key="off", passed=False)
        self.assertTrue(shows("aim", failed("checks", 0.5, checks=[off])))
        self.assertTrue(shows("weight", failed("not_possible", why="The weight would sit outside the part. Keep it less than 20 mm from the centre.")))
        self.assertFalse(shows("weight", failed("not_possible", why="The part's narrowest side is 95 mm but the fingers open only 80 mm.")))


class TestAWarningDoesNotSoundLikeAFailure(unittest.TestCase):
    """29 December: of 77 reach warnings on 16 robots, each with a real run, 36 runs passed. A warning may not read like "will fail"."""

    def said(self, body, task, **settings):
        from .check_job import check
        return [p for p in check(dict(body=body, brain="watch", task=task, settings=settings)) if p["level"] == "warning" and p["kind"] in ("reach", "way")]

    def test_the_words_of_a_reach_warning(self):
        from .run import NEVER
        for body, task in (("koch", "lever"), ("koch", "mug"), ("so100", "door"), ("so101", "door")):
            for p in self.said(body, task):
                words = p["short"] + " " + p["text"] + " " + (p["fix"] or "")
                self.assertIn("may ", p["short"].lower(), words)
                self.assertNotIn("falls short", words)
                self.assertNotIn("mends", words)
                if p["kind"] == "reach" and "may fall" in p["short"]:     # short of it as standard too: then the robot's own record counts
                    self.assertEqual(p["fix"].startswith("Pick another robot"), task in NEVER.get(body, ()), words)
                    self.assertEqual("from any of 20 starts" in p["text"], task in NEVER.get(body, ()), words)

    def test_no_maybe_beside_a_job_the_robot_is_known_to_do(self):
        """The page said "Hand may fall 53 mm short" under a G1 that had just opened the drawer (29 December)."""
        from .check_job import check
        from .run import NEVER, SOLID
        shorts = lambda body, task, brain="watch", **s: [(p["level"], p["kind"]) for p in check(dict(body=body, brain=brain, task=task, settings=s)) if p["level"] != "note"]
        for body, task in (("g1", "door"), ("xarm7", "peg"), ("rby1", "door"), ("koch", "push")):       # the G1 passes 5 of 20 with the drawer's real handle
            self.assertIn(task, SOLID[body])
            self.assertEqual(shorts(body, task), [], (body, task))
        self.assertIn(("warning", "aim"), shorts("xarm7", "peg", blur=5))           # something else changed: the record says nothing about that
        self.assertIn(("error", "aim"), shorts("xarm7", "peg", "routine", shift=30))      # nor about a brain that never looks
        self.assertIn(("warning", "reach"), shorts("koch", "crank"))                # and this one it can't do
        for body in run.BODIES:
            self.assertFalse(set(NEVER.get(body, ())) & set(SOLID.get(body, ())), body)

    def test_a_job_whose_own_settings_put_the_place_further_off_keeps_its_warning(self):
        """Of 161 jobs with one setting at its end where the record silenced "may fall short", 5 put the hand over 5 mm further
        short than the standard job at the same place; 3 of those runs failed (29 December). The record is about the standard job."""
        from .check_job import check
        from .run import SOLID
        short = lambda body, task, **s: [p["short"] for p in check(dict(body=body, brain="watch", task=task, settings=s)) if p["level"] == "warning" and p["kind"] == "reach"]
        self.assertIn("door", SOLID["so100"])
        self.assertEqual(short("so100", "door"), [])
        self.assertEqual(short("so100", "door", drag=4), [])            # the same shortfall as the standard job: the record covers it
        self.assertEqual(len(short("so100", "door", open=100)), 1)      # the cupboard starts wider open, the knob is further away: failed when run

    def test_where_the_jobs_own_setting_is_to_blame_the_fix_names_it(self):
        """G1, drawer opened by 150 mm: 5 of 5 passed at 120 mm, 0 of 5 at 150, and the page said "No setting is to blame" (29 December).
        The five jobs are the ones of the 161 that kept their warning."""
        from .check_job import check
        fix = lambda body, task, **s: [p for p in check(dict(body=body, brain="watch", task=task, settings=s)) if p["level"] == "warning" and p["kind"] == "reach"][0]
        # The Koch's lever at a swing of 16 degrees stood here too. It was a warning that never came true: 20 of 20 at 16 degrees,
        # before and after the Koch's pull was lowered by 10 mm, after which the sums no longer come up short (29 December).
        for body, task, s, label in (("koch", "sort", dict(height=160), "Height"),
                                     ("so100", "door", dict(open=100), "Starts open by")):
            p = fix(body, task, **s)
            self.assertTrue(p["fix"].startswith(f"Put '{label}' back"), p["fix"])
            self.assertNotIn("No setting is to blame", p["fix"])
        self.assertEqual(fix("so100", "door", open=100)["changes"], [dict(settings=dict(open=45))])       # the page makes a button of it
        # The G1 was the first case. In its pose of 29 December it reaches the drawer at 145 mm (5 of 5), so nothing falls short there any more.
        self.assertEqual([p for p in check(dict(body="g1", brain="watch", task="drawer", settings=dict(open=145))) if p["kind"] == "reach"], [])
        self.assertTrue(fix("koch", "sort", height=160)["fix"].startswith("Put 'Height' back to its usual value."))        # 0 stands for "as wide as it is"

    def test_what_the_hand_takes_can_stand_somewhere_else(self):
        """The setting `taken` came on 30 December 2026, and the check said nothing about a script that never looks and a block 50 mm
        away. And it called the battery "out of reach by 43 mm" with the cell moved 7 mm, on runs that passed."""
        from .check_job import MOVED_PART, check
        from .run import SOLID
        said = lambda body, task, brain="watch", **s: [(p["level"], p["kind"]) for p in check(dict(body=body, brain=brain, task=task, seed=0, settings=dict(dict(shift=0), **s)))]
        for body, task in (("ur5e", "stack"), ("ur5e", "peg"), ("panda", "mug"), ("panda", "plug")):
            self.assertEqual([said(body, task, "routine", taken=x)[:1] for x in (50, -20)], [[("error", "blind")], [("warning", "blind")]], (body, task))
            self.assertNotIn("blind", {k for _, k in said(body, task, "routine") + said(body, task, "glance", taken=50) + said(body, task, taken=50)})
        self.assertIn(("warning", "edge"), said("so100", "stack", taken=-100))        # to the right it misses, 4 of 4
        self.assertNotIn(("warning", "edge"), said("so100", "stack", taken=60) + said("so100", "stack", taken=100))
        for taken in (-60, -7, 60):
            self.assertNotIn("reach", {k for _, k in said("panda", "battery", taken=taken)})
        short = check(dict(body="panda", brain="watch", task="cups", settings=dict(taken=60)))[0]["short"]
        self.assertFalse(short.startswith("Not checked"), short)      # this pair was counted with it moved
        self.assertFalse(check(dict(body="panda", brain="watch", task="mug", settings=dict(taken=60)))[0]["short"].startswith("Not checked"))      # the real mug, counted on 31 December
        self.assertIn(("warning", "edge"), said("koch", "mug", taken=-60))
        self.assertNotIn(("warning", "edge"), said("koch", "mug", taken=60))
        self.assertIn("In a second count, in MuJoCo 4.2.0, that was moved too, 20 to 100 mm: 20 of 20 passed.", " ".join(p["text"] for p in check(dict(body="ur5e", brain="watch", task="mug", seed=1, settings={}))))
        for task, robots in MOVED_PART["passed"].items():
            self.assertEqual([b for b in robots if task not in SOLID.get(b, ())], [], task)

    def test_a_robot_that_starts_inside_the_job_is_said_and_no_record_is_quoted(self):
        """A block 200 mm tall reaches TALOS's waiting hand. (30 December 2026. An engine that starts such a hand higher is asked
        here to start it where it used to, so that there is something to see.)"""
        from unittest import mock
        from . import bodies, run as engine_run, touching
        from .check_job import PASSED, check
        from .run import clean
        starts = lambda found: [p for p in found if p["kind"] == "start"]
        touching._touching.cache_clear()
        self.addCleanup(touching._touching.cache_clear)
        with mock.patch.object(engine_run, "standing_clear", bodies.Arm):
            tall = self.asked("talos", "stack", size=60, height=200, shift=-75)
            said, = starts(tall)
            self.assertEqual(said["level"], "warning")
            self.assertRegex(said["short"], r"^Starts touching: the hand is \d+(\.\d)? mm inside the orange block\.$")
            self.assertIn("then it starts clear", said["fix"])
            self.assertFalse([p for p in tall if p["short"].startswith(PASSED)])
            ranged = check(dict(body="talos", brain="watch", task="stack", settings=dict(size=60, shift=-75)), survive=dict(height=[60, 200]))
            self.assertIn("with height 200 mm", starts(ranged)[0]["text"])
        self.assertFalse(starts(self.asked("panda", "mug") + self.asked("ur5e", "tray")))
        self.assertIsNone(touching.touching(clean(dict(body="panda", brain="watch", task="tray"))))

    def asked(self, body, task="bolt", **s):
        from .check_job import check
        return check(dict(body=body, brain="watch", task=task, seed=1, settings=s))

    def test_two_wrong_forecasts_are_gone(self):
        """The independent count, 30 December 2026: the SO-ARM100 was said to fail the cups and passed, and blocks said to miss the
        tray came down on its wall and slid in."""
        from .check_job import check
        said = check(dict(body="so100", brain="watch", task="cups", seed=646876, settings=dict(shift=-34.2)))
        self.assertEqual([(p["level"], p["short"]) for p in said], [("note", "Past runs in MuJoCo 4.2.0 · 5 of 20 passed with the usual settings.")])
        said = check(dict(body="xarm7", brain="glance", task="tray", seed=453175, settings=dict(shift=48.6, shake=30)))      # was "Hand lands 64 mm off; at most 61 mm."
        self.assertEqual([(p["level"], p["short"]) for p in said], [("note", "Not checked: these settings.")])
        said = check(dict(body="panda", brain="glance", task="tray", seed=1, settings=dict(shift=0, shake=30)))      # it misses the block already: nothing about the wall beside it
        self.assertEqual([(p["level"], p["short"]) for p in said], [("error", "Hand lands 48 mm off; at most 20 mm.")])

    def test_the_short_line_and_the_text_name_the_same_grip(self):
        """58 mm and 1.5 kg on the Panda: "has 44 N" in the short line, "about 43 N" in the text (30 December 2026)."""
        from .check_job import check
        for body, has, lacks in (("panda", "43", "31 N short."), ("xarm7", "23 to 28", "at least 46 N short.")):      # one figure where the blocks beside it agree, else the range
            (p,) = [p for p in check(dict(body=body, brain="watch", task="tray", settings=dict(mass=1500, size=58, grip=0.1))) if p["kind"] == "squeeze"]
            self.assertEqual(p["short"], f"Grip too weak: needs 74 N, has {has} N.")
            self.assertIn(f" {has.replace(' to ', ' and ')} N on something 58 mm wide", p["text"])
            self.assertTrue(p["text"].endswith(lacks), p["text"])

    def test_heavier_than_the_maker_allows_is_said_with_its_source(self):
        """A visitor stacked 998 g with an SO-101, and nothing warned (30 December 2026). Simulated motors pull at their peak for ever."""
        from .check_job import LIFTS, PAYLOADS, check
        from .run import BODIES
        said = lambda body, task, **s: [(p["level"], p["short"], p["fix"]) for p in check(dict(body=body, brain="watch", task=task, seed=1, settings=s)) if p["kind"] == "payload"]
        self.assertEqual(said("panda", "tray", mass=2500), [("warning", "Franka allows at most 2.27 kg in this hand; this is 2.5 kg.", "Make it 2.27 kg or less.")])       # 3 kg, and the hand counts
        self.assertEqual(said("panda", "tray", mass=2200), [])
        self.assertEqual(said("so101", "stack", mass=998), [("warning", "Probably too heavy for the real arm: this is 998 g, about 620 g by its motors.", "Make it 620 g or less.")])
        self.assertEqual(said("rby1", "carry", mass=1800), [])       # two arms share it
        self.assertFalse(set(BODIES) - set(PAYLOADS["arms"]) - set(PAYLOADS["small"]))
        for body in ("panda", "ur5e", "so101", "koch"):
            for task in ("tray", "stack"):
                self.assertEqual(said(body, task), [], (body, task))       # nothing about the job as it comes

    def test_a_harder_case_names_its_own_count(self):
        """The menu's harder cases, each run from five starts on 30 December 2026. The count is said for the case as it comes, and for nothing beside it."""
        from . import check_job
        from .run import TASKS
        name, own = TASKS["lever"].PRESETS[0]
        short = lambda body, brain="watch", **s: [p["short"] for p in check_job.check(dict(body=body, brain=brain, task="lever", seed=1, settings=dict(own, **s))) if p["kind"] == "unknown"]
        with patch.object(check_job, "NAMED", dict(mujoco="4.2.0", of=5, cases={"lever": {name: {"xarm7": 3}}})):
            self.assertEqual(short("xarm7"), ["Past runs in MuJoCo 4.2.0 · 3 of 5 passed in this case."])
            self.assertEqual(short("xarm7", shift=25), short("xarm7"))      # the five starts moved it about
            for other in (short("ur5e"), short("xarm7", "glance"), short("xarm7", blur=5)):
                self.assertNotIn("in this case", " ".join(other))

    def test_what_is_said_when_the_record_overrules_the_sums(self):
        """TALOS, drawer, 142 mm short by the sums: the page said "Checked: the hand gets to every place", and the run failed (29 December).
        Then it said "By the sums the hand stops 34 mm short, but it does in the standard job too ...", which nobody could use.
        Now the note says what the record says, or that these settings were not checked."""
        from .check_job import PASSED, check
        notes = lambda body, task, brain="watch", **s: [p["short"] for p in check(dict(body=body, brain=brain, task=task, seed=1, settings=s)) if p["level"] == "note" and p["kind"] == "unknown"]
        # (With the drawer's real handle TALOS passes none, since 1 January 2027. The RB-Y1 stands in for it here.)
        said = check(dict(body="rby1", brain="watch", task="drawer", seed=1, settings=dict(load=3200, drag=20, open=110)))
        self.assertFalse([p for p in said if p["kind"] == "reach"])
        self.assertEqual(notes("rby1", "drawer", load=3200, drag=20, open=110), ["Not checked: these settings. No grip check for this robot yet."])
        from .check_job import COUNTED, COUNTED_ON, SOME
        on = lambda body, task: next((v for v, pairs in COUNTED_ON.items() if task in pairs.get(body, ())), COUNTED)       # the version the list itself names for this pair
        threshold = lambda body, task: f"Past runs in MuJoCo {on(body, task)} · at least 19 of 20 passed with the usual settings."
        self.assertEqual(notes("rby1", "drawer"), [threshold("rby1", "drawer") + " No grip check for this robot yet."])
        self.assertEqual(notes("rby1", "drawer", shift=20), [threshold("rby1", "drawer") + " No grip check for this robot yet."])       # the record's starts were moved about too
        for body in ("talos", "rby1"):
            self.assertEqual(notes(body, "tray"), [f"Past runs in MuJoCo {on(body, 'tray')} · 20 of 20 passed with the usual settings. No grip check for this robot yet."])
            self.assertFalse(any(n.startswith(PASSED) for n in notes(body, "tray", mass=300)))
        self.assertEqual(notes("panda", "tray", "remote"), ["Jig checks the grip. It can't predict this brain's aim."])
        from .sims import SIMS
        for sim in set(SIMS) & {"bullet", "drake"}:       # only what is installed here: the others are refused with a sentence of their own
            self.assertEqual([p["short"] for p in check(dict(body="ur5e", brain="watch", task="cups", settings={}, sim=sim)) if p["short"].startswith(PASSED)],
                             [threshold("ur5e", "cups") + " No grip check for this job yet."])       # in PyBullet it is 3 of 20
        text = lambda body, task: " ".join(p["text"] for p in check(dict(body=body, brain="watch", task=task, seed=1, settings={})) if p["kind"] == "unknown")
        self.assertIn("The thing it takes stood in the same spot every time.", text("ur5e", "cups"))      # its starts move the blue cup, never the one it takes
        self.assertIn("In a second count, in MuJoCo 4.2.0, that was moved too, 20 to 100 mm: 20 of 20 passed.", text("ur5e", "cups"))      # counted on this robot
        self.assertIn("It misses from about 85 mm to the right.", text("so100", "stack"))
        self.assertNotIn("second count", text("panda", "push"))      # not counted there
        self.assertIn("The thing it pushes stood in the same spot every time.", text("panda", "push"))
        self.assertIn("The mug moves from start to start. The knife and the fork lie only a few mm off their spots.", text("panda", "table"))
        self.assertNotIn("same spot", text("rby1", "drawer"))      # there the starts move the drawer itself
        self.assertEqual(notes("rby1", "drawer", "routine"), ["Not checked yet for this robot and job."])       # the record was made with another brain
        self.assertRegex(notes("talos", "knob")[0], r"^Past runs in MuJoCo 4\.2\.0 · (at least 19|\d+) of 20 passed with the usual settings\.")       # said "Not checked yet" until its count was in
        from .check_job import NEVER_PASSED
        from .run import NEVER
        self.assertIn("cups", NEVER["leap"])       # the LEAP hand with the cups: Jig's own record says that pair never passed
        self.assertEqual(notes("leap", "cups"), [NEVER_PASSED + " Counted on MuJoCo 4.2.0."])
        self.assertEqual(notes("leap", "cups", "routine"), [NEVER_PASSED + " Counted on MuJoCo 4.2.0."])
        self.assertEqual(notes("leap", "mug"), ["Past runs in MuJoCo 4.2.0 · 0 of 20 passed with the usual settings."])       # the real mug was counted with one script
        never = lambda **s: [(p["level"], p["kind"], p["fix"]) for p in check(dict(body="leap", brain="watch", task="cups", settings=s)) if p["level"] == "error"]      # the real mug has one weight, a cup can be made heavier
        self.assertEqual(never(mass=200), [("error", "never", "Pick another robot. With the usual settings the KUKA iiwa 14 passes this job.")])
        self.assertEqual(never(), [])
        # Counted again on the newer MuJoCo: each pair names the version of its own record.
        self.assertTrue(notes("so101", "jar")[0].startswith("Past runs in MuJoCo 4.2.0 · at least 19 of 20 passed with the usual settings."), notes("so101", "jar"))
        self.assertTrue(notes("so100", "jar")[0].startswith("Past runs in MuJoCo 4.2.0 · at least 19 of 20 passed"), notes("so100", "jar"))      # its own table is older than the way it opens the jar now
        self.assertEqual([(p["level"], p["short"]) for p in check(dict(body="so100", brain="watch", task="jar", seed=1, settings=dict(tight=1.0)))],
                         [("note", "Not checked: these settings. No grip check for this robot yet.")])
        for body, task, count in (("so101", "mug", 14),):       # on neither list: the count itself, and no guess about the reach beside it
            said = check(dict(body=body, brain="watch", task=task, seed=1, settings={}))
            self.assertEqual([p["short"] for p in said], [f"Past runs in MuJoCo 4.2.0 · {count} of 20 passed with the usual settings."])
            self.assertEqual(notes(body, task, "routine"), ["Not checked yet for this robot and job."])       # counted with the other script
        from .check_job import COUNTED_ON, MOVED_PART, SOME
        for task, row in MOVED_PART["misses"].items():
            self.assertLessEqual(set(row), set(MOVED_PART["passed"][task]), f"{task}: where it misses is said only of a robot whose second count stands")
        from .run import NEVER, SOLID
        named = {(b, t) for pairs in COUNTED_ON.values() for b, jobs in pairs.items() for t in jobs}
        self.assertFalse([(b, t) for rows in (SOLID, NEVER) for b, jobs in rows.items() for t in jobs if (b, t) not in named])      # every record names its MuJoCo, since 31 December 2026
        for version, pairs in COUNTED_ON.items():
            for body, jobs in pairs.items():
                self.assertLessEqual(set(jobs), set(SOLID.get(body, [])) | set(NEVER.get(body, [])), f"{body} on {version} has no record to name")
        self.assertFalse([k for k in SOME if k[1] in SOLID.get(k[0], []) or k[1] in NEVER.get(k[0], [])])       # a pair has one record
        for body, task in (("talos", "drawer"), ("rby1", "drawer"), ("talos", "knob"), ("koch", "button")):
            for p in check(dict(body=body, brain="watch", task=task, settings={})):
                self.assertNotIn("every place", p["short"] + p["text"])
                self.assertNotIn("By the sums", p["short"] + p["text"])

    def test_a_late_knock_may_come_after_the_run(self):
        from .check_job import check
        warn = lambda at: next(p for p in check(dict(body="koch", brain="routine", task="switch", settings=dict(shift=0, knock=40, knock_at=at))) if p["kind"] == "blind")
        self.assertIn("may still pass", warn(6)["text"])
        self.assertNotIn("may still pass", warn(0.6)["text"])

    def test_a_box_that_does_not_fit_as_it_lies_is_laid_on_another_face_first(self):
        """A visitor's block of 50 by 50 by 40 mm on the SO-101 (29 December): the check offered another robot, and laying it on
        its side was what helped. Run on ten robot and job pairs, the block on the offered face passed every time."""
        from .check_job import check
        fix = lambda body, task="tray", **s: next(p for p in check(dict(body=body, brain="watch", task=task, seed=1, settings=s)) if p["kind"] == "opening")
        p = fix("so101", size=50, depth=50, height=40)
        self.assertEqual(p["fix"], "Lay it on another face, so that it is 50 mm wide, 40 mm deep and 50 mm high. The rest of the job is not checked. Or use another arm: the Franka Panda or the UR5e.")
        self.assertEqual(p["changes"], [dict(settings=dict(size=50, depth=40, height=50)), dict(body="panda")])      # the page's button takes the first
        self.assertTrue(fix("koch", "stack", size=50, height=30)["fix"].startswith("Lay it on another face, so that it is 50 mm wide, 30 mm deep and 50 mm high."))
        # no other face helps a cube, a part too big every way round, or a cylinder
        for body, s in (("so100", dict(size=50)), ("so100", dict(size=50, depth=60, height=55)), ("so100", dict(size=60, shape=1, height=30))):
            self.assertNotIn("another face", fix(body, **s)["fix"], (body, s))

    def test_a_fix_never_sets_a_height_of_nothing(self):
        from .check_job import check
        (p,) = [p for p in check(dict(body="panda", brain="watch", task="sort", settings=dict(height=120))) if p["kind"] == "tall"]
        self.assertEqual(p["fix"], "Put 'Height' back to its usual value, as wide as the part is. Then nothing is left against the job.")      # was "Set 'Height' to 0 mm."

    @MEASURED_BUTTON
    def test_a_brain_that_does_not_look_on_a_robot_without_tables(self):
        """The Koch with the blind script and the button 25 to 60 mm away got "Checked: the hand gets to every place" and missed (29 December)."""
        from .check_job import check
        said = lambda brain, **s: [(p["level"], p["kind"], p["fix"]) for p in check(dict(body="koch", brain=brain, task="button", settings=s)) if p["level"] != "note"]
        (level, kind, fix), = said("routine", shift=40)
        self.assertEqual((level, kind), ("warning", "blind"))
        self.assertEqual(fix, f"Use {WATCH}. Then nothing is left against the job.")       # with that brain the Koch passes the button 19 or 20 times of 20: the record counts
        self.assertEqual([x[:2] for x in said("glance", shift=0, knock=30)], [("warning", "blind")])
        self.assertEqual(said("glance", shift=40), [])        # it looks once, and finds the button where it stands
        self.assertEqual(said("watch", shift=40, knock=30), [])
        self.assertEqual(said("routine", shift=0), [])
        # with a table from single settings the same cause has a number, and the page shows it too (kind "blind")
        table = lambda brain, **s: [(p["level"], p["kind"], p["short"]) for p in check(dict(body="so100", brain=brain, task="button", settings=s)) if p["level"] != "note" and p["kind"] != "setting"]       # setting: that old table never saw this button's 1.5 mm
        self.assertEqual(table("routine", shift=40), [("warning", "blind", "Hand lands about 40 mm off; at most 35 mm.")])
        self.assertEqual([x[:2] for x in table("routine", shift=60)], [("error", "aim")])
        self.assertNotIn("blind", [x[1] for x in table("watch", shift=0, blur=30)])        # a camera error is not a brain that does not look

    def test_how_far_and_how_hard_the_real_button_is_pressed(self):
        """2,520 runs on 20 robots stand behind it."""
        from .check_job import PRESSED, check
        full = lambda body, brain="watch", **s: check(dict(body=body, brain=brain, task="button", settings=s))
        said = lambda *a, **s: [(p["level"], p["kind"], p["short"]) for p in full(*a, **s)]
        self.assertEqual(len(PRESSED["arms"]), 20)
        self.assertEqual(said("talos", travel=2.2), [("error", "press", "Presses with 35 to 40 N; the job allows 25.")])
        self.assertEqual(said("talos", "glance", travel=2.2, most=38), [("warning", "press", "May press with 35 to 40 N; the job allows 38.")])
        self.assertEqual(full("talos", travel=2.2)[0]["fix"], "Set 'Most force allowed' to 46 N or more, or use another arm: the UR5e or the xArm 7. Then nothing is left against the job.")
        self.assertEqual(said("gen3", spring=1, travel=1), [("note", "unknown", "Past runs with settings like these: goes in 1.5 mm, presses with up to 2 N.")])
        self.assertEqual(said("aloha", spring=1.2), [("warning", "press", "Goes in 1.5 mm, just what the job asks for.")])
        self.assertEqual(said("leap", travel=0.4), [("error", "press", "Never pressed it in 126 runs.")])
        # not where those runs don't speak: further aside, a camera error, a knock, the script that never looks
        for other in (dict(shift=80), dict(blur=5), dict(shake=5), dict(knock=20)):
            self.assertEqual(said("talos", travel=2.2, **other), [("note", "unknown", "Not checked: these settings.")], other)
        self.assertFalse(any(x[1] == "press" for x in said("talos", "routine", travel=2.2)))

    def test_the_button_is_still_pressed_as_it_was_when_that_was_measured(self):
        """Two of those runs again. If this fails, the press has changed, and measured_press.json has to be measured again."""
        from .check_job import PRESSED
        from .run import run
        for body, spring, travel in (("ur5e", 3, 2.2), ("talos", 1, 1.5)):
            got = {c["key"]: c["got"] for c in run(dict(body=body, brain="watch", task="button", seed=0, settings=dict(spring=spring, travel=travel, most=60, shift=0)), record=False)["checks"]}
            at = PRESSED["springs"].index(spring), PRESSED["aims"].index(min(travel + 0.75, 2.7)), 1
            for key in ("depth", "force"):
                self.assertAlmostEqual(got[key], PRESSED["arms"][body][key][at[0]][at[1]][at[2]], delta=0.1 if key == "depth" else 0.5, msg=(body, key))

    @MEASURED_BUTTON
    def test_the_short_line_of_an_aim_message_says_what_is_off(self):
        from .check_job import check
        (p,) = [p for p in check(dict(body="ur5e", brain="routine", task="button", settings=dict(shift=60))) if p["level"] == "error"]
        self.assertEqual(p["short"], "Hand lands 60 mm off; at most 28 mm.")       # was "60 mm off, 28 mm forgiven."
        self.assertLess(len(p["short"].split()), 10)
        self.assertNotIn("Any one of these", p["fix"])

    def test_what_came_out_of_the_trial_runs_is_said(self):
        """The line said "From about 50 trial runs" and not what came out (1 January 2027). It was 17 to 46 runs, and some of them failed, so "nothing against it" would not be true either."""
        from .check_job import ANY, _tried, check
        from .run import TASKS
        said = lambda brain="watch", **s: [(p["level"], p["short"]) for p in check(dict(body="so100", brain=brain, task="switch", settings=s))]
        marks = ANY["switch"]["so100"]["settings"]["spring"]
        passed = [v for v, ok in marks if ok and v != next(f[2] for f in TASKS["switch"].FIELDS if f[0] == "spring")]
        self.assertEqual(said(spring=passed[0]), [("note", "Passed with this value when it was tried, in one run.")])
        self.assertEqual(said(spring=1.0), [("note", "Passed with the values tried on both sides of this one, one run each.")])
        failed, runs = next(v for v, ok in marks if not ok), _tried(ANY["switch"]["so100"])
        self.assertEqual(said(spring=failed, shift=0)[0][0], "error")
        self.assertIn(("note", f"From {runs} trial runs, one setting changed at a time."), said(spring=failed, shift=0))       # they do settle it: it fails
        # How far off the hand may be was tried with the thing moved sideways, and steadily. The sentence is for exactly that.
        import numpy as np
        across = lambda seed, blur: abs(blur * np.cos(np.random.default_rng(seed).uniform(0, 2 * np.pi)))
        sideways, forwards = (next(n for n in range(500) if test(across(n, 2))) for test in (lambda x: x < 0.3, lambda x: x > 1.8))
        ask = lambda seed, **s: [(p["level"], p["short"]) for p in check(dict(body="so100", brain="watch", task="switch", seed=seed, settings=s))]
        plain = [("note", f"From {runs} trial runs, one setting changed at a time.")]
        self.assertEqual(ask(sideways, blur=2), [("note", "Passed with the hand this far off in the trial runs, one run each.")])
        self.assertEqual(ask(forwards, blur=2), plain)       # towards or away from the robot: never run
        self.assertEqual(ask(sideways, blur=2, shake=1), plain)       # jumping: never run
        for other in (said("camera", spring=1.0), said(blur=25)):       # nobody knows where this script aims; too close to call
            self.assertIn(("note", f"{runs} trial runs don't settle this one."), other)
        self.assertIn(f"{_tried(ANY['switch']['so100'])} runs that changed one setting at a time", check(dict(body="so100", brain="watch", task="switch", settings=dict(spring=1.0)))[-1]["text"])

    def test_a_count_of_one_choice_is_said_for_that_choice_only(self):
        """xArm 7, the table, the script with a camera and varied light: 24 of 48 (1 January 2027). With the usual light it is 20 of 20, and no other arm was counted."""
        from .check_job import check
        said = lambda body="xarm7", brain="camera", sim="mujoco", **s: [p["short"] for p in check(dict(body=body, brain=brain, task="table", settings=dict(dict(look=1, shift=0), **s), sim=sim))]
        self.assertIn("Past runs in MuJoCo 4.2.0 · 24 of 48 passed with light, colours and cameras varied.", said())
        self.assertIn("Past runs in MuJoCo 4.2.0 · 24 of 48 passed with light, colours and cameras varied.", said(shift=-90))
        for other in (said(shift=100), said(shift=-95), said(look=0), said(grip=0.3), said(knock=20), said("panda"), said(brain="watch")):
            self.assertFalse(any("of 48" in x for x in other), other)

    def test_the_drawers_own_limit_is_said_for_every_robot(self):
        """G1 asked for 150 mm: 5 of 5 failed while the page hid "Runners stop at 150 mm" (29 December). Not a guess about the robot."""
        from .check_job import check
        said = lambda body, **s: [(p["level"], p["kind"], p["short"]) for p in check(dict(body=body, brain="watch", task="drawer", settings=s)) if p["level"] != "note"]
        for body in ("g1", "koch", "panda"):
            self.assertIn(("warning", "runners", "Drawer opens 150 mm at most; the job asks for 150."), said(body, open=150), body)
            self.assertIn(("error", "runners", "Drawer opens 150 mm at most; the job asks for 160."), said(body, open=160), body)
            self.assertNotIn("runners", [kind for _, kind, _ in said(body, open=140)], body)

    def test_a_step_without_a_tolerance_is_not_missed_by_a_hair(self):
        # carrying with both hands holds its place for the whole step (tol=0): 0.1 mm off was "Hand ends 0 mm from where the job sends it"
        from . import check_job, job as jobfile
        from .run import fields
        for body in ("g1", "rby1"):
            job = jobfile.read(jobfile.write(dict(body=body, brain="watch", task="carry", settings={})))
            steps = check_job.walk(job, {f[0]: f[2] for f in fields("carry")})
            self.assertTrue(all(miss == 0 or miss >= 3 for _, miss, _ in steps), steps)


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
