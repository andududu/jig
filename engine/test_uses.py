"""The position sensor's error ("position error") and the brains it does nothing for (uses.py)."""
import unittest

from . import titles, uses
from .check_job import check
from .run import catalog, clean, fields, run


class PositionError(unittest.TestCase):
    def test_who_is_told_positions_and_who_looks_for_itself(self):
        self.assertEqual({k: uses.takes(k)["positions"] for k in ("routine", "glance", "watch", "camera", "chat", "chat_photo")},
                         dict(routine=False, glance=True, watch=True, camera=False, chat=True, chat_photo=True))
        self.assertEqual((uses.takes("camera")["cameras"], uses.takes("chat_photo")["cameras"], uses.takes("watch")["cameras"]), (["top"], ["top"], []))
        self.assertTrue(uses.takes("a brain nobody has heard of")["positions"])       # nothing is left out on a guess
        # a model looks through the views its weights were trained with, which nobody knows before the run: no camera is refused for it
        from unittest import mock
        from .brains import KINDS

        class Model:
            __module__ = "engine.brains.models"
        with mock.patch.dict(KINDS, {"a_model": Model}):
            self.assertEqual(uses.takes("a_model"), dict(positions=False, cameras=None))
            self.assertTrue(uses.looks("a_model", "wrist"))
        self.assertEqual((uses.looks("camera", "top"), uses.looks("camera", "wrist"), uses.looks("watch", "top")), (True, False, False))
        brains = catalog()["brains"]
        self.assertEqual((brains["camera"]["positions"], brains["camera"]["cameras"], brains["watch"]["positions"]), (False, ["top"], True))

    def test_the_two_settings_have_their_new_names_and_their_old_keys(self):
        self.assertEqual([f[:2] for f in fields("tray") if f[0] in uses.SENSOR], [("blur", "Position error, steady"), ("shake", "Position error, jumping")])

    def test_a_brain_that_does_not_use_it_leaves_it_out_and_says_so(self):
        """A visitor set 20 mm "camera error" on "Script with camera": 20 of 20 passed, and the name said "camera error 20 mm"."""
        job = lambda brain, **s: clean(dict(body="panda", brain=brain, task="tray", seed=3, settings=dict(shift=0, **s)))
        self.assertEqual((uses.unused(job("camera", blur=20, shake=5)), uses.unused(job("routine", blur=20)), uses.unused(job("watch", blur=20)), uses.unused(job("camera"))),
                         (["blur", "shake"], ["blur"], [], []))
        self.assertEqual((titles.title(job("watch", blur=20)), titles.title(job("camera", blur=20)), titles.title(job("camera", blur=20, mass=2000))),
                         ("Panda tray, position error", "Panda tray, camera", "Panda tray, camera, 2 kg"))
        self.assertEqual(titles.batch("many", job("camera"), ["blur", "mass"]), "Panda tray, camera, weight")
        # the check: one line, and the rest as without the setting
        for brain in ("camera", "routine"):
            with_it = check(job(brain, blur=20))
            self.assertEqual([p["text"].split(".")[0] + "." for p in with_it if p["kind"] == "unused"], [uses.UNUSED], brain)
            self.assertEqual([(p["level"], p["kind"], p["short"]) for p in with_it if p["kind"] != "unused"], [(p["level"], p["kind"], p["short"]) for p in check(job(brain))], brain)
        self.assertNotIn("unused", {p["kind"] for p in check(job("watch", blur=20))})

    def test_the_run_is_the_same_and_its_result_says_the_setting_was_not_used(self):
        job = lambda brain, **s: clean(dict(body="panda", brain=brain, task="tray", seed=3, settings=dict(shift=0, **s)))
        plain, off = run(job("camera"), record=False), run(job("camera", blur=20), record=False)
        self.assertEqual((off["unused_settings"], off["unused_line"]), (["blur"], "Position error isn't used by this brain."))
        self.assertNotIn("unused_settings", plain)
        self.assertEqual((plain["passed"], plain["seconds"], [c["got"] for c in plain["checks"]]), (off["passed"], off["seconds"], [c["got"] for c in off["checks"]]))
        self.assertNotIn("unused_settings", run(job("watch", blur=20), record=False))


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()


