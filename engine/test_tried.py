"""A short line that says "Failed at ..." or "Passed at ..." names a value that was run, and how that run ended (check_job.general)."""
import re
import unittest

from .check_job import ANY, CHANGED, STALE, beliefs, fields, general
from . import job as jobfile
from .run import TASKS, clean

NUMBER = r"(-?\d+(?:\.\d+)?)"
PASSED = re.compile(rf"[Pp]assed (?:at|with the [\w ]+?) {NUMBER}(?: and(?: at)? {NUMBER})?")
FAILED = re.compile(rf"[Ff]ailed (?:at |with the [\w ]+? |){NUMBER}(?: and(?: at)? {NUMBER})?")


def answers(task, body, row):
    """(the runs, the short line) for every tried value and the ones halfway between two of them. The page refuses some of those settings: they are left out."""
    for key, marks in [*row["settings"].items(), ("shift", row["place"])]:
        at = [m[0] for m in marks]
        for value in at + [(a + b) / 2 for a, b in zip(at, at[1:])]:
            try:
                job = jobfile.read(jobfile.write(clean(dict(body=body, task=task, brain="watch", seed=0, settings={key: value})), seeds=1))
            except ValueError:
                continue
            general(job, dict(job.settings), row)
            for p in job.problems:
                if p.kind in ("setting", "place") and re.match("Failed|Passed", p.short or ""):
                    yield (row["settings"][key] if p.kind == "setting" else row["place"]), p.short


class Tried(unittest.TestCase):
    def test_only_values_that_were_run_are_named(self):
        """On 1 January 2027 it said "Failed at 1000 g when tried" where 680 and 1340 g were run."""
        seen = 0
        for task, bodies in ANY.items():
            for body, row in bodies.items():
                if task in CHANGED or body in STALE.get(task, ()):      # the check doesn't read these rows any more
                    continue
                for marks, short in answers(task, body, row):
                    ended = {(f"{x:g}", bool(ok)) for x, ok, *_ in marks}
                    said = [(x, True) for pair in PASSED.findall(short) for x in pair if x] + [(x, False) for pair in FAILED.findall(short) for x in pair if x]
                    self.assertTrue(said, short)
                    self.assertLessEqual({(f"{float(x):g}", ok) for x, ok in said}, ended, (task, body, short))
                    seen += 1
        self.assertGreater(seen, 0)

    def test_the_side_is_said_where_the_other_one_passed(self):
        """The SO-ARM100 fails the peg 60 and 100 mm to one side and passes it on the other. "60 mm from its usual spot" sounded like both."""
        said = {short for _, short in answers("peg", "so100", ANY["peg"]["so100"])}
        self.assertIn("Failed with the hole 60 mm from its usual spot, passed at -60 mm.", said)
        self.assertIn("Failed with the hole 60 and 100 mm from its usual spot, passed at -60 and -100 mm.", said)
        self.assertIn("Passed with the hole at its usual spot, failed 60 mm from it.", said)
        said = {short for _, short in answers("tray", "so100", ANY["tray"]["so100"])}
        self.assertIn("Passed with the block -60 mm from its usual spot, failed at -100 mm.", said)

    def test_every_sentence_is_true_of_the_runs_that_were_made(self):
        """ "From 45 trial runs, one setting changed at a time." said nothing of what came out. The runs: no knock, no jumping error, the hand off to the side only."""
        seen = set()
        for task, bodies in ANY.items():
            for body, row in bodies.items():
                if task in CHANGED or body in STALE.get(task, ()) or not row["base"]:
                    continue
                spots = {x: bool(ok) for x, ok in row["place"]}
                for brain in ("watch", "glance", "routine"):
                    for s in ({}, dict(shift=0), dict(shift=-80), dict(shift=5), dict(blur=3), dict(blur=8), dict(shake=2), dict(knock=8), dict(look=1)):
                        for seed in range(4):
                            job = jobfile.read(jobfile.write(clean(dict(body=body, task=task, brain=brain, seed=seed, settings=s)), seeds=1))
                            now = dict(job.settings)
                            general(job, now, row)
                            short, levels = job.problems[-1].short, {p.level for p in job.problems}
                            (x, y), jumps = beliefs(job, now)[0][TASKS[task].MOVES][:2], beliefs(job, now)[1]
                            away, what = now["shift"] + now["knock"], (task, body, brain, s, seed, short)
                            if levels != {"note"}:
                                self.assertRegex(short, r"^(From )?\d+ trial runs", what)
                            elif now["knock"]:
                                self.assertEqual(short, "Never tried with a knock.", what)
                            elif jumps:
                                self.assertEqual(short, "Never tried with an error that jumps.", what)
                            elif abs(x) > 0.5:
                                self.assertEqual(short, "Never tried with the hand off in this direction.", what)
                            elif abs(y) > 0.5:
                                self.assertEqual(short, "Passed with the hand this far off in the trial runs, one run each.", what)
                                self.assertTrue(row["moved"][0] <= y <= row["moved"][1], what)
                            elif away in spots:
                                self.assertRegex(short, "^Passed with the .+ in this spot when it was tried, in one run", what)
                                self.assertTrue(spots[away], what)
                            else:
                                self.assertRegex(short, "^Passed with the .+ on both sides of this spot, one run each", what)
                                self.assertTrue(spots[max(a for a in spots if a < away)] and spots[min(a for a in spots if a > away)], what)
                            seen.add(short.replace(f"the {TASKS[task].THING} ", "it ") if levels == {"note"} else "")
        self.assertEqual(len(seen), 7, seen)

    def test_the_setting_is_named_once_more_than_one_differs(self):
        """ "Never tried beyond 200 g." doesn't say which setting it means when two were changed."""
        named = 0
        for task, bodies in ANY.items():
            for body, row in bodies.items():
                if task in CHANGED or body in STALE.get(task, ()) or not row["base"]:
                    continue
                known = {f[0]: f for f in fields(task)}
                for key, marks in row["settings"].items():
                    _, label, default, low, high, step, _ = known[key]
                    ends = [v for v in (low, high) if abs(v - default) >= step / 2]
                    for value in ends:
                        alone, both = (self.shorts(task, body, row, **{key: value}, **more) for more in ({}, {"blur": 5}))
                        for short in alone:
                            self.assertRegex(short, "^(Never tried beyond|Failed at|Passed at) ")
                        self.assertEqual(both, [f"{label}: {x[0].lower()}{x[1:]}" for x in alone])
                        named += len(both)
        self.assertGreater(named, 0)

    def shorts(self, task, body, row, **settings):
        try:
            job = jobfile.read(jobfile.write(clean(dict(body=body, task=task, brain="watch", seed=0, settings=settings)), seeds=1))
        except ValueError:      # the page refuses this setting
            return []
        general(job, dict(job.settings), row)
        return [p.short for p in job.problems if p.kind == "setting" and not p.short.startswith("Settings tried one at a time")]


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
