"""Has a job changed since its records were counted? On 1 January 2027 the form promised "at least 19 of 20" for five robots that fail the drawer since it has its
real handle, and every test was green. records_from.json keeps, for each job, the commit its counts are from and the fingerprint of the job there (fingerprint.py).

The code that all jobs share isn't in it, but the numbers it gives every contact are: friction, twisting, stiffness, damping and the hands' pads, read from the finished
scene (held.py). Before, those could change and every old count still looked valid.

What this does NOT catch: any other change in a file that many jobs share (engine/tasks/base.py and _finish.py, the scripts, a robot, run.py, MuJoCo itself), and a
reason in `skipped` that is wrong. test_recorded_starts.py runs two starts per job again for the first. Neither replaces a count."""
import json
import unittest
from pathlib import Path

from . import fingerprint, held
from .run import BODIES, NEVER, SOLID, TASKS
from .check_job import SOME

_record = json.loads((Path(__file__).parent / "records_from.json").read_text())
FROM, HANDS = _record["jobs"], _record["hands"]
RECORDED = {t for rows in (SOLID, NEVER) for jobs in rows.values() for t in jobs} | {t for _, t in SOME}


def last(row):
    """What the records answer for: the job as it was counted, or as it was when somebody last wrote why no new count is needed."""
    return row["skipped"][-1] if row.get("skipped") else row


class RecordsBelongToTheJob(unittest.TestCase):
    def test_no_job_has_changed_since_its_records_were_counted(self):
        for task in sorted(RECORDED & set(TASKS)):
            with self.subTest(job=task):
                self.assertIn(task, FROM, f"{task} has records, but records_from.json doesn't say which commit they were counted on")
                then, now = last(FROM[task]), dict(fingerprint.of(task), hold=held.of(task))
                what = " and ".join(name for key, name in (("code", f"engine/tasks/{task}.py or a job it builds on"), ("products", "one of its products (engine/props)"), ("hold", "how its things are held or touch (python -m engine.held, often engine/tasks/base.py or props/__init__.py)")) if then.get(key) != now[key])
                self.assertFalse(what, f"\n'{TASKS[task].name}' ({task}) has changed since its records were counted on {FROM[task]['counted']}: {what}.\n"
                                 f"Count its 20 usual starts again and put the new commit and {json.dumps(now)} into engine/records_from.json,\n"
                                 f"or write there why no count is needed: \"skipped\": [{{\"who\": \"your name\", \"why\": \"...\", \"code\": \"{now['code']}\", \"products\": \"{now['products']}\", \"hold\": \"{now['hold']}\"}}].")

    def test_no_hand_has_changed_since_its_robot_was_counted(self):
        for body in BODIES:
            with self.subTest(robot=body):
                now = held.of_hand(body)
                self.assertIn(body, HANDS, f"{body} isn't in the hands of engine/records_from.json. Its number is {now}.")
                self.assertEqual(last(HANDS[body])["hold"], now, f"\nThe pads of the {BODIES[body]['name']} ({body}) have changed: their size, place, friction or damping. Every count of this robot is from before.\n"
                                 f"Count its jobs again and put {now} into the hands of engine/records_from.json, or write there why no count is needed: \"skipped\": [{{\"who\": \"your name\", \"why\": \"...\", \"hold\": \"{now}\"}}].")

    def test_a_grip_that_changes_in_shared_code_is_seen(self):
        """The 10 mm of twisting resistance stand in tasks/base.py, and a pad's friction in the robot's own file: no job's file shows a change to them."""
        m = held.scene("panda", "tray")
        for part, numbers in ((held.thing, m.pair_friction), (held.thing, m.geom_friction), (held.hand, m.geom_size)):
            before, keep = held.short(part(m)), numbers.copy()
            numbers[:] *= 0.9
            self.assertNotEqual(held.short(part(m)), before)
            numbers[:] = keep
            self.assertEqual(held.short(part(m)), before)
        self.assertEqual(held.of("tray", ["panda"]), held.of("tray", ["xarm7"]))      # the job's number is the same with every robot

    def test_whoever_skips_a_count_says_who_and_why(self):
        for task, row in [*FROM.items(), *HANDS.items()]:
            if task in FROM:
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
        self.assertEqual(set(fingerprint.modules("loosejar")), {"loosejar", "jar", "_keeps"})      # the jar's own file, and the one that tells a missed touch from letting go
        self.assertTrue(fingerprint.of("drawer")["products"])
        self.assertEqual(fingerprint.of("tray")["products"], "")


if __name__ == "__main__":
    unittest.main()
