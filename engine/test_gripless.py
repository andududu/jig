"""The hands hold things differently since the rules for grip, aim and knocks were measured: then none of them may speak, and the form says there is no grip check."""
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

LOOK = """
import json, sys
import engine.bodies as B
B.GRIPPERS += 1
from engine import check_job as C
ask = lambda body, task, brain="watch", **s: [(p["level"], p["kind"], p["short"]) for p in C.check(dict(body=body, brain=brain, task=task, settings=s))]
print(json.dumps(dict(usual=ask("panda", "tray"), heavy=ask("panda", "tray", mass=2000, grip=0.1), aside=ask("ur5e", "peg", "routine", shift=30), small=ask("so100", "push", "routine", shift=60),
                      sheets=sum(map(len, C.ANY.values())))))
"""


class NoRuleFromOtherHands(unittest.TestCase):
    def test_the_form_says_so_and_nothing_old_speaks(self):
        r = subprocess.run([sys.executable, "-B", "-c", LOOK], capture_output=True, text=True, env=dict(os.environ))
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        said = json.loads(r.stdout.splitlines()[-1])
        self.assertTrue(said["usual"][0][2].endswith("No grip check yet."), said["usual"])
        self.assertEqual(said["sheets"], 0)
        for name in ("heavy", "aside", "small"):       # each "will fail" by the tables while they stand. What needs none may still be said: that the hand of a brain that never looks lands 60 mm off (blind)
            self.assertEqual([x for x in said[name] if x[1] not in ("blind", "unknown", "reach")], [], name)

    def test_what_the_earlier_passes_hung_on(self):
        """Five hands lose a job with the 10 mm. Their records change with the big count, so here they are set by hand."""
        from . import check_job as C
        ask = lambda body, task, **s: " ".join(p["text"] for p in C.check(dict(body=body, brain="watch", task=task, settings=s)))
        less = lambda x, b, t: {k: [j for j in v if (k, j) != (b, t)] for k, v in x.items()}
        more = lambda x, b, t: dict(x, **{b: [*x.get(b, ()), t]})
        with mock.patch.object(C, "SOLID", less(C.SOLID, "leap", "peg")), mock.patch.object(C, "SOME", {**C.SOME, ("leap", "peg"): ("4.2.0", 3)}):
            self.assertIn("With a resistance of 4 mm it's 20 of 20, without it 3.", ask("leap", "peg"))
            self.assertNotIn("hung on", ask("leap", "peg", gap=8))       # only for the job that was counted
        with mock.patch.object(C, "SOLID", less(C.SOLID, "dg5f", "key")), mock.patch.object(C, "NEVER", more(C.NEVER, "dg5f", "key")):
            self.assertIn("Nobody has measured that for this hand. Not even with a resistance of 4 mm does it pass.", ask("dg5f", "key"))
        with mock.patch.object(C.TASKS["key"], "WHY_FAILS", {"koch": "The key turns in its hand."}, create=True), mock.patch.object(C, "SOLID", less(C.SOLID, "koch", "key")):
            for now, never in ((0, {}), (7, {}), (0, more(C.NEVER, "koch", "key"))):       # the job's own file says why
                with mock.patch.object(C, "SOME", {k: v for k, v in C.SOME.items() if k != ("koch", "key")} | ({} if never else {("koch", "key"): ("4.2.0", now)})), mock.patch.object(C, "NEVER", never or less(C.NEVER, "koch", "key")):
                    self.assertIn("The key turns in its hand.", ask("koch", "key"), (now, bool(never)))
        self.assertEqual([k for k in C.HUNG_ON_TWIST if k[0] not in C.BODIES or k[1] not in C.TASKS], [])


if __name__ == "__main__":
    unittest.main()
