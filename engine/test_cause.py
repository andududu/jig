"""Every failed run says why in one word, for sorting, and the word fits the sentence."""
import unittest
from importlib.util import find_spec
from unittest import mock

from . import job as job_file, job, own, run as running, verdict
from .brains import KINDS
from .run import CAME_OFF, TASKS, Ghosts, Pressed, Rest, Tries, clean as run_clean, grade, reason, run
from .tasks import base


class Block:
    THING = MOVES = "block"
    hint = staticmethod(lambda: "Grip harder.")


BAD = [dict(label="Block in the tray", key="off", passed=False, got=80.0, limit=20, need="at most 20 mm", unit="mm")]
ROW = dict(t=1.0, touch=1, drops=0)
LOST, EMPTY = "It lost its grip.", "The gripper closed on nothing."


def firmer(test):
    """Some tests ask what is said about one certain run. Those runs were found while every touch resisted turning by 10 mm. Without it (1 January 2027)
    they end another way, so the runs keep it: it makes the situation, and the sentence is what is tested."""
    return mock.patch.object(base, "NO_TWIST", new=0.01)(mock.patch.object(running, "NO_TWIST", new=0.01)(test))


class TestCause(unittest.TestCase):
    def test_every_cause(self):
        for want, says, why, rows, took in (
                ("lost_grip", "It lost its grip. Grip harder.", [(2.0, LOST)], [ROW], 1.0),
                ("closed_on_nothing", EMPTY, [(2.0, EMPTY)], [ROW], 0.0),
                ("checks", "One check failed", [(2.0, EMPTY)], [ROW], 3.0),       # it took hold again
                ("lost_grip", LOST, [(2.0, LOST), (4.0, LOST)], [ROW], 5.0),      # again and again
                ("dropped", "It dropped the block.", [], [dict(ROW, drops=1)], 1.0),
                ("never_touched", "It never touched anything.", [], [dict(ROW, touch=0)], 0.0),
                ("checks", "One check failed", [], [ROW], 1.0)):
            cause, text = reason(Block, why, rows, None, BAD, took)
            self.assertEqual(cause, want)
            self.assertIn(says, text)
        self.assertIn("50 mm from where", reason(Block, [(2.0, EMPTY)], [ROW], 50.2, BAD)[1])
        # A hand that misses the block and leans on the table has touched something: the table, and how hard is known.
        self.assertEqual(reason(Block, [], [dict(ROW, touch=0)], None, BAD, pressed=31), ("never_touched", "It never touched anything but the table, and pressed on it with 31 N."))

    def test_a_tall_part_is_taken_above_its_middle_and_says_so_when_it_is_lost(self):
        tall = dict(body="panda", brain="watch", task="tray", settings=dict(size=40, height=120, mass=740, grip=0.25, shift=30))
        self.assertTrue(run(tall, record=False)["passed"])       # the palm used to stop on its top and push it over
        heavy = dict(tall, settings=dict(size=40, height=160, mass=2500, grip=0.2, shift=30))
        r = run(heavy, record=False)
        # 2.5 kg at friction 0.2 never leaves the table: no drop and no slide is read, so no slip is named. The failed checks
        # are the reason, and the fingers coming off is said as what was read (29 December: "It lost its grip" was said
        # of a jar's lid that had not been turned far enough).
        self.assertEqual((r["passed"], r["cause"], r["drops"], r["slid"]), (False, "checks", 0, 0))
        self.assertRegex(r["why"], r"^The hand came away empty at [0-9.]+ s: what the fingers closed on never came along\. 3 checks failed: block is over the tray, measured ")
        # A lighter one comes along, slides and falls: that is a lost grip, and the job's own sentence about tall parts follows
        r = run(dict(tall, settings=dict(size=40, height=160, mass=1500, grip=0.2, shift=30)), record=False)
        if not r["passed"] and r["cause"] == "lost_grip":
            self.assertTrue(r["why"].startswith("It lost its grip. The fingers don't reach the middle of a part 160 mm tall: the hand held it 41 mm above"), r["why"])
            self.assertTrue(r["drops"] or r["slid"])

    def test_a_real_run_and_its_own_rule(self):
        job = dict(body="panda", brain="watch", task="tray", seed=1)
        good = run(job)
        self.assertEqual((good["passed"], good["cause"]), (True, ""))
        self.assertLess(good["miss_mm"], 3)
        strict = own.judge(good, dict(done=[["off", "<=", 0]], never=[]))
        self.assertEqual((strict["passed"], strict["cause"]), (False, "own_rule"))
        refused = run(dict(job, settings=dict(offset=35, size=40)), record=False)
        self.assertEqual((refused["passed"], refused["cause"]), (False, "not_possible"))

    @unittest.skipUnless(find_spec("cv2"), "the camera brain needs OpenCV")
    def test_a_knock_after_the_only_look_is_named(self):
        """The camera's picture is taken before 1 s. Knocked at 0.3 s it sees where the block went, at 1.2 s it can't."""
        job = dict(body="panda", brain="camera", task="tray", settings=dict(shift=0, knock=40, knock_at=0.3))
        self.assertTrue(run(job, record=False)["passed"])
        late = "It was knocked at 1.2 s, after this brain's only look."
        for brain, there in (("camera", True), ("glance", True), ("routine", False)):      # the routine never looks, so the knock's moment changes nothing for it
            r = run(dict(job, brain=brain, settings=dict(shift=0, knock=40, knock_at=1.2)), record=False)
            self.assertFalse(r["passed"], brain)
            self.assertEqual(r["why"].endswith(late), there, r["why"])
        r = run(dict(job, brain="glance", settings=dict(shift=0, blur=30, knock=5, knock_at=1.2)), record=False)      # the camera's error is the reason, not the small knock
        self.assertNotIn("only look", r["why"])

    def test_a_run_that_breaks_is_done_again(self):
        """The G1 comes down on a tall box that hardly fits its hand. MuJoCo's newer collision routine breaks on that; the run
        is then done with the older one, and the answer is an honest failure instead of "broke in the simulator"."""
        r = run(dict(body="g1", brain="routine", task="tray", seed=1, settings=dict(size=50, height=90, mass=1200, grip=0.3, shift=0)), record=False)
        self.assertFalse(r["passed"])
        self.assertIn(r["cause"], ("checks", "tipped_over", "closed_on_nothing", "lost_grip"))

    def test_no_line_makes_a_run_that_never_started_a_pass(self):
        """A part too wide for the hand is refused before the first step. A job file that only asks for a slow block at the
        end got a pass for it (29 December), on the page and on the command line."""
        wide, line = dict(body="panda", brain="watch", task="tray", seed=1, settings=dict(size=120)), [["speed", "<=", 10]]
        r = own.run(wide, dict(done=line), record=False)
        self.assertEqual((r["passed"], r["cause"]), (False, "not_possible"))
        self.assertIn("narrowest side is 120 mm", r["why"])
        file = "body: panda\nbrain: watch\ntask: tray\nseed: 1\nsettings:\n  size: 120 mm\ndone:\n  speed <= 10 mm/s\n"
        said = verdict._attempt((job.read(file), run_clean(wide)))
        self.assertEqual((said["passed"], said["why"]), (False, r["why"]))
        # no lines under done means the usual checks, not none
        self.assertEqual(own.checked("tray", dict(done=[])), None)
        self.assertEqual(own.checked("tray", dict(done=[], never=[["drops", ">", 0]]))["done"], None)

    def test_what_a_job_forbids_stays_on_the_command_line_too(self):
        press = dict(body="panda", brain="watch", task="button", seed=0, settings=dict(most=5, spring=3, travel=1.9))       # held in by 1.9 mm this spring takes 5.7 N
        file = "body: panda\nbrain: watch\ntask: button\nsettings:\n  most: 5 N\n  spring: 3 N/mm\ndone:\n  depth >= 1.5 mm\n"
        page, line = own.run(press, dict(done=[["depth", ">=", 1.5]]), record=False), verdict._attempt((job.read(file), run_clean(press)))
        self.assertEqual((page["passed"], line["passed"]), (False, False))

    @firmer
    def test_a_second_grip_after_a_miss_is_another_try(self):
        """The small network closes on nothing, opens, and closes again. It keeps no count of its own, so the run counts."""
        r = run(dict(body="panda", brain="learned10", task="tray", seed=0, settings=dict(shift=-60)), record=False)
        self.assertEqual(r["passed"], True, r["why"])
        self.assertEqual(r["tries"], 2 if Ghosts.FAULTY else 3)       # the same network on the newer MuJoCo misses once more, and gets it
        self.assertEqual(run(dict(body="panda", brain="watch", task="tray", seed=0), record=False)["tries"], 1)

    def test_a_flicker_while_the_fingers_close_is_no_second_try(self):
        """Four blocks, each gripped once. In the first grip the contact is gone for one reading (29 December)."""
        r = run(dict(body="so101", brain="watch", task="sort", seed=1), record=False)
        self.assertEqual((r["passed"], r["tries"]), (True, 1))
        t = Tries()
        for step in (lambda: t.closes(1), t.touches, t.misses, t.holds, lambda: t.opens(2), lambda: t.closes(3), t.touches, t.holds, lambda: t.opens(4)):
            step()
        self.assertEqual(t.count, 1)
        for step in (lambda: t.closes(5), t.touches, t.misses, lambda: t.opens(6), lambda: t.closes(7), t.touches, t.holds):      # a real one
            step()
        self.assertEqual(t.count, 2)
        for step in (lambda: t.opens(8), lambda: t.closes(9), t.touches, t.holds, lambda: t.opens(10), lambda: t.closes(11)):      # counted once, not again with every later part
            step()
        self.assertEqual(t.count, 2)

    def test_a_hand_that_opens_again_early_has_missed_too(self):
        """It closes for 0.78 s, touches nothing, opens before its fingers rest, and takes the block at 4 s (29 December)."""
        r = run(dict(body="panda", brain="learned50", task="tray", seed=0, settings=dict(shift=0, knock=45, knock_at=1.4)), record=False)
        self.assertEqual((r["passed"], r["tries"]), (True, 2))
        for grips, shut, touched, want in ((True, 0.78, False, 2), (True, 0.2, False, 1), (True, 0.78, True, 1), (False, 0.78, False, 1)):
            t = Tries(grips)        # a twitch, a touch, and a job where a closed hand only pushes, are no misses
            t.closes(1)
            if touched:
                t.touches()
            t.opens(1 + shut)
            t.closes(3)
            self.assertEqual(t.count, want, (grips, shut, touched))

    @firmer
    def test_a_hand_that_never_closes_all_the_way_counts_too(self):
        """The same small network, its hand told 0.95 instead of 1, still misses once. And the G1, which grips at 0.75, can
        lose its grip (29 December)."""
        kind = KINDS["learned10"]
        class Nearly(kind):
            def act(self, now):
                move = super().act(now)
                return move._replace(grip=0.95) if move.grip == 1 else move
        with mock.patch.dict(KINDS, learned10=Nearly):
            r = run(dict(body="panda", brain="learned10", task="tray", seed=0, settings=dict(shift=-60)), record=False)
        self.assertEqual((r["passed"], r["tries"]), (True, 2 if Ghosts.FAULTY else 3))
        heavy = run(dict(body="g1", brain="watch", task="tray", seed=0, settings=dict(mass=4000)), record=False)       # 4 kg never leaves the table: the fingers come off it
        self.assertEqual((heavy["cause"], [text for _, text in heavy["events"] if "fingers" in text][:1]), ("checks", ["The closed fingers came off it"]))

    def test_each_closing_is_judged_by_its_own_touch(self):
        """A touch in the first closing says nothing about the second, which finds nothing."""
        t = Tries()
        for step in (lambda: t.closes(1), t.touches, lambda: t.opens(2), lambda: t.closes(3), lambda: t.opens(4), lambda: t.closes(5)):
            step()
        self.assertEqual(t.count, 2)

    def test_a_brain_that_gave_up_passes_nothing(self):
        good = run(dict(body="panda", brain="watch", task="tray", seed=1))
        gave_up = dict(good, passed=False, cause="gave_up", why="The brain stopped.")
        self.assertTrue(own.judge(good, dict(done=[["speed", "<=", 10]]))["passed"])
        said = own.judge(gave_up, dict(done=[["speed", "<=", 10]]))
        self.assertEqual((said["passed"], said["cause"], said["why"]), (False, "gave_up", "The brain stopped."))

    def test_what_stands_beside_the_verdict(self):
        late = run(dict(body="panda", brain="watch", task="button", seed=0, settings=dict(shift=0, knock=60, knock_at=6)), record=False)
        self.assertTrue(late["passed"])
        self.assertIsNone(late["knocked"])          # over before the knock was due: this run survived nothing
        self.assertEqual(run(dict(body="panda", brain="watch", task="tray", settings=dict(knock=40)), record=False)["knocked"], 0.6)
        g1 = run(dict(body="g1", brain="watch", task="drawer", seed=1), record=False)
        self.assertIn("pressed", g1)
        again = run(dict(body="g1", brain="routine", task="tray", seed=1, settings=dict(size=50, height=90, mass=1200, grip=0.3, shift=0)), record=False)
        self.assertEqual("older_collisions" in again, Ghosts.FAULTY)      # from MuJoCo 3.12.0 on its hand no longer breaks on this box
        self.assertNotIn("older_collisions", g1)

    def test_what_the_motors_had_to_give(self):
        """The arm's own weight is carried for free, so it is told apart: on the Panda's second joint it is most of the load."""
        r = run(dict(body="panda", brain="watch", task="tray", seed=1), record=False)["torque"]
        self.assertEqual(list(r), [f"joint{i}" for i in range(1, 8)])
        self.assertEqual(r["joint2"]["limit"], 87)
        self.assertGreater(r["joint2"]["weight"], 20)
        self.assertLess(r["joint2"]["motor"], 87)
        self.assertEqual(r["joint2"]["over"], 0)
        koch = run(dict(body="koch", brain="watch", task="tray", seed=1), record=False)["torque"]
        self.assertTrue(all(v["motor"] <= v["limit"] + 1e-6 for v in koch.values()), koch)       # the servo's limit holds
        self.assertGreater(koch["elbow"]["both"], koch["elbow"]["limit"])                        # with the arm's weight it would not be enough all the time
        self.assertEqual(koch["base_rotation"]["over"], 0)      # it stands upright: nothing of the arm's weight, so at the limit at most
        self.assertIn("gripper", koch)                 # the jaw has a motor of its own, and on a small arm it is the weak one
        self.assertIsNotNone(run(dict(body="aloha", brain="watch", task="tray", seed=1), record=False)["torque"]["left/shoulder"]["limit"])

    def test_a_brain_that_believes_other_numbers(self):
        """A block 100 mm long: the hand turns to its narrow side. A brain that takes it for a cube doesn't, and loses it."""
        job = dict(body="panda", brain="watch", task="tray", seed=1, settings=dict(size=36, depth=100, height=40))
        right = run(job, record=False)
        same = run(dict(job, believed=dict(depth=100)), record=False)          # what is true is not a belief worth naming
        self.assertNotIn("believed", same["config"])
        self.assertEqual((same["seconds"], same["slid"]), (right["seconds"], right["slid"]))
        wrong = run(dict(job, believed=dict(depth=36)), record=False)
        self.assertEqual((wrong["config"]["believed"], wrong["config"]["settings"]["depth"]), (dict(depth=36), 100))
        self.assertTrue(right["passed"])
        self.assertFalse(wrong["passed"], wrong["why"])
        for bad in (dict(shift=20), dict(hight=20), dict(height=9999), dict(height="tall")):
            with self.assertRaises(ValueError):
                run(dict(job, believed=bad), record=False)
        gone = run(dict(body="panda", brain="watch", task="sort", seed=1, believed=dict(count=5)), record=False)
        self.assertEqual((gone["passed"], gone["cause"]), (False, "gave_up"))
        self.assertIn("isn't there", gone["why"])

    def test_a_failed_value_never_looks_like_a_passed_one(self):
        """The spring of the battery holder pushed with 12.04 N where 12 is allowed, and the page said 12 against at most 12."""
        rows = [dict(t=0.0, force=12.04, depth=8.98), dict(t=1.0, force=12.04, depth=8.98)]
        for op, key, limit, want in (("<=", "force", 12, 12.04), ("never >", "force", 12, 12.04), (">=", "depth", 9, 8.98), ("<=", "force", 13, 12.0), ("<=", "force", 5, 12.0)):
            r, = grade(rows, [("It", key, op, limit, "N")], 0.5)
            self.assertEqual((r["got"], r["passed"]), (want, limit == 13), (op, limit))

    def test_a_part_that_falls_off_the_table_says_so(self):
        """There is no floor: a battery the G1 pushed over the edge fell 469 m, and the page said the gripper had closed on nothing. With the real battery the Koch does it."""
        r = run(dict(body="koch", brain="watch", task="battery", seed=12, settings=dict(shift=-49.8)), record=False)
        self.assertFalse(r["passed"])
        self.assertTrue(r["why"].startswith("The gripper closed on nothing. The cell fell off the table."), r["why"])
        self.assertLess(r["seconds"], 20)
        self.assertIn("Falls off the table", [e[1] for e in r["events"]])
        cause, text = reason(Block, [], [ROW], None, BAD, 1.0, fell="block")
        self.assertEqual((cause, text), ("fell_off", "The block fell off the table."))

    def test_an_object_keeps_its_name_and_changes_nothing(self):
        job = dict(body="panda", brain="watch", task="tray", seed=2, settings=dict(size=38, mass=514, grip=0.45))
        plain, named = (run(dict(job, **x), record=False) for x in ({}, dict(object=" Sugar box ")))
        self.assertEqual(named["config"].pop("object"), "Sugar box")
        self.assertEqual(*({k: v for k, v in r.items() if k != "compute"} for r in (plain, named)))
        for bad in ("", " ", "x" * 41, "two\nlines", 7):
            with self.assertRaises(ValueError):
                run_clean(dict(job, object=bad))

    def test_a_knock_at_a_height_meets_quick_and_slow_brains_alike(self):
        """By the clock a late knock finds the quick script with the part in its fingers and the slow one still on its way down."""
        job = dict(body="panda", task="tray", seed=4)
        for high in (150, 60):      # under about 40 mm the fingers are around the block already, and the knock only pushes against them
            seen = {}
            for brain in ("watch", "glance", "camera"):
                r = run(dict(job, brain=brain, settings=dict(shift=40, knock=-45, knock_high=high)), record=False)
                seen[brain] = r
                self.assertFalse(r["at_knock"]["touched"], (brain, high))
                self.assertLessEqual(r["at_knock"]["above_mm"], high)
                self.assertGreater(r["at_knock"]["above_mm"], high - 15, (brain, high))       # one tick later at most
                self.assertIn((r["knocked"], "Knocked"), r["events"])
            self.assertFalse(seen["glance"]["passed"])          # it looked once, long before
            self.assertGreater(seen["camera"]["knocked"], seen["watch"]["knocked"])
        by_clock = run(dict(job, brain="glance", settings=dict(shift=40, knock=-45, knock_at=2.2)), record=False)
        self.assertEqual((by_clock["passed"], by_clock["at_knock"]["touched"]), (True, True))      # held already: no knock at all
        none = run(dict(job, brain="watch", settings=dict(shift=40, knock_high=100)), record=False)
        self.assertNotIn("knocked", none)                       # a height without a knock does nothing

    def test_a_result_names_what_made_it(self):
        made = run(dict(body="panda", brain="watch", task="button", seed=0), record=False)["made_with"]
        self.assertEqual(set(made), {"jig", "mujoco"})
        self.assertRegex(made["mujoco"], r"^\d+\.\d+")

    def test_a_camera_that_is_out_of_place(self):
        """The brain keeps believing the camera is where it was, so its hand goes wrong by exactly that much."""
        job = dict(body="panda", brain="camera", task="tray", seed=3)
        for off, passes in ((0, True), (10, True), (30, False)):
            r = run(dict(job, misplaced=dict(top=[off, 0, 0])), record=False)
            self.assertEqual(r["passed"], passes, (off, r["why"]))
            self.assertAlmostEqual(r["miss_mm"], off, delta=1)
            self.assertEqual("misplaced" in r["config"], off > 0)        # none is not worth naming
        r = run(dict(job, brain="watch", misplaced=dict(top=[30, 0, 0])), record=False)
        self.assertEqual((r["passed"], r["unused_cameras"]), (True, ["top"]))      # it never looks, and the result says so
        for bad in (dict(side=[1, 0, 0]), dict(top=[1, 0]), dict(top=[500, 0, 0]), dict(wrist=[30, 0, 0]), dict(top=[True, 0, 0]), dict(top="10")):
            with self.assertRaises(ValueError):
                run_clean(dict(job, misplaced=bad))
        text = job_file.write(run_clean(dict(job, misplaced=dict(top=[10, 0, -5.5]), believed=dict(size=44))))
        back = job_file.read(text)
        self.assertEqual((back.problems, back.misplaced, back.believed), ([], dict(top=[10, 0, -5.5]), dict(size=44)))
        self.assertTrue(job_file.read(text.replace("top: 10, 0, -5.5 mm", "top: 10")).problems)

    def test_only_a_steady_push_counts(self):
        """The robot's own shapes 1 and 2, its hand 3 and 4, the table 9."""
        p = Pressed.__new__(Pressed)
        p.robot, p.table, p.body, p.hand = {1, 2, 3, 4}, 9, {g: g for g in range(10)}, {3: 0, 4: 0}
        p.last, p.top = {"itself": [], "table": []}, {"itself": 0.0, "table": 0.0}
        for met in [[(1, 2, 300)]] * 4 + [[]] + [[(3, 4, 80), (2, 9, 40), (9, 1, 20), (5, 9, 700)]] * 5:
            p.look(met)
        self.assertEqual(p.most(), dict(itself=0, table=60))      # 300 N for less than a tenth of a second, and two fingers of one hand, are nothing

    @firmer
    def test_a_brief_touch_is_not_a_grip(self):
        """The fingers come off the block with no slide and no drop read, brush it once more for 0.4 s and leave without
        it: the brush is not a hold, and the failed checks are the reason."""
        r = run(dict(body="panda", brain="routine", task="tray", seed=2, settings=dict(size=40, mass=300, shift=-29)), record=False)
        self.assertEqual((r["cause"], r["tries"]), ("checks", 1))
        self.assertRegex(r["why"], r"^The hand came away empty at [0-9.]+ s: what the fingers closed on never came along\. ")
        self.assertTrue(r["why"].endswith(" The block was 29 mm from where this brain thought it was."), r["why"])

    def test_in_a_job_with_several_things_it_names_what_was_carried(self):
        """31 December 2026: a mug was only tipped and pushed, the knife and the fork were carried, and the text said "it"."""
        said = lambda *names: reason(TASKS["table"], [(0.9, CAME_OFF)], [ROW], None, BAD, 9.0, carried=names)[1]
        self.assertTrue(said("knife").endswith("At 0.9 s the closed fingers came off it once. Then they took the knife and carried it."))
        self.assertTrue(said("knife", "fork").endswith("Then they took the knife and the fork and carried them."))
        self.assertTrue(said("mug", "knife", "fork").endswith("Then they took the mug, the knife and the fork and carried them."))
        self.assertIn("The hand came away empty at 0.9 s", said())

    @unittest.skipUnless(Ghosts.FAULTY, "from MuJoCo 3.12.0 on this box isn't thrown, so the run passes and there is nothing to explain")
    def test_a_flicker_before_a_real_hold_is_not_called_nothing_held(self):
        """A visitor's bottle-sized box on the Gen3, 30 December 2026: at 1.72 s the fingers come off for a moment, then
        they carry it into the tray, and MuJoCo's box contact throws it out. The text said that nothing was ever held.
        Watched, so that it isn't done again with the box as a mesh, where it passes (test_ghosts.py).
        Read at once, without the wait for rest: with it the box is seen to land beside the table, and that is the cause then."""
        with mock.patch.object(Rest, "WAIT", 0):
            r = run(dict(body="gen3", brain="watch", task="tray", seed=16, settings=dict(size=75, depth=45, height=190, mass=480, grip=0.7, shift=0)), record=False, watch=lambda *a: None)
        self.assertEqual((r["passed"], r["cause"]), (False, "checks"))
        self.assertTrue(r["ghost_contact"])
        self.assertGreater(r["slid"], 0)      # read only while something is held
        self.assertNotIn("came away empty", r["why"])
        self.assertTrue(r["why"].endswith("s the closed fingers came off it once. Then they took the block and carried it."), r["why"])

    def test_a_hand_that_lets_go_in_the_air_is_said_to_and_setting_down_is_not(self):
        """SmolVLA gripped the block, lifted it, opened by its own command and closed again on air. The run only said "The
        gripper closed on nothing." (30 December 2026)"""
        kind = KINDS["watch"]

        class LetsGo(kind):
            high, start = 0.12, None

            def act(self, now):
                move = super().act(now)
                if self.start is None and move.grip == 1 and now.hand[2] > self.high:
                    self.start = now.t
                return move if self.start is None else move._replace(grip=0)
        class Shortly(LetsGo):      # opens for a tenth of a second, and is told to close again while the block falls
            def act(self, now):
                move = super().act(now)
                return move if self.start is None or now.t < self.start + 0.1 else move._replace(grip=1)
        for how in (LetsGo, Shortly):
            with self.subTest(how=how.__name__), mock.patch.dict(KINDS, watch=how):
                r = run(dict(body="panda", brain="watch", task="tray", seed=0, settings=dict(shift=0)), record=False)
            self.assertFalse(r["passed"])
            if how is LetsGo:       # the other one goes down again, takes the block and loses it: a drop of its own, later
                self.assertEqual(r["drops"], 0)
            self.assertRegex(r["why"], r"^It let go of the block in the air at [0-9.]+ s, 0\.[0-9] s after lifting it\. ")
        # A blind script that opens beside the lower block, one block's height up, does let go in the air. A box put down on the tray's
        # edge, where it leans because it barely fits, is not that.
        r = run(dict(body="panda", brain="routine", task="stack", seed=0, settings=dict(shift=60)), record=False)
        self.assertRegex(r["why"], r"^It let go of the block in the air at ")
        for body, task, s in (("gen3", "tray", dict(size=65, depth=160, height=120, mass=300, shift=0)), ("iiwa", "tray", dict(size=65, depth=160, height=120, mass=300, shift=0))):
            r = run(dict(body=body, brain="watch", task=task, seed=0, settings=s), record=False)
            if body == "gen3" or Ghosts.FAULTY:       # the KUKA manages this box on the newer MuJoCo
                self.assertFalse(r["passed"], (body, task))
            self.assertNotIn("in the air", r["why"], (body, task))

    @firmer
    def test_where_the_other_thing_stands_is_no_reason_before_anything_was_carried(self):
        why = lambda body, **s: run(dict(body=body, brain="routine", task="stack", seed=0, settings=dict(shift=60, **s)), record=False)["why"]
        self.assertEqual(why("so101", size=48), "It lost its grip.")       # the orange block stays where it was; the blue one stands 60 mm off, but that comes later
        self.assertTrue(why("panda").endswith("The blue block was 60 mm from where this brain thought it was."))      # carried, and put down beside it

    def test_a_hand_that_opens_for_a_tenth_of_a_second_has_let_go_too(self):
        """The same film, a second look (30 December 2026): told to open at 3.2 s and to close at 3.3 s. When it was told to close the
        block had fallen 21 mm, and the opening was forgotten. Here the readings are given by hand, 50 a second, and nothing is simulated."""
        from types import SimpleNamespace as Made
        from .run import Grasp

        def let(told, heights, on=lambda i: False, again=None):
            """on: does the block stand on the table at this reading. again: from which reading the hand holds it again."""
            g = Grasp.__new__(Grasp)
            g.m = Made(geom_bodyid=[0, 1], body=lambda b: Made(name="block"))       # 0 the table, 1 the block
            g.hands, g.root, g.told, g.has = [Made(robot_geoms=[])], lambda b: b, [1.0], [[1, None, None, True, 0.0, 0.0]]
            g.since, g.open, g.let, g.ticks = [0], [None], None, 0
            for i, (grip, high) in enumerate(zip(told, heights)):
                g.told[0], g.ticks, g.d = grip, i + 1, Made(xpos=[(0, 0, 0), (0, 0, high / 1000)])
                g._opened(0, [(0, 1, 0.0)] if on(i) else [])
                g.has[0] = [1, None, None, True, 0.0, 0.0] if grip > 0.5 and (i < 5 or again is not None and i >= again) else None
            return g.let
        film = [161, 168, 174, 174, 174, 174.5, 178.2, 178, 173.8, 165.7, 153.7, 137.8, 118, 94.2, 66.5, 34.9] + [33] * 30       # the film's own, from 3.20 s at the sixth
        short = [1] * 5 + [0] * 5 + [1] * 36
        self.assertGreater(let(short, film)["fell"], 100)
        self.assertGreater(let([1] * 5 + [0] * 41, film)["fell"], 100)       # told to stay open, as before
        caught = [170] * 7 + [165, 160, 155] + [150 - 6 * i for i in range(20)] + [30] * 16
        self.assertIsNone(let(short, caught, again=10))      # caught 20 mm down, and then carried down by the hand
        down = [170] * 5 + [24] * 41
        self.assertIsNone(let(short, down, on=lambda i: i >= 5))        # put down, released, and the hand closes again
        slips = [170] * 5 + [90] * 6 + [max(24, 90 - 9 * i) for i in range(35)]
        self.assertGreater(let(short, slips)["fell"], 30)       # the same way down with nothing under it is a let-go
        self.assertIsNone(let(short, slips, on=lambda i: i == 5))       # stood on an edge when it was released, and slid off it while the hand closed

    def test_a_block_put_down_and_released_on_purpose_is_not_let_go_in_the_air(self):
        """Beside the tray, so the run fails and has a reason. Then the hand closes again, on the block or on nothing."""
        kind = KINDS["watch"]
        for up in (0.0, 0.10):      # it closes where it opened, or above the block
            class PutsDown(kind):
                _took = _down = _where = None      # names of its own: the script has a `since` too

                def act(self, now):
                    move = super().act(now)
                    if self._took is None:
                        if move.grip == 1 and now.hand[2] > 0.12:
                            self._took, self._where = now.t, now.hand
                        else:
                            self._low = min(getattr(self, "_low", 9), now.hand[2])
                            return move
                    x, y, _ = self._where
                    if self._down is None:
                        if now.hand[2] <= self._low + 0.003 or now.t > self._took + 4:
                            self._down = now.t
                        return move._replace(pos=(x, y, self._low), grip=1, speed=0.1)
                    late = now.t - self._down
                    return move._replace(pos=(x, y, self._low + (up if late > 0.5 else 0)), grip=0 if late < (1.5 if up else 0.1) else 1, speed=0.1)
            with self.subTest(up=up), mock.patch.dict(KINDS, watch=PutsDown):
                r = run(dict(body="panda", brain="watch", task="tray", seed=0, settings=dict(shift=0)), record=False)
                self.assertFalse(r["passed"])
                self.assertEqual(r["drops"], 0)
                self.assertNotIn("in the air", r["why"])

    @firmer
    def test_a_slip_is_named_only_when_the_readings_show_one(self):
        """A lid not turned far enough stays on its thread when the hand pulls. Nothing dropped, nothing slid, the lid never
        came along: it says first that the hand came away empty, then the failed checks with both numbers."""
        short = run(dict(body="ur5e", brain="watch", task="jar", seed=1, settings=dict(turns=0.7), believed=dict(turns=0.5)), record=False)
        self.assertEqual((short["passed"], short["cause"], short["drops"], short["slid"]), (False, "checks", 0, 0))
        self.assertRegex(short["why"], r"^The hand came away empty at [0-9.]+ s: what the fingers closed on never came along\. 5 checks failed: lid is off the thread, measured (1[89]|20)[0-9]\.[0-9] degrees, needed at least 252 degrees; ")
        self.assertNotIn("lost its grip", short["why"])
        self.assertEqual([text for _, text in short["events"] if "fingers" in text or "grip" in text], ["The closed fingers came off it"])
        # a block that comes along, slides in the fingers and falls: the readings show the slip, and it is named
        slip = run(dict(body="panda", brain="watch", task="tray", settings=dict(size=52, mass=900, grip=0.1)), record=False)
        self.assertEqual((slip["passed"], slip["cause"]), (False, "lost_grip"))
        self.assertTrue(slip["why"].startswith("It lost its grip."), slip["why"])
        self.assertTrue(slip["drops"] and slip["slid"] > 5)

    def test_the_first_slip_counts(self):
        """A heavy, slippery block stays behind while the fingers slip up it, then comes along. All of that is slide, so
        a heavier block never reads less than a lighter one."""
        slid = [run(dict(body="panda", brain="watch", task="tray", settings=dict(size=52, mass=g, grip=0.1)), record=False)["slid"] for g in (600, 700, 760, 820)]
        self.assertEqual(slid, sorted(slid))
        self.assertGreater(slid[2], 5)      # it read 2.1 mm, and so a clean pass, when the first slip was forgotten


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