class CameraOutOfPlace(unittest.TestCase):
    """A range for a camera out of place under survive: `misplaced top right: 0 to 20 mm`.
    In requests the key is misplaced.top.right."""
    TEXT = "body: ur5e\nbrain: camera\ntask: tray\nsurvive:\n  misplaced top right: 0 to 20 mm\n  mass: 100 to 300 g\n  seeds: 1\n"

    def test_the_file_reads_it_writes_it_and_draws_runs_from_it(self):
        from . import job, ranges
        spec = job.read(self.TEXT)
        self.assertEqual((spec.problems, spec.survive), ([], {"misplaced.top.right": (0.0, 20.0), "mass": (100.0, 300.0)}))
        survive = {k: list(v) for k, v in spec.survive.items()}
        self.assertEqual(job.read(job.write(spec.config(), survive=spec.survive)).survive, spec.survive)
        self.assertIn("  misplaced top right: 0 to 20 mm", job.write(spec.config(), survive=spec.survive))
        todo = ranges.draw(spec.config(), survive, 8)
        moved = [ranges.got(c, "misplaced.top.right") for c in todo]
        self.assertEqual((moved[:4], sorted(moved[4:]), {tuple(c.get("misplaced", {}).get("top", [0, 0, 0])[1:]) for c in todo}), ([0, 0, 20, 20], [2.5, 7.5, 12.5, 17.5], {(0, 0), (0.0, 0.0)}))
        self.assertTrue(all("misplaced.top.right" not in c["settings"] for c in todo))        # it is not a setting: the run takes it under misplaced
        # what the batch says of it, as of any other range
        told = ranges.told(ranges.record(dict(spec.config(), survive=survive), spec.config()), survive, [dict(config=c, passed=ranges.got(c, "misplaced.top.right") < 12) for c in todo])
        self.assertEqual(told["line"], "4 of 8 passed, block weight 100 to 300 g, top camera out of place, to the right 0 to 20 mm")
        self.assertEqual(told["where"], ["Every failure is at top camera out of place, to the right 12.5 mm or more, and every run at 7.5 mm or less passed."])
        self.assertEqual(told["ranges"][-1] | dict(step=0, fine=0), dict(key="misplaced.top.right", label="Top camera out of place, to the right", low=0.0, high=20.0, unit="mm", step=0, fine=0))
        self.assertEqual(told["failed"][0]["values"]["misplaced.top.right"], 20.0)
        # a camera already out of place another way stays so
        up = ranges.draw(dict(spec.config(), misplaced=dict(top=[0, 5, 0])), {"misplaced.top.right": [0, 20]}, 4)
        self.assertEqual(sorted(c["misplaced"]["top"] for c in up[:2]), [[0.0, 5.0, 0.0], [20.0, 5.0, 0.0]])
        self.assertTrue(all(c["misplaced"]["top"][1:] == [5.0, 0.0] for c in up))

    def test_what_is_refused(self):
        from . import job, ranges
        for change, word in ((("brain: camera", "brain: watch"), "does not look through the top camera"), (("0 to 20 mm", "0 to 200 mm"), "at most 100 mm"),
                             (("top right", "side right"), "no camera called `side`"), (("0 to 20 mm", "20 to 0 mm"), "runs backwards"), (("0 to 20 mm", "0 to 20 g"), "given in mm")):
            bad = job.read(self.TEXT.replace(*change)).bad()
            self.assertEqual([p.line for p in bad], [5], change)
            self.assertIn(word, bad[0].text)
        config = job.read(self.TEXT).config()
        with self.assertRaisesRegex(ValueError, "does not look through the top camera"):
            ranges.draw(dict(config, brain="watch"), {"misplaced.top.right": [0, 20]}, 4)
        with self.assertRaisesRegex(ValueError, "no camera called side"):
            ranges.draw(config, {"misplaced.side.right": [0, 20]}, 4)


