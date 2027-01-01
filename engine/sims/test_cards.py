"""What the Simulators page is told about each simulator. Run with python -m unittest engine.sims.test_cards."""
import unittest
from unittest.mock import patch

from engine.sims import EVERY, RECHECK, cards
from engine.tasks import TASKS


class CardsTest(unittest.TestCase):
    def test_pybullet_is_offered_the_scanned_things_it_was_counted_with(self):
        """Mug and table were closed on 31 December 2026 while PyBullet dropped pieces of them (test_bullet: test_no_part_goes_missing),
        and opened again with a count on five arms. The plate in the rack was never counted there."""
        from . import EVERY
        self.assertTrue({"mug", "table"} <= set(EVERY["bullet"]["jobs"]))
        self.assertNotIn("rack", EVERY["bullet"]["jobs"])
        self.assertTrue({"mug", "table"} <= set(EVERY["drake"]["jobs"]))

    def test_a_number_being_checked_again_says_what_is_looked_at(self):
        told = {c["key"]: c["recheck"] for c in cards()}
        self.assertEqual(set(told), set(EVERY))
        self.assertEqual({k: v for k, v in told.items() if v}, RECHECK)
        for sim, jobs in RECHECK.items():
            for job, why in jobs.items():
                self.assertIn(job, TASKS)
                self.assertTrue(why.startswith("Being checked again: ") and why.endswith("."))

    def test_a_mark_reaches_the_page(self):
        with patch.dict(RECHECK, bullet=dict(cups="Being checked again: for this test.")):
            self.assertEqual({c["key"]: c["recheck"] for c in cards()}["bullet"], dict(cups="Being checked again: for this test."))

    def test_every_result_short_of_twenty_has_its_reason(self):
        """A red or amber number without an "i" leaves somebody asking why. "We don't know yet" is a reason too."""
        import json
        from pathlib import Path
        from engine.bodies import BODIES
        page = json.loads((Path(__file__).parents[1] / "web/simulators.json").read_text())
        told = {(r["robot"], r["job"], r["simulator"]) for k in ("differ", "silent", "alike") for r in page["agree"][k] if r["why"]}
        short = {(BODIES[body]["name"], TASKS[job].name, page["sims"][sim]) for body, jobs in page["table"].items()
                 for job, got in jobs.items() for sim, n in got.items() if n != [20, 20]}
        self.assertEqual(short - told, set())


from ..needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
