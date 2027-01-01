"""A check that asks whether something stayed put says yes or no in the page. "At least 1 drawer, measured none" read like a mistake (1 January 2027)."""
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

from engine import run as R

# What "at least 1" asks in each job whose checks measure or count; everywhere else it's a yes or no.
MEASURED = {("mug", "depth"), ("clamp", "squeeze")}
SCRIPT = """
globalThis.location = new URL('http://localhost/');
globalThis.fetch = async () => ({ok:true, json:async () => ({bodies:{}, tasks:{}, brains:{}, grippers:2})});
const {yesNo, needed, got} = await import('./web/ui.js');
process.stdout.write(JSON.stringify(JSON.parse(process.argv[1]).map((c) => [yesNo(c), needed(c), got(c)])));
"""


@unittest.skipUnless(shutil.which("node"), "needs Node for the page's code")
class YesOrNo(unittest.TestCase):
    def said(self, checks):
        return json.loads(subprocess.check_output(["node", "--input-type=module", "-e", SCRIPT, json.dumps(checks)], cwd=Path(__file__).parent, text=True))

    def test_every_job(self):
        asked = []
        for task in R.TASKS:
            body = next((b for b in R.BODIES if task not in R.lacks(b)), None)
            if body is None:
                continue
            t = R.TASKS[task](R.clean(dict(body=body, brain="watch", task=task))["settings"])
            for label, key, op, limit, unit in t.checks():
                if op == ">=" and limit == 1:
                    asked += [(task, key, c) for c in R.grade([{"t": 0, key: 0}], [(label, key, op, limit, unit)], 0.5) + R.grade([{"t": 0, key: 1}], [(label, key, op, limit, unit)], 0.5)]
        self.assertGreater(len(asked), 40)
        for (task, key, c), (asks, need, got) in zip(asked, self.said([c for *_, c in asked])):
            with self.subTest(task=task, key=key, got=c["got"]):
                measured = (task, key) in MEASURED or not c["unit"]
                self.assertEqual(asks, not measured)
                if not measured:
                    self.assertEqual((need, got), ("yes", "yes" if c["got"] else "no"))

if __name__ == "__main__":
    unittest.main()