class Room(unittest.TestCase):
    """How much a job has to spare, said also when nothing is wrong."""

    def said(self, body="ur5e", brain="glance", task="tray", **settings):
        return check(dict(body=body, brain=brain, task=task, settings=dict(dict(shift=0), **settings)))

    def test_a_job_with_nothing_wrong_says_how_far_off_the_hand_may_land_and_how_much_grip_is_needed(self):
        found = self.said(blur=3)
        self.assertEqual(list(found), [])
        grip, aim = found.room
        self.assertEqual((aim["what"], aim["unit"], aim["most"], aim["line"]), ("aim", "mm", 22.1, "To pick up the block, the hand may land up to 22 mm off. Here it is about 3 mm off."))      # off both ways: the whole distance, and 0.9 of what is forgiven that way
        self.assertEqual(aim["has"], 3)
        self.assertEqual((grip["what"], grip["unit"], grip["needs"], grip["line"]), ("grip", "N", 0.6, "Each finger must press with 0.6 N to hold the block. The gripper presses with about 120 N."))
        import json
        json.dumps(found.room)        # plain numbers: it goes to the page as it is
        heavy = self.said("panda", "watch", mass=600, grip=0.2).room
        self.assertEqual(heavy[0]["line"], "Each finger must press with 15 N to hold the block. The gripper presses with about 43 N.")
        self.assertEqual(heavy[1]["line"], "To pick up the block, the hand may land up to 20 mm off. Here it is on the spot.")

    def test_nothing_is_said_twice_and_nothing_where_the_rules_do_not_speak(self):
        over = self.said(blur=30)        # the warning gives the numbers itself, now with the unit
        self.assertEqual([p["short"] for p in over], ["Hand lands about 23 mm off; at most 22 mm."])
        self.assertEqual([r["what"] for r in over.room], ["grip"])
        self.assertEqual(self.said("panda", "watch", mass=3000, grip=0.1).room, [])        # it will fail: no room to speak of
        self.assertEqual(self.said("so100", "watch").room, [])                               # an arm without measured rules
        self.assertEqual([r["what"] for r in self.said("panda", "watch", height=150).room], ["aim"])      # a tall part: the grip is answered from its own runs

    def test_it_travels_between_processes_with_the_answers(self):
        import pickle
        found = self.said(blur=3)
        again = pickle.loads(pickle.dumps(found))
        self.assertEqual((list(again), again.room), (list(found), found.room))


class CameraRangeInASavedFile(unittest.TestCase):
    def test_the_page_saves_and_opens_a_file_with_it(self):
        """POST /api/job/write dropped it: a saved job file lost the range (30 December)."""
        from .job_server import job_request
        config = clean(dict(body="ur5e", brain="camera", task="tray", seed=0, settings=dict(shift=0)))
        wrote = job_request("write", dict(config, survive={"misplaced.top.right": [0, 20], "mass": [100, 300]}, seeds=1))
        self.assertEqual((wrote["survive"], wrote["over"]), ({"mass": [100, 300], "misplaced.top.right": [0, 20]}, "block weight 100 to 300 g, top camera out of place, to the right 0 to 20 mm"))
        self.assertIn("  misplaced top right: 0 to 20 mm", wrote["text"])
        read = job_request("read", dict(text=wrote["text"], draws=True))
        self.assertEqual((read["ok"], read["survive"]), (True, {"mass": [100.0, 300.0], "misplaced.top.right": [0.0, 20.0]}))
        # a brain that does not look through that camera: the range is dropped, as a range for a setting the job has not got is
        self.assertEqual(job_request("write", dict(config, brain="watch", survive={"misplaced.top.right": [0, 20]}, seeds=1))["survive"], {})


class CameraRangeInWords(unittest.TestCase):
    def test_the_camera_above_the_table_is_too_high_and_the_title_names_the_range(self):
        """From a stranger's test (30 December): "backwards" for the camera above the table is "too high" on the page,
        and two batches of one job with different ranges had the same title."""
        from . import ranges
        config = clean(dict(body="ur5e", brain="camera", task="tray", seed=0, settings=dict(shift=0)))
        self.assertEqual(ranges.over(ranges.ranges("tray", {"misplaced.top.back": [0, 30]})), "top camera out of place, too high 0 to 30 mm")
        self.assertEqual(ranges.over(ranges.ranges("tray", {"misplaced.front.back": [0, 30]})), "front camera out of place, backwards 0 to 30 mm")
        title = lambda key, pair: titles.batch("many", ranges.record(dict(config, survive={key: pair}), config), [])
        self.assertEqual((title("misplaced.top.right", [0, 30]), title("misplaced.top.right", [0, 10]), title("misplaced.top.back", [0, 30])),
                         ("UR5e tray, camera, camera 0 to 30 mm to the right", "UR5e tray, camera, camera 0 to 10 mm to the right", "UR5e tray, camera, camera 0 to 30 mm too high"))
        self.assertEqual(titles.batch("many", config, ["mass"]), "UR5e tray, camera, weight")       # a batch without such a range: as before
