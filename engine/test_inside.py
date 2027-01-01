"""The sentence about an object's ranges: passes anywhere inside what is known, or which number decides."""
import itertools
import random
import unittest

from . import inside, objects

one = lambda v, low, high, basis, source="the bench": dict(value=v, low=low, high=high, basis=basis, source=source)
BRACKET, _ = objects.own("Bracket B12", "box", dict(size=one(38, 36, 40, "measured"), depth=dict(value=60, basis="measured", source="calipers"),
                                                     height=one(25, 24, 26, "published", "drawing"), mass=one(210, 205, 215, "measured"), grip=one(0.5, 0.3, 0.8, "guessed", "")))
BLOCK, _ = objects.own("Block", "box", {k: one(v, v * 0.9, v * 1.1, "measured") for k, v in dict(size=40, depth=40, height=40, mass=200, grip=0.5).items()})
WIDE = dict(size=(36, 40), height=(24, 26), mass=(205, 215), grip=(0.3, 0.8))


def points(wide, spread=12, seed=1):
    rng = random.Random(seed)
    return [dict(zip(wide, c)) for c in itertools.product(*wide.values())] + [{k: rng.uniform(*v) for k, v in wide.items()} for _ in range(spread)]


class TestInsideWhatIsKnown(unittest.TestCase):
    def judged(self, rule, whole=BRACKET, wide=WIDE, other=(), has=None):
        return inside.judge(whole, wide, [(p, rule(p)) for p in points(wide)], other, has)

    def test_it_passes_everywhere(self):
        out = self.judged(lambda p: True)
        self.assertEqual((out["holds"], out["passed"], out["total"], out["decides"]), (True, 28, 28, []))
        self.assertEqual(out["line"], "Passes anywhere inside what is known of the Bracket B12: width 36 to 40 mm and weight 205 to 215 g, measured; height 24 to 26 mm, published; "
                                      "friction 0.3 to 0.8, guessed. 28 of 28 runs, at the ends of these ranges and spread between.")
        self.assertEqual(out["more"], ["The depth has one reading and no range, so it was run at that value only.", "The range of the friction is a guess, not a measurement."])
        self.assertEqual(out["fixed"], ["depth"])

    def test_what_was_measured_is_said_only_if_every_number_was(self):
        wide = dict(size=(36, 44), depth=(36, 44), height=(36, 44), mass=(180, 220), grip=(0.45, 0.55))
        out = self.judged(lambda p: True, BLOCK, wide)
        self.assertTrue(out["line"].startswith("Passes anywhere inside what was measured of the Block: width 36 to 44 mm, depth 36 to 44 mm, height 36 to 44 mm, weight 180 to 220 g and friction 0.45 to 0.55."))
        self.assertEqual(out["more"], [])
        self.assertNotIn("what was measured", self.judged(lambda p: True)["line"])       # the bracket's friction is a guess

    def test_one_number_decides(self):
        out = self.judged(lambda p: p["grip"] > 0.42)
        self.assertEqual((out["holds"], out["decides"]), (False, ["grip"]))
        self.assertTrue(out["line"].startswith("Does not pass everywhere inside what is known of the Bracket B12 ("))
        self.assertTrue(out["line"].endswith("): 13 of 28 runs failed."))
        self.assertEqual(out["more"][:3], ["The friction decides: every run at 0.42 or less failed and every run at 0.43 or more passed.",
                                          "The friction is a guess (0.3 to 0.8): measure it. Above about 0.43 the job passed in every run.",
                                          "The width, height and weight made no difference inside their ranges: on the passing side of the friction every run passed."])

    def test_the_advice_goes_by_where_the_number_is_from(self):
        wide = dict(size=(36, 44), mass=(180, 220), grip=(0.45, 0.55))
        heavy = self.judged(lambda p: p["mass"] < 211, BLOCK, wide)
        self.assertEqual(heavy["decides"], ["mass"])
        advice = next(s for s in heavy["more"] if s.startswith("The weight was measured"))
        self.assertIn("The weight was measured as 180 to 220 g, and inside that the job goes both ways: measure it more closely, or change the job.", advice)
        self.assertIn("Below about ", advice)
        tall = self.judged(lambda p: p["height"] < 25.5)
        self.assertIn("The height is a published figure (24 to 26 mm), too wide to tell: measure it on your own part.", " ".join(tall["more"]))

    def test_two_numbers_that_each_explain_it_are_not_both_said_to_decide(self):
        runs = [(dict(mass=205, grip=0.8), True), (dict(mass=207, grip=0.6), True), (dict(mass=213, grip=0.4), False), (dict(mass=215, grip=0.3), False)]
        out = inside.judge(BRACKET, dict(mass=(205, 215), grip=(0.3, 0.8)), runs)
        self.assertEqual((out["decides"], out["either"]), ([], ["mass", "grip"]))
        self.assertIn("The weight and friction each separate the failures from the passes, so these runs cannot tell which of them decides.", out["more"][0])

    def test_two_numbers_together_are_not_called_a_rule(self):
        """Tried and taken out: on fresh runs "two numbers decide together" was wrong in 3 of 12 runs at the named end."""
        out = self.judged(lambda p: not (p["grip"] < 0.5 and p["mass"] > 210))
        self.assertEqual((out["holds"], out["decides"]), (False, []))
        self.assertEqual(out["more"][0], "No one number of the object separates the failures from the passes: runs failed and passed side by side across each range.")
        self.assertNotIn("leans", out)

    def test_a_number_is_not_named_when_every_failure_sat_at_the_end_of_another_too(self):
        """Counted on fresh runs: a block that failed "at 3000 g" in four runs that all had friction 0.1 was said to turn on its
        weight alone, and 6 of 19 fresh runs under that weight failed, each with little friction."""
        runs = ([(dict(mass=215, grip=0.3, size=s), False) for s in (36, 40)] + [(dict(mass=205, grip=0.3, size=s), True) for s in (36, 40)]
                + [(dict(mass=205, grip=0.8, size=s), True) for s in (36, 40)] + [(dict(mass=m, grip=g, size=38), True) for m, g in ((207, 0.5), (211, 0.6), (213, 0.7))])
        out = inside.judge(BRACKET, dict(size=(36, 40), mass=(205, 215), grip=(0.3, 0.8)), runs)
        self.assertEqual((out["decides"], out["together"]), ([], ["mass", "grip"]))
        self.assertEqual(out["more"][0], "Every run that failed had weight 215 g and friction 0.3 at once, so these runs cannot tell which of them decides, or whether it takes them together.")
        self.assertIn("`one at a time: mass, grip by 10 20 30 percent`", out["more"][1])
        # with a heavy run at high friction that fails too, the weight stands alone
        alone = inside.judge(BRACKET, dict(size=(36, 40), mass=(205, 215), grip=(0.3, 0.8)), runs + [(dict(mass=215, grip=0.8, size=38), False)])
        self.assertEqual(alone["decides"], ["mass"])

    def test_one_failure_shows_nothing(self):
        runs = [(dict(size=40, grip=0.3), False), (dict(size=36, grip=0.3), True), (dict(size=38, grip=0.8), True), (dict(size=36, grip=0.8), True)]
        out = inside.judge(BRACKET, dict(size=(36, 40), grip=(0.3, 0.8)), runs)
        self.assertEqual(out["decides"], [])
        self.assertEqual(out["more"][0], "One run failed, at width 40 mm and friction 0.3. One failure does not show which number decides.")

    def test_nothing_is_said_to_decide_that_does_not(self):
        never = self.judged(lambda p: False)
        self.assertEqual((never["decides"], never["more"][0]), ([], "It failed in every run, so no number of the object decides: the job fails for another reason."))
        mixed = inside.judge(BRACKET, WIDE, [(p, i % 3 > 0) for i, p in enumerate(points(WIDE))], ["moved from its usual spot"])
        self.assertEqual(mixed["decides"], [])
        self.assertEqual(mixed["more"][:2], ["No one number of the object separates the failures from the passes: runs failed and passed side by side across each range.",
                                           "The job also varies moved from its usual spot, which may be what decides."])

    def test_a_range_run_only_in_part_is_not_called_the_whole(self):
        wide = dict(size=(36, 44), mass=(180, 220), grip=(0.47, 0.53))      # the friction was measured as 0.45 to 0.55
        out = self.judged(lambda p: True, BLOCK, wide)
        self.assertEqual(out["partly"], ["grip"])
        self.assertTrue(out["line"].startswith("Passes everywhere it was run, which is not all of what was measured of the Block:"))
        self.assertIn("Run over part of its range only: the friction (0.47 to 0.53 of 0.45 to 0.55). Outside that nothing is said.", out["more"])
        # depth and height have a range too, and these runs kept them at one value: said, and no "anywhere inside"
        self.assertEqual(out["unrun"], ["depth", "height"])
        self.assertIn("The depth and height have ranges that were not run: they stayed at one value. About the rest of those ranges nothing is said.", out["more"])
        full = dict(size=(36, 44), mass=(180, 220), grip=(0.45, 0.55))
        self.assertTrue(self.judged(lambda p: True, BLOCK, full)["line"].startswith("Passes everywhere it was run, which is not all of"))
        # the stack has no friction: a number that is no setting of the job is no gap
        flat = self.judged(lambda p: True, BLOCK, dict(size=(36, 44), mass=(180, 220)), has=("size", "mass"))
        self.assertTrue(flat["line"].startswith("Passes anywhere inside what was measured of the Block: width 36 to 44 mm and weight 180 to 220 g."))

    def test_no_range_of_the_object_no_sentence(self):
        self.assertIsNone(inside.judge(BRACKET, dict(shift=(-60, 60)), [(dict(shift=0), True)]))
        self.assertIsNone(inside.judge(BRACKET, WIDE, []))

    def test_each_further_line_says_whether_the_page_may_fold_it_away(self):
        """The page folds away what explains and does not decide (30 December): one word per line of `more`."""
        fine = self.judged(lambda p: True)
        self.assertEqual(fine["shown"], ["fold", "fold"])       # one reading and no range; a guessed range
        one = self.judged(lambda p: p["grip"] > 0.42)
        self.assertEqual(one["shown"][:3], ["show", "show", "fold"])       # what decides, what to do about it; what made no difference
        gap = inside.judge(BRACKET, dict(grip=(0.3, 0.8)), [(dict(grip=0.3), False), (dict(grip=0.31), False), (dict(grip=0.6), True), (dict(grip=0.8), True)])
        self.assertEqual(gap["shown"][:2], ["show", "fold"])    # between 0.31 and 0.6 no run was made
        mixed = self.judged(lambda p: random.Random(str(sorted(p.items()))).random() > 0.3)
        self.assertEqual(mixed["shown"][0], "show")             # no one number separates them
        for out in (fine, one, gap, mixed):
            self.assertEqual(len(out["shown"]), len(out["more"]))
            self.assertLessEqual(set(out["shown"]), {"show", "fold"})

    def test_a_wide_stretch_nobody_ran_is_said(self):
        runs = [(dict(grip=0.3), False), (dict(grip=0.31), False), (dict(grip=0.6), True), (dict(grip=0.8), True)]
        out = inside.judge(BRACKET, dict(grip=(0.3, 0.8)), runs)
        self.assertEqual(out["more"][:2], ["The friction decides: every run at 0.31 or less failed and every run at 0.6 or more passed.",
                                          "Between 0.31 and 0.6 no run was made, so where the limit lies in between is not known."])

    def test_two_values_are_said_so_that_they_differ(self):
        runs = [(dict(grip=0.4154), False), (dict(grip=0.4181), True), (dict(grip=0.3), False), (dict(grip=0.8), True)]
        out = inside.judge(BRACKET, dict(grip=(0.3, 0.8)), runs)
        self.assertEqual(out["more"][0], "The friction decides: every run at 0.415 or less failed and every run at 0.418 or more passed.")

    def test_the_batch_says_it_only_when_every_run_is_in(self):
        from . import ranges
        from .run import clean
        whole = objects.thing("stepper_17")
        values = dict(shape=whole["shape"], **{k: v["value"] for k, v in whole["fields"].items()})
        config = clean(dict(body="ur5e", brain="watch", task="tray", seed=0, object="Stepper, 42 mm", settings=values))
        survive = {k: [v["low"], v["high"]] for k, v in whole["fields"].items() if v["low"] < v["high"]}
        runs = [dict(config=c, passed=True) for c in ranges.draw(config, survive, 20)]
        told = ranges.told(config, survive, runs)
        self.assertTrue(told["inside"]["holds"])
        self.assertTrue(told["inside"]["line"].startswith("Passes anywhere inside what is known of the Stepper, 42 mm: width 41.3 to 42.3 mm, depth 41.3 to 42.3 mm, height 47 to 48 mm and weight 350 to 365 g, published; friction 0.1 to 1.5, guessed. 20 of 20 runs"))
        waiting = runs[:5] + [dict(config=r["config"]) for r in runs[5:]]        # still running: nothing is said yet
        self.assertNotIn("inside", ranges.told(config, survive, waiting))
        self.assertNotIn("inside", ranges.told(dict(config, object="Nobody's thing"), survive, runs))
        no_name = {k: v for k, v in config.items() if k != "object"}
        self.assertNotIn("inside", ranges.told(no_name, survive, runs))

    def test_the_object_a_run_names(self):
        self.assertEqual(inside.find("Stepper, 42 mm")["key"], "stepper_17")
        self.assertIsNone(inside.find("Nobody's thing"))
        self.assertIsNone(inside.find(None))


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
