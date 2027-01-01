"""A short line that says "Failed at ..." or "Passed at ..." names a value that was run, and how that run ended (check_job.general)."""
import re
import unittest

from .check_job import ANY, CHANGED, STALE, general
from . import job as jobfile
from .run import clean

NUMBER = r"(\d+(?:\.\d+)?)"
PASSED = re.compile(rf"[Pp]assed (?:at|with the [\w ]+?) {NUMBER}")
FAILED = re.compile(rf"[Ff]ailed (?:at|with the [\w ]+?) {NUMBER}(?: and(?: at)? {NUMBER})?")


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
                    ended = {(f"{abs(x):g}", bool(ok)) for x, ok, *_ in marks}
                    said = [(x, True) for x in PASSED.findall(short)] + [(x, False) for pair in FAILED.findall(short) for x in pair if x]
                    self.assertTrue(said, short)
                    self.assertLessEqual({(f"{float(x):g}", ok) for x, ok in said}, ended, (task, body, short))
                    seen += 1
        self.assertGreater(seen, 0)


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
