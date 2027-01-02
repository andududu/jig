"""Parts taller than the fingers, on tray and stack: the check answers from the runs made that way, and only from them."""
import json
import unittest
from pathlib import Path
from unittest import mock

from .check_job import TALL, TALLER, check


def said(body, task="tray", brain="watch", **settings):
    return [(p["level"], p["kind"], p["short"], p["text"]) for p in check(dict(body=body, brain=brain, task=task, settings=settings))]


def failing(body, kind, *at):
    """The real table with these (width, weight, height) failed as well: on the real one nearly every box passes now."""
    table = json.loads(json.dumps(TALLER))
    for w, m, h in at:
        for row in table["arms"][body][kind]:
            if row[:2] == [w, m] and row[-2] == 0:
                i = table["heights"].index(h)
                row[-1] = row[-1][:i] + "x" + row[-1][i + 1:]
    return mock.patch.dict(TALLER, table)


class TallParts(unittest.TestCase):
    def test_failures_of_tall_boxes_from_before_the_repair_are_not_quoted(self):
        """1,063 of 6,075 boxes had failed, 44 do since the engine does a thrown box again and waits until it stands still
        (30 December 2026). A table from before that is not quoted where anything failed."""
        self.assertTrue(TALLER["repaired"])
        with failing("ur5e", "tray", (40, 1000, 150), (40, 400, 150)):
            self.assertEqual(said("ur5e", size=40, height=150, mass=700, shift=0)[0][:2], ("warning", "tall"))
            with mock.patch.dict(TALLER, repaired=False):
                (level, kind, short, text), = said("ur5e", size=40, height=150, mass=700, shift=0)
                self.assertEqual((level, kind, short), ("note", "unknown", "Tall box: being counted again."))
        self.assertEqual(said("gen3", size=40, height=190, mass=700, shift=0)[0][:2], ("note", "tall"))      # it was "too close to call" for two days

    def test_the_table_holds_every_run_and_no_line_the_job_cannot_build(self):
        table = json.loads(Path(__file__).with_name("measured_tall.json").read_text())
        self.assertEqual(table, TALLER)
        self.assertEqual(sorted(table["arms"]), ["gen3", "iiwa", "panda", "ur5e", "xarm7"])
        self.assertEqual(sum(letter in "ox" for kinds in table["arms"].values() for rows in kinds.values() for row in rows for letter in row[-1]), 9210)
        for kinds in table["arms"].values():
            self.assertTrue(all(row[2] is None and row[1] <= 1000 for row in kinds.get("stack", ())))       # the stack has no friction setting and takes 1 kg at most
        # The KUKA's stack was measured and is left out: on fresh runs its nearest runs did not tell passes from failures.
        self.assertEqual(sorted(table["arms"]["iiwa"]), ["long", "round", "tray"])
        self.assertEqual([a[2] for a in said("iiwa", "stack", size=40, height=160, shift=0)], [TALL])

    def test_where_every_run_nearby_passed_it_says_so_with_the_count(self):
        (level, kind, short, text), = said("panda", size=40, height=150, mass=300, shift=0)
        self.assertEqual((level, kind, short), ("note", "tall", "Tall part: all 6 measured runs nearest to it passed."))
        self.assertIn("the 6 runs nearest to this part (40 mm wide, 140 to 160 mm high, 100 to 400 g) all passed", text)
        self.assertIn("150 mm tall and the Franka Panda's fingers are 78 mm long, so it is taken near its top", text)
        (level, kind, short, text), = said("panda", size=50, height=155, mass=300)       # between the measured places, and off to the side as jobs start
        self.assertEqual((level, kind), ("note", "tall"))
        self.assertIn("the 32 runs nearest to this part (40 to 65 mm wide, 140 to 170 mm high, 100 to 1000 g, in the usual spot and 60 mm to that side of it) all passed", text)

    def test_a_lone_failure_among_passes_is_said_and_is_no_warning(self):
        """On 578 fresh runs a part with one failed run among its nearest passed about as often as one with none; with two or
        more it failed far more often (30 December 2026, numbers in the jobs README)."""
        with failing("panda", "tray", (40, 2500, 160)):
            (level, kind, short, text), = said("panda", size=30, height=165, mass=2000, shift=0)
        self.assertEqual((level, kind, short), ("note", "tall", "Tall part: 1 of the 16 measured runs nearest to it failed."))
        self.assertIn("of the 16 runs nearest to this part (25 to 40 mm wide, 150 to 180 mm high, 1000 to 2500 g), one failed and the others passed", text)

    def test_where_a_run_nearby_failed_it_is_too_close_to_call_and_never_will_fail(self):
        for body, task, settings in (("gen3", "stack", dict(size=40, height=170, mass=300, shift=0)), ("gen3", "stack", dict(size=33, height=175, mass=300, shift=0)), ("xarm7", "tray", dict(size=65, height=215, mass=1500, shift=0))):
            answers = said(body, task, **settings)
            self.assertEqual([(a[0], a[1]) for a in answers], [("warning", "tall")], (body, settings))
            self.assertRegex(answers[0][2], r"^Tall part: \d+ of the \d+ measured runs nearest to it failed\.$")
            self.assertIn("That is too close to call.", answers[0][3])
            self.assertNotIn("will fail", answers[0][3])

    def test_what_was_not_run_is_called_not_measured(self):
        for body, settings in (("panda", dict(size=40, depth=70, height=150, shift=0)),             # deeper than wide, but less than twice
                               ("panda", dict(size=40, depth=130, height=150, shift=0)),            # more than three times as deep
                               ("panda", dict(size=80, depth=40, height=150, shift=0)),             # wider than deep: it was run the other way round
                               ("panda", dict(size=65, depth=150, height=150, mass=50, shift=0)),   # a long box lighter than any that was run
                               ("panda", dict(size=40, height=150, shift=0, offset=10)),            # its weight off centre
                               ("panda", dict(size=40, height=150, shift=0, knock=20)),             # knocked
                               ("panda", dict(size=80, height=150, shift=0)),                       # wider than anything run
                               ("panda", dict(size=40, height=150, shift=90)),                      # further aside than anything run
                               ("panda", dict(size=40, height=150, mass=50)),                       # aside, at a weight only run in the usual spot
                               ("panda", dict(size=40, height=150, mass=300, grip=0.2, shift=0)),   # more slippery than anything run
                               ("gen3", dict(shape=1, size=50, height=200, mass=1500, grip=0.5, shift=0))):     # friction 0.3 was run at 100 g and 1 kg only
            shorts = [a[2] for a in said(body, **settings) if a[1] in ("tall", "unknown")]
            self.assertEqual(shorts, [TALL], (body, settings))
        self.assertEqual([a[2] for a in said("panda", brain="routine", size=40, height=150, mass=300, shift=0) if a[1] in ("tall", "unknown")], [TALL])

    def test_a_box_deeper_than_wide_is_answered_from_long_boxes_and_never_from_square_ones(self):
        """Rows counted on 30 December: "not measured yet" for tall long boxes, and the Gen3 failed 170 of 200. A made-up
        table, so that this tests the lookup: long boxes twice as deep pass, three times as deep fail, from 140 mm on."""
        from . import check_job
        n = len(TALLER["heights"])
        sheet = lambda ratio, letters: [[ratio, w, m, g, x, letters] for w in (25, 40, 65) for m in (100, 1000) for g in (0.3, 0.8) for x in ((0, 60, -60) if w == 40 and g == 0.8 else (0,))]
        table = dict(TALLER, repaired=True, arms=dict(gen3=dict(TALLER["arms"]["gen3"], long=sheet(2.0, "o" * n) + sheet(3.0, "o" * 6 + "x" * (n - 6)))))
        with mock.patch.object(check_job, "TALLER", table):
            one = lambda **s: [(a[0], a[2]) for a in said("gen3", mass=300, **s)]
            self.assertEqual(one(size=40, depth=80, height=180, shift=0), [("note", "Tall part: all 6 measured runs nearest to it passed.")])       # exactly twice as deep: that sheet alone
            self.assertEqual(one(size=40, depth=120, height=180, shift=0), [("warning", "Tall part: 6 of the 6 measured runs nearest to it failed.")])
            self.assertEqual(one(size=40, depth=100, height=180, shift=0), [("warning", "Tall part: 6 of the 12 measured runs nearest to it failed.")])      # between: both sheets
            self.assertIn("40 mm wide, two to three times as deep, 170 to 190 mm high", said("gen3", size=40, depth=100, height=180, mass=300, shift=0)[0][3])
            self.assertEqual(one(size=40, depth=80, height=180, shift=30), [("note", "Tall part: all 12 measured runs nearest to it passed.")])      # aside: the starts 60 mm off too
            for shape in (dict(size=40, depth=70), dict(size=40, depth=130), dict(size=80, depth=40)):       # under twice, over three times, written the other way round
                self.assertEqual([a[1] for a in one(height=180, shift=0, **shape)], [TALL], shape)
            self.assertEqual(one(size=40, height=180, shift=0), [(a[0], a[2]) for a in said("gen3", size=40, height=180, mass=300, shift=0)])
        self.assertEqual([a[2] for a in said("so100", size=40, depth=80, height=180, shift=0) if a[1] == "tall"], [])

    def test_a_box_that_barely_fits_the_tray_says_how_much_room_there_is(self):
        """162 mm inside. The Gen3 left 18 of 18 boxes 160 mm long leaning on the edge, and the check had no objection."""
        self.assertEqual(said("gen3", size=40, depth=160, height=40, shift=0)[0][:3], ("warning", "room", "Barely fits the tray: 160 mm long, 162 mm inside."))
        self.assertIn("there is 3.5 mm of room at each end", said("gen3", size=40, depth=155, height=40, shift=0)[0][3])
        for body, s in (("gen3", dict(depth=150)), ("panda", dict(depth=160)), ("iiwa", dict(depth=155)), ("ur5e", dict(depth=160))):
            self.assertEqual(said(body, size=40, height=40, shift=0, **s), [], (body, s))
        self.assertEqual(said("ur5e", size=65, depth=160, height=180, shift=0)[0][1], "room")       # low ones went in, tall ones did not always

    def test_a_part_the_fingers_reach_round_is_not_asked(self):
        self.assertFalse([a for a in said("ur5e", size=40, height=100, shift=0) if a[1] == "tall" or a[2] == TALL])


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
