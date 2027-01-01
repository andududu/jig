"""Has a job changed since its records were counted? On 1 January 2027 the form promised "at least 19 of 20" for five robots that fail the drawer since it has its
real handle, and every test was green. records_from.json keeps, for each job, the commit its counts are from and the fingerprint of the job there (fingerprint.py).

What this does NOT catch: a change in a file that many jobs share (engine/tasks/base.py and _finish.py, the scripts, a robot, a hand, run.py, MuJoCo itself), and a
reason in `skipped` that is wrong. test_recorded_starts.py runs two starts per job again for the first. Neither replaces a count."""
import json
import unittest
from pathlib import Path

from . import fingerprint
from .run import NEVER, SOLID, TASKS
from .check_job import SOME

FROM = json.loads((Path(__file__).parent / "records_from.json").read_text())["jobs"]
RECORDED = {t for rows in (SOLID, NEVER) for jobs in rows.values() for t in jobs} | {t for _, t in SOME}


def last(row):
    """What the records answer for: the job as it was counted, or as it was when somebody last wrote why no new count is needed."""
    return row["skipped"][-1] if row.get("skipped") else row


class RecordsBelongToTheJob(unittest.TestCase):
    def test_no_job_has_changed_since_its_records_were_counted(self):
        for task in sorted(RECORDED & set(TASKS)):
            with self.subTest(job=task):
                self.assertIn(task, FROM, f"{task} has records, but records_from.json doesn't say which commit they were counted on")
                then, now = last(FROM[task]), fingerprint.of(task)
                what = " and ".join(name for key, name in (("code", f"engine/tasks/{task}.py or a job it builds on"), ("products", "one of its products (engine/props)")) if then[key] != now[key])
                self.assertFalse(what, f"\n'{TASKS[task].name}' ({task}) has changed since its records were counted on {FROM[task]['counted']}: {what}.\n"
                                 f"Count its 20 usual starts again and put the new commit and {json.dumps(now)} into engine/records_from.json,\n"
                                 f"or write there why no count is needed: \"skipped\": [{{\"who\": \"your name\", \"why\": \"...\", \"code\": \"{now['code']}\", \"products\": \"{now['products']}\"}}].")

    def test_whoever_skips_a_count_says_who_and_why(self):
        for task, row in FROM.items():
            self.assertRegex(row["counted"], r"^jig-20[0-9]{2}-[0-9]{2}-[0-9]{2}$", task)
            for entry in row.get("skipped", []):
                self.assertTrue(entry["who"].strip() and len(entry["why"].split()) >= 5, f"{task}: {entry}")

    def test_wording_asks_for_no_count_and_a_number_does(self):
        job = 'class A(Task):\n    """Words."""\n    name, about = "One", "Two words"\n    LIMIT = 10\n    def checks(self):\n        return [("Stands upright", "lean", "<=", self.LIMIT, "degrees")]\n'
        same = job.replace("Two words", "Other words").replace("Stands upright", "It stands").replace("LIMIT = 10", "LIMIT = 10      # our choice").replace("Words.", "More.")
        self.assertEqual(fingerprint.bare(job), fingerprint.bare(same))
        for a, b in (("LIMIT = 10", "LIMIT = 12"), ('"<="', '">="'), ('"lean"', '"height"')):
            self.assertNotEqual(fingerprint.bare(job), fingerprint.bare(job.replace(a, b)), a)

    def test_it_sees_the_jobs_it_builds_on_and_its_products(self):
        self.assertEqual(set(fingerprint.modules("loosejar")), {"loosejar", "jar"})
        self.assertTrue(fingerprint.of("drawer")["products"])
        self.assertEqual(fingerprint.of("tray")["products"], "")


if __name__ == "__main__":
    unittest.main()
